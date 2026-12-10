"""Bounded acquisition orchestration over durable D3 evidence."""
from dataclasses import fields, replace
from datetime import datetime, timezone
import json
import math
import time
import uuid
from urllib.parse import urlsplit, parse_qsl

from drift_data.storage.store import Store, StorageError, canonical, digest, _seal, _verify_manifest
from drift_data.provider.auth import resolve_credential
from drift_data.provider.doctor import atomic, BudgetedAdapter
from drift_data.provider.dispatch import read_dispatch, record_dispatch, remaining_wait
from drift_data.provider.errors import ProviderError, FailureCode
from drift_data.provider.http import HTTPSAdapter
from drift_data.provider.transport import Transport, Policy, Page
from drift_data.provider.sanitize import decode
from .plan import identifier, load_plan, source_fingerprint, private_root
from .coverage import diagnose, url_for
from .schemas import validate


def config_hash(plan,task):
    return digest(canonical({"plan_id":plan["plan_id"],"task":task,"source_fingerprint":plan["source_fingerprint"]}))


def read_pages(store,plan,task,snapshot):
    store.read_snapshot(snapshot)
    manifest=store._read(store.root/"raw"/snapshot/"manifest.json")
    expected=config_hash(plan,task)
    if manifest["config_hash"]!=expected or set(manifest["partitions"])!={"fetch"}:
        raise StorageError("Acquisition snapshot binding mismatch")
    directory=manifest["partitions"]["fetch"]["directory"]
    part,bodies=store.read_attempt(snapshot,expected,"fetch",directory.split("--")[1])
    names={f.name for f in fields(Page)}-{"sanitized_body"}
    wanted=urlsplit(url_for(task,plan["host"]))
    pages=[]
    for entry,body in zip(part["pages"],bodies):
        if entry["host"]!=plan["host"] or entry["endpoint_path"]!=wanted.path:
            raise StorageError("Acquisition endpoint mismatch")
        if not pages and dict(entry["parameters"])!=dict(parse_qsl(wanted.query)):
            raise StorageError("Acquisition query mismatch")
        rows,_,contract=Transport._envelope(None,decode(body),wanted.path,task["symbol"])
        if len(rows)!=entry["row_count"] or entry["response_contract"]!=contract:
            raise StorageError("Acquisition response mismatch")
        pages.append(Page(**{n:entry[n] for n in names},sanitized_body=body))
    return tuple(pages)


def _state_path(config,acquisition):
    return config.data_root/"acquisitions"/identifier(acquisition,32)/"state.json"


def read_state(config,acquisition,store=None):
    state=_verify_manifest(json.loads(_state_path(config,acquisition).read_bytes()))
    validate("acquisition_state",state)
    plan=load_plan(config,state["plan_id"])
    if state["acquisition_id"]!=acquisition or state["source_fingerprint"]!=plan["source_fingerprint"] or set(state["partitions"])!={t["id"] for t in plan["tasks"]}:
        raise StorageError("Acquisition state mismatch")
    store=store or Store(config.data_root)
    for task in plan["tasks"]:
        part=state["partitions"][task["id"]]
        if part["snapshot_id"] and part["snapshot_id"] not in part["snapshots"]:
            raise StorageError("Acquisition lineage mismatch")
        if part["status"] in {"complete","quarantined"}:
            pages=read_pages(store,plan,task,part["snapshot_id"])
            actual=diagnose(task,pages,daily_contract=plan["policy"].get("daily_timestamp_contract"))
            if actual!=part["diagnostic"] or bool(actual["errors"])!=(part["status"]=="quarantined"):
                raise StorageError("Acquisition diagnostic mismatch")
    if state["status"]=="complete":
        if any(p["status"]!="complete" for p in state["partitions"].values()):raise StorageError("Incomplete acquisition publication")
        manifest=store._read(_state_path(config,acquisition).parent/"manifest.json")
        if manifest!=_publication(plan,state): raise StorageError("Acquisition publication mismatch")
    return plan,state


