"""Offline, explicit-bounds acquisition plans. No credentials or provider I/O."""
from datetime import date, datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
import re

from drift_data.storage.store import canonical, digest, _seal, _verify_manifest, StorageError
from drift_data.provider.doctor import atomic
from drift_data.provider.probe_calendar import freeze, availability_calendar
from drift_data.provider.probe_plan import ENDPOINTS, DOCS
from drift_data.provider.aggregate_contract import DAILY_CONTRACT

VERSION="acquisition-v1"
METHOD="regular-session-method-v2"


def source_fingerprint():
    root=Path(__file__).resolve().parents[1]
    sources={str(p.relative_to(root)):digest(p.read_bytes()) for p in sorted(root.rglob("*")) if p.suffix in {".py",".json"}}
    dependencies={n:version(n) for n in ("exchange-calendars","numpy","pandas","tzdata","jsonschema")}
    return digest(canonical({"sources":sources,"dependencies":dependencies}))


def private_root(path):
    """Acquisition roots are dedicated runtime directories, never repository roots."""
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    path.chmod(0o700)


def identifier(value, length=64):
    if not isinstance(value,str) or re.fullmatch(r"[0-9a-f]{%d}"%length,value) is None:
        raise StorageError("Invalid acquisition identifier")
    return value


def chunks(start,end,days):
    current=date.fromisoformat(start)
    final=date.fromisoformat(end)
    while current<=final:
        last=min(final,current+timedelta(days=days-1))
        yield current.isoformat(),last.isoformat()
        current=last+timedelta(days=1)


def check_plan(plan, *, require_current=False):
    from .schemas import validate
    _verify_manifest(plan)
    validate("acquisition_plan",plan)
    descriptor={k:v for k,v in plan.items() if k not in {"plan_id","manifest_hash"}}
    if digest(canonical(descriptor))!=plan["plan_id"] or plan["version"]!=VERSION:
        raise StorageError("Acquisition plan mismatch")
    if require_current and plan["source_fingerprint"]!=source_fingerprint():
        raise StorageError("Acquisition implementation mismatch")
    # Reconstruct task definitions, not only the self-consistent JSON checksum.
    if plan["tasks"]!=tasks_for(plan["selection"],plan["dates"],plan["calendar"]):
        raise StorageError("Acquisition task mismatch")
    return plan


def tasks_for(selection, dates, calendar):
    sessions=calendar["sessions"]
    tasks=[]
    def add(symbol,endpoint,start,end,expected):
        tasks.append({"id":"p%06d"%len(tasks),"symbol":symbol,"endpoint":endpoint,
                      "contract":ENDPOINTS[endpoint],"start":start,"end":end,"sessions":expected})
    for symbol in ("XOM","XLE"):
        add(symbol,"identity",dates["end"],dates["end"],[])
    if selection in {"daily","all"}:
        for symbol in ("XOM","XLE"):
            for start,end in chunks(dates["start"],dates["end"],31):
                expected=[s for s in sessions if start<=s["date"]<=end]
                if expected: add(symbol,"day",start,end,expected)
    # Corporate actions are required for either source; keep all distributions.
    for symbol in ("XOM","XLE"):
        for start,end in chunks(dates["actions_start"],dates["end"],90):
            for endpoint in ("dividends","splits"):
                add(symbol,endpoint,start,end,[])
    if selection in {"minute","all"}:
        for symbol in ("XOM","XLE"):
            for session in sessions:
                if dates["minute_start"]<=session["date"]<=dates["end"]:
                    add(symbol,"minute",session["date"],session["date"],[session])
    return tasks


def create_plan(config, *, start, end=None, selection="daily", minute_start=None,
                actions_start=None, as_of=None, now=None):
    started=now or datetime.now(timezone.utc)
    captured=as_of or started
    if captured.tzinfo is None or captured>started or selection not in {"daily","minute","all"}:
        raise ValueError("Invalid acquisition scope")
    start=date.fromisoformat(start).isoformat()
    minute_start=date.fromisoformat(minute_start or start).isoformat()
    default_actions=min(start,minute_start) if selection=="all" else minute_start if selection=="minute" else start
    actions_start=date.fromisoformat(actions_start or default_actions).isoformat()
    calendar=availability_calendar(freeze(captured),captured)
    eligible_end=calendar["sessions"][-1]["date"]
    end=date.fromisoformat(end).isoformat() if end else eligible_end
    if end>eligible_end or start>end or minute_start>end or actions_start>end or min(start,minute_start)<"2003-09-10":
        raise ValueError("Dates outside eligible acquisition window")
    lower=min(start,minute_start) if selection=="all" else minute_start if selection=="minute" else start
    calendar=dict(calendar,sessions=[s for s in calendar["sessions"] if lower<=s["date"]<=end])
    if not calendar["sessions"]:
        raise ValueError("No exchange sessions in requested interval")
    dates={"start":start,"end":end,"minute_start":minute_start,"actions_start":actions_start,
           "latest_calendar_eligible_end":eligible_end,"last_requested_session":calendar["sessions"][-1]["date"]}
    tasks=tasks_for(selection,dates,calendar)
    if len(tasks)>50000:
        raise ValueError("Acquisition plan too large")
    descriptor={"schema_version":1,"version":VERSION,"selection":selection,"symbols":["XOM","XLE"],"currency":"USD",
                "as_of":captured.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z"),
                "source_fingerprint":source_fingerprint(),"dates":dates,"calendar":calendar,"tasks":tasks,
                "host":"api.polygon.io","price_method":METHOD,
                "contracts":{k:{"id":ENDPOINTS[k],"docs_url":DOCS[k],"adjusted":False if k in {"day","minute"} else None} for k in ("identity","day","minute","dividends","splits")},
                "policy":{"requests_per_minute":5,"base_bar_limit":5000,"daily_chunk_days":31,"action_chunk_days":90,
                          "minute_partition":"one scheduled session","availability":"prior_eastern_calendar_day_v1","daily_timestamp_contract":DAILY_CONTRACT},
                "estimate":{"minimum_requests":len(tasks),"minimum_rate_limited_seconds":max(0,len(tasks)-1)*12},
                "limitations":["Requested dates are not an entitlement guarantee; denials and gaps remain explicit.",
                   "No automatic common-envelope trimming; daily/minute/action sources retain their own requested bounds.",
                   "Daily OHLCV is vendor daily data, not the accepted minute-boundary session proxy.",
                   "The first return needs a prior-session close; request that date explicitly if required.",
                   "Raw acquisition is not normalization, total returns, full quality acceptance or a transactional provider vintage."]}
    plan=_seal(dict(descriptor,plan_id=digest(canonical(descriptor))))
    check_plan(plan,require_current=True)
    private_root(config.data_root)
    path=config.data_root/"acquisition_plans"/plan["plan_id"]/"plan.json"
    if path.exists() and path.read_bytes()!=canonical(plan):
        raise StorageError("Plan content conflict")
    atomic(path,canonical(plan))
    return plan


def load_plan(config, plan_id):
    path=config.data_root/"acquisition_plans"/identifier(plan_id)/"plan.json"
    plan=check_plan(_verify_manifest(__import__("json").loads(path.read_bytes())))
    if plan["plan_id"]!=plan_id:raise StorageError("Plan identifier mismatch")
    return plan
