"""Offline, provenance-checked assessment of explicitly selected probe runs."""
from dataclasses import fields
from datetime import datetime
import json
import re
from urllib.parse import urlsplit, parse_qsl

from drift_data.schemas import validate_row
from drift_data.storage.store import Store, StorageError, canonical, digest, _verify_manifest
from .doctor import atomic, implementation_hash, _contracts
from .probe_plan import VERSION, ENDPOINTS, url_for
from .probe_evidence import interpret, failure, method_contract, boundaries
from .errors import FailureCode, ProviderError
from .sanitize import decode
from .transport import Page, PageChain, Transport, HOSTS


def _read(path):
    return _verify_manifest(json.loads(path.read_bytes()))


def _replay(store, state, result, identity=None):
    item=result["task"]
    if (item["symbol"] not in ("XOM","XLE") or item["contract"]!=ENDPOINTS[item["endpoint"]]
        or item["session"] not in state["calendar"]["sessions"]):
        raise StorageError("Incompatible probe task")
    snapshot=result["snapshot_id"]
    expected=digest(canonical({"version":VERSION,"calendar_hash":digest(canonical(state["calendar"])),
                              "host":state["host"],"as_of":state["as_of"],"task":item}))
    store._acquisition(snapshot,expected)
    if result["capability"]["access_state"]!="allowed":
        # Typed failures must match the durable failed acquisition, not just state.
        attempts=list((store.root/"raw"/snapshot).glob("probe--*"))
        matched=[]
        for directory in attempts:
            manifest,bodies=store.read_attempt(snapshot,expected,"probe",directory.name.split("--")[1])
            if manifest["complete"] is False and manifest["failure"]==result.get("failure"):
                matched.append((manifest,bodies))
        if len(matched)!=1:
            raise StorageError("Failure evidence mismatch")
        manifest,bodies=matched[0]
        names={f.name for f in fields(Page)}-{"sanitized_body"}
        pages=tuple(Page(**{name:entry[name] for name in names},sanitized_body=body) for entry,body in zip(manifest["pages"],bodies))
        recorded=manifest["failure"]
        error=ProviderError(FailureCode(recorded["code"]),http_status=recorded["http_status"],
                            attempts=recorded["attempts"],body_hash=recorded["body_hash"],completed_pages=pages)
        replayed=failure(item,error,snapshot,state["as_of"],state["probe_id"])
        validate_row("capabilities",replayed["capability"])
        if replayed["capability"]!=result["capability"]:
            raise StorageError("Failure capability mismatch")
        return replayed
    store.read_snapshot(snapshot)
    manifest=_read(store.root/"raw"/snapshot/"manifest.json")
    directory=manifest["partitions"]["probe"]["directory"]
    part,bodies=store.read_attempt(snapshot,expected,"probe",directory.split("--")[1])
    expected_url=urlsplit(url_for(item,state["host"]))
    pages=[]
    names={f.name for f in fields(Page)}-{"sanitized_body"}
    for entry,body in zip(part["pages"],bodies):
        if entry["host"]!=state["host"] or entry["endpoint_path"]!=expected_url.path:
            raise StorageError("Evidence endpoint mismatch")
        if not pages and dict(entry["parameters"])!=dict(parse_qsl(expected_url.query)):
            raise StorageError("Evidence query mismatch")
        rows,_,contract=Transport._envelope(None,decode(body),entry["endpoint_path"],item["symbol"])
        if len(rows)!=entry["row_count"] or entry["response_contract"]!=contract:
            raise StorageError("Evidence response mismatch")
        pages.append(Page(**{name:entry[name] for name in names},sanitized_body=body))
    chain=PageChain(tuple(pages),True,not any(p.row_count for p in pages),sum(p.row_count for p in pages),None,None)
    replayed=interpret(item,chain,snapshot,state["as_of"],state["probe_id"],identity=identity,calendar=state["calendar"])
    # Trust the reinterpreted snapshot, not historical derived prices/diagnostics.
    validate_row("capabilities",replayed["capability"])
    if replayed["capability"]["source_refs"]!=result["capability"]["source_refs"]:
        raise StorageError("Evidence reference mismatch")
    return replayed