def _group(plan,state,endpoints):
    tasks=[t for t in plan["tasks"] if t["endpoint"] in endpoints]
    records=[state["partitions"][t["id"]] for t in tasks]
    return {"requested":bool(tasks),"partitions":len(tasks),"completed":sum(r["status"]=="complete" for r in records),
            "acquisition_complete":bool(tasks) and all(r["status"]=="complete" for r in records),
            "coverage_complete":bool(tasks) and all(r["status"]=="complete" and r["diagnostic"]["coverage_complete"] for r in records)}


def _publication(plan,state):
    return _seal({"schema_version":1,"kind":"raw_acquisition","acquisition_id":state["acquisition_id"],
        "plan_id":plan["plan_id"],"source_fingerprint":state["source_fingerprint"],"as_of":plan["as_of"],
        "parent_acquisition_id":state["parent_acquisition_id"],"retrieval_interval":state["retrieval_interval"],
        "source_snapshots":{k:v["snapshot_id"] for k,v in state["partitions"].items()},
        "acquisition_complete":True,"dataset_ready":False})


def report(config,plan,state):
    groups={"daily":_group(plan,state,{"day"}),"minute":_group(plan,state,{"minute"}),
            "references":_group(plan,state,{"identity"}),"actions":_group(plan,state,{"dividends","splits"})}
    summary={"schema_version":1,"acquisition_id":state["acquisition_id"],"plan_id":plan["plan_id"],
             "selection":plan["selection"],"status":state["status"],"attempts_total":state["attempts_total"],
             "as_of":plan["as_of"],"dates":plan["dates"],"groups":groups,"dataset_ready":False,
             "parent_acquisition_id":state["parent_acquisition_id"],"retrieval_interval":state["retrieval_interval"],
             "partitions":[{"id":t["id"],"symbol":t["symbol"],"endpoint":t["endpoint"],"start":t["start"],"end":t["end"],**state["partitions"][t["id"]]} for t in plan["tasks"]],
             "resume_command":None if state["status"]=="complete" else "drift-data fetch --online --config CONFIG --resume "+state["acquisition_id"],
             "limitations":plan["limitations"]+["Successful empty action queries are not proof of independent vendor event completeness."]}
    private_root(config.reports_root)
    target=config.reports_root/"acquisitions"/state["acquisition_id"]
    atomic(target/"ACQUISITION.json",canonical(summary))
    lines=["# Raw acquisition summary","",f"Acquisition: {state['acquisition_id']}",f"Plan: {plan['plan_id']}",
        f"Status: {state['status']}; HTTP reservations: {state['attempts_total']}.","Dataset readiness: false.","",
        "| Symbol | Endpoint | Requested interval | State | Rows | Missing | Reasons |","| --- | --- | --- | --- | --- | --- | --- |"]
    for item in summary["partitions"]:
        diag=item["diagnostic"] or {}
        reasons=diag.get("errors",[])+([item["failure"]["code"]] if item["failure"] else [])
        lines.append(f"| {item['symbol']} | {item['endpoint']} | {item['start']}..{item['end']} | {item['status']} | {diag.get('row_count','unknown')} | {len(diag.get('missing',[]))} | {', '.join(reasons)} |")
    lines.extend(["","## Source completion"]+[f"- {k}: {v['completed']}/{v['partitions']} partitions; requested={v['requested']}; acquisition_complete={v['acquisition_complete']}; coverage_complete={v['coverage_complete']}" for k,v in groups.items()])
    lines.extend(["","## Limits"]+["- "+s for s in summary["limitations"]])
    if summary["resume_command"]:lines.extend(["","Resume (replace CONFIG with the selected config path):",summary["resume_command"]])
    atomic(target/"ACQUISITION.md",("\n".join(lines)+"\n").encode())
    return summary