def review(config, probe_ids):
    """Never resumes old implementations, reads credentials, or dispatches HTTP."""
    if not 1<=len(probe_ids)<=8 or len(set(probe_ids))!=len(probe_ids):
        raise StorageError("Select one to eight distinct probes")
    if any(re.fullmatch(r"[0-9a-f]{32}",p) is None for p in probe_ids):
        raise StorageError("Invalid probe identifier")
    store=Store(config.data_root)
    with store._lock("doctor","invocation"):
        states=[]
        for identifier in probe_ids:
            state=_read(store.root/"probes"/identifier/"state.json")
            calendar=_read(store.root/"probes"/identifier/"calendar.json")
            if {k:v for k,v in calendar.items() if k!="manifest_hash"}!=state["calendar"]:
                raise StorageError("Frozen calendar mismatch")
            if (state["probe_id"]!=identifier or state["version"]!=VERSION or state["symbols"]!=["XOM","XLE"]
                or state["currency"]!="USD" or state["host"] not in HOSTS or len(state["results"])!=state["cursor"]
                or state["results"] and [r["task"] for r in state["results"]]!=state["tasks"][:state["cursor"]]):
                raise StorageError("Probe state incompatible")
            if re.fullmatch(r"[0-9a-f]{64}",state["implementation_hash"]) is None:
                raise StorageError("Missing source implementation")
            stamp=datetime.fromisoformat(state["as_of"].replace("Z","+00:00"))
            if stamp.tzinfo is None:
                raise StorageError("Invalid as-of")
            states.append(state)
        states.sort(key=lambda s:(s["as_of"],s["probe_id"]))
        baseline=states[-1]
        schedule={}
        for state in states:
            if any(state[key]!=baseline[key] for key in ("host","legacy","version","symbols","currency")):
                raise StorageError("Incompatible endpoint contracts")
            if any(state["calendar"][key]!=baseline["calendar"][key] for key in ("calendar","timezone","exchange_calendars","tzdata")):
                raise StorageError("Incompatible calendar contracts")
            for session in state["calendar"]["sessions"]:
                if session["date"] in schedule and schedule[session["date"]]!=session:
                    raise StorageError("Conflicting frozen sessions")
                schedule[session["date"]]=session
        selected={}
        outcomes=[]
        identity_keys=("ticker","type","currency_name","primary_exchange","cik","composite_figi","share_class_figi")
        identities={}
        for state in states:
            for result in state["results"]:
                replayed=_replay(store,state,result,identity={"fields":identities.get(result["task"]["symbol"],{})})
                if "identity" in replayed:
                    identity=replayed["identity"]["fields"]
                    symbol=result["task"]["symbol"]
                    if symbol in identities and any(identity[k]!=identities[symbol][k] for k in identity_keys):
                        raise StorageError("Conflicting instrument identity")
                    identities[symbol]=identity
                item=replayed["task"]
                key=(item["symbol"],item["endpoint"],item["start"],item["end"])
                if key in selected and selected[key]["capability"]["as_of"]==replayed["capability"]["as_of"]:
                    raise StorageError("Ambiguous simultaneous evidence")
                selected[key]=replayed
                outcomes.append(replayed)
        current=list(selected.values())
        method=method_contract(current,baseline["calendar"])
        sources=[{key:s[key] for key in ("probe_id","as_of","implementation_hash","manifest_hash","status","cursor","attempts_total")} for s in states]
        descriptor={"version":"probe-review-v1","sources":sources,"review_implementation":implementation_hash()}
        identifier=digest(canonical(descriptor))
        result={**descriptor,"assessment_id":identifier,"method":method,
                "source_runs_unchanged":True,"network_requests":0,"foundation_ready":False,
                "selection_policy":"latest captured as-of per symbol/endpoint/interval; all prior outcomes retained",
                "calendar_hash":digest(canonical(baseline["calendar"])),
                "boundaries":boundaries(current,baseline["calendar"]),
                "rows":[r["capability"] for r in outcomes],
                "selected_evidence":[{"task":r["task"],"snapshot_id":r["snapshot_id"],"probe_id":r["capability"]["probe_id"]} for r in current],
                "endpoint_contracts":_contracts(dict(baseline,results=current)),
                "limitations":["Sampled minute proxy only; no official auction price, promised fill, exact print time or historical causal availability.",
                  "History boundaries remain unresolved without explicit entitlement evidence; point samples do not prove continuous coverage.",
                  "Sparse action responses do not establish independent vendor event completeness.",
                  "Old source fingerprints are retained for provenance; successful raw evidence is reinterpreted under the review implementation.",
                  "Release-time documentation conflicts; conservative next-day acquisition is used without an exact delivery or finality claim."]}
        target=config.reports_root/"assessments"/identifier
        for name,value in (("capabilities.json",result),("endpoint_contracts.json",result["endpoint_contracts"])):
            data=canonical(value)
            path=target/name
            if path.exists() and path.read_bytes()!=data:
                raise StorageError("Assessment content conflict")
            atomic(path,data)
        lines=["# Offline D2 evidence assessment","",f"Assessment: {identifier}",f"Method: {method['status']}",
               f"Selected source: {method['selected_method']}","Network requests: 0. Original probe records unchanged.","",
               "## Diagnostic checks","","| Symbol | Session | Minute boundaries valid | Summary matches proxy |","| --- | --- | --- | --- |"]
        lines.extend(f"| {c['symbol']} | {c['session']} | {c['minute_boundary_verified']} | {c['summary_matches_minute']} |" for c in method["checks"])
        lines.extend(["","## Blockers"]+["- "+b for b in method["blockers"]]+["","## Limitations"]+["- "+s for s in result["limitations"]])
        atomic(target/"DATA_FEASIBILITY.md",("\n".join(lines)+"\n").encode())
        return result