def _finish(config,plan,state,persist):
    if state["attempts_total"]:
        state["retrieval_interval"]["end"]=datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")
    complete=all(p["status"]=="complete" for p in state["partitions"].values())
    if complete:
        path=_state_path(config,state["acquisition_id"]).parent/"manifest.json"
        data=canonical(_publication(plan,state))
        if path.exists():
            existing=_verify_manifest(json.loads(path.read_bytes()))
            state["retrieval_interval"]=existing["retrieval_interval"]
            data=canonical(_publication(plan,state))
            if canonical(existing)!=data:raise StorageError("Acquisition publication conflict")
        atomic(path,data)
        state["status"]="complete"
    elif state["status"]=="running":state["status"]="incomplete"
    if state["invocations"]:state["invocations"][-1]["stop_reason"]=state["status"]
    persist()
    return report(config,plan,state)


def fetch(config, *, plan_id=None, resume=None, refresh=None, online=False,
          max_attempts=80, deadline_seconds=1200, credentials_file=None,
          credential=None, adapter=None, clock=time.monotonic, sleep=time.sleep):
    if sum(v is not None for v in (plan_id,resume,refresh))!=1:
        raise ValueError("Select one plan, resume or refresh")
    if type(max_attempts) is not int or not 1<=max_attempts<=5000 or type(deadline_seconds) not in (int,float) or not math.isfinite(deadline_seconds) or not 1<=deadline_seconds<=86400:
        raise ValueError("Invalid acquisition budget")
    if refresh and not online:raise ProviderError(FailureCode.OFFLINE)
    # A cache miss is never a reason to resolve credentials or dispatch.
    if plan_id:
        plan=load_plan(config,plan_id)
        index_path=config.data_root/"acquisition_plans"/plan_id/"latest.json"
        if index_path.exists():
            index=_verify_manifest(json.loads(index_path.read_bytes()))
            if index["plan_id"]!=plan_id:raise StorageError("Acquisition index mismatch")
            acquisition=index["acquisition_id"]
        elif not online:
            return {"status":"cache_miss","plan_id":plan_id,"acquisition_id":None,"dataset_ready":False}
        else:acquisition=None
    else:acquisition=resume or refresh
    store=Store(config.data_root)
    with store._lock("doctor","invocation"):
        parent=None
        if acquisition:
            plan,state=read_state(config,acquisition,store)
            if plan_id is not None and plan["plan_id"]!=plan_id:raise StorageError("Acquisition cache index mismatch")
            state.pop("manifest_hash",None)
            if refresh:
                parent=acquisition;acquisition=None
            elif state["status"]=="complete" or not online or plan_id:
                return report(config,plan,state)
        if not online:
            raise ProviderError(FailureCode.OFFLINE)
        if plan["source_fingerprint"]!=source_fingerprint():
            raise StorageError("Resume requires original acquisition implementation")
        if acquisition is None:
            acquisition=uuid.uuid4().hex
            state={"schema_version":1,"acquisition_id":acquisition,"plan_id":plan["plan_id"],
                   "source_fingerprint":plan["source_fingerprint"],"parent_acquisition_id":parent,
                   "status":"initialized","attempts_total":0,"last_dispatch_utc":None,
                   "invocations":[],"retrieval_interval":{"start":None,"end":None},
                   "partitions":{t["id"]:{"status":"pending","snapshot_id":None,"snapshots":[],"diagnostic":None,"failure":None} for t in plan["tasks"]}}
        state_path=_state_path(config,acquisition)
        def persist():
            value=_seal(state);validate("acquisition_state",value);atomic(state_path,canonical(value))
        persist()
        if plan_id or refresh:
            atomic(config.data_root/"acquisition_plans"/plan["plan_id"]/"latest.json",canonical(_seal({"plan_id":plan["plan_id"],"acquisition_id":acquisition})))
        # Recover the window between durable page-chain completion and state save.
        for task in plan["tasks"]:
            part=state["partitions"][task["id"]]
            if part["status"] not in {"complete","quarantined"} and part["snapshot_id"]:
                snapshot=part["snapshot_id"];binding=config_hash(plan,task)
                if store.resume(snapshot,binding)==("fetch",):
                    if not (store.root/"raw"/snapshot/"manifest.json").exists():store.publish_snapshot(snapshot,binding)
                    _record_success(store,plan,state,task,snapshot)
        if all(p["status"]=="complete" for p in state["partitions"].values()):
            return _finish(config,plan,state,persist)
        state["invocations"].append({"started_at":datetime.now(timezone.utc).isoformat(),"max_attempts":max_attempts,"attempts_reserved":0})
        state["status"]="running";persist()
        try:key=credential if credential is not None else resolve_credential(credentials_file=credentials_file)
        except ProviderError:
            state["status"]="credentials_unavailable"
            return _finish(config,plan,state,persist)
        def reserve(stamp):
            interval=state["retrieval_interval"]
            if interval["start"] is None:interval["start"]=stamp.replace("+00:00","Z")
            record_dispatch(config.data_root,stamp,atomic)
            persist()
        budget=BudgetedAdapter(adapter if adapter is not None else HTTPSAdapter(),state,max_attempts,clock()+deadline_seconds,persist,clock,
                               reservation_hook=reserve)
        transport=Transport(key,online=True,adapter=budget,policy=Policy(allowed_hosts=(plan["host"],),max_pages=10,max_total_bytes=10*1024*1024),clock=clock,sleep=sleep)
        transport._next_allowed=clock()+remaining_wait(read_dispatch(config.data_root),state.get("last_dispatch_utc"))
        try:
            for task in plan["tasks"]:
                part=state["partitions"][task["id"]]
                if part["status"]=="complete":continue
                if task["endpoint"]!="identity":
                    reference=next(state["partitions"][t["id"]] for t in plan["tasks"] if t["symbol"]==task["symbol"] and t["endpoint"]=="identity")
                    if reference["status"]!="complete":continue
                if budget.used>=max_attempts or clock()>=budget.deadline:
                    state["status"]="attempt_budget_exhausted" if budget.used>=max_attempts else "deadline_exceeded";break
                binding=config_hash(plan,task)
                snapshot=store.begin_snapshot(binding,["fetch"])
                part.update(status="incomplete",snapshot_id=snapshot,diagnostic=None,failure=None)
                part["snapshots"].append(snapshot);persist()
                transport.policy=replace(transport.policy,deadline_seconds=max(.001,min(300,budget.deadline-clock())))
                try:
                    store.acquire_partition(snapshot,binding,"fetch",transport,url_for(task,plan["host"]),online=True)
                    store.publish_snapshot(snapshot,binding)
                    _record_success(store,plan,state,task,snapshot)
                except ProviderError as error:
                    part["failure"]={"code":error.code.value,"http_status":error.http_status,"attempts":error.attempts,"body_hash":error.body_hash}
                    part["status"]="denied" if error.code in {FailureCode.ACCESS,FailureCode.ENTITLEMENT} else "incomplete"
                    if error.code in {FailureCode.AUTH,FailureCode.BUDGET,FailureCode.DEADLINE}:
                        state["status"]=error.code.value;persist();break
                persist();report(config,plan,state)
        except KeyboardInterrupt:state["status"]="interrupted"
        return _finish(config,plan,state,persist)


def _record_success(store,plan,state,task,snapshot):
    pages=read_pages(store,plan,task,snapshot)
    diagnostic=diagnose(task,pages,daily_contract=plan["policy"].get("daily_timestamp_contract"))
    state["partitions"][task["id"]].update(status="quarantined" if diagnostic["errors"] else "complete",diagnostic=diagnostic,failure=None)
    starts=[p.started_at for p in pages];ends=[p.retrieved_at for p in pages]
    interval=state["retrieval_interval"]
    interval["start"]=min(starts+([interval["start"]] if interval["start"] else []))
    interval["end"]=max(ends+([interval["end"]] if interval["end"] else []))
