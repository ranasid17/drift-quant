"""Partition coverage diagnostics over verified raw pages; no financial transforms."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from drift_data.provider.probe_calendar import milliseconds
from drift_data.provider.probe_evidence import identity_details
from drift_data.provider.sanitize import decode, RawNumber
from drift_data.provider.aggregate_contract import DAILY_CONTRACT, daily_label
from drift_data.storage.store import StorageError

NY=ZoneInfo("America/New_York")


def url_for(task, host):
    symbol,endpoint=task["symbol"],task["endpoint"]
    if endpoint=="identity":
        path="/v3/reference/tickers/"+symbol; query={"date":task["end"]}
    elif endpoint in {"day","minute"}:
        if endpoint=="minute":
            session=task["sessions"][0]
            lower,upper=str(milliseconds(session["open"])),str(milliseconds(session["close"])-1)
        else: lower,upper=task["start"],task["end"]
        path=f"/v2/aggs/ticker/{symbol}/range/1/{endpoint}/{lower}/{upper}"
        query={"adjusted":"false","sort":"asc","limit":"5000"}
    else:
        path="/stocks/v1/"+endpoint
        field="ex_dividend_date" if endpoint=="dividends" else "execution_date"
        query={"ticker":symbol,field+".gte":task["start"],field+".lte":task["end"],"sort":field+".asc","limit":"1000"}
    return "https://"+host+path+"?"+urlencode(query)


def diagnose(task, pages, *, daily_contract=None):
    if daily_contract not in {None,DAILY_CONTRACT}:
        raise StorageError("Unknown daily timestamp contract")
    rows=[];refs=[];errors=[]
    for page in pages:
        payload=decode(page.sanitized_body)
        value=payload.get("results",[])
        rows.extend(value if isinstance(value,list) else [value])
        refs.append({"page_index":page.page_index,"json_pointer":"/results","content_hash":page.storage_hash})
        if task["endpoint"] in {"day","minute"}:
            if payload.get("adjusted") is not False: errors.append("adjustment_mismatch")
            count=payload.get("queryCount")
            if count is not None and (not isinstance(count,RawNumber) or not str(count).isdigit() or len(str(count))>4 or int(count)>=5000):
                errors.append("possible_base_bar_truncation")
    endpoint=task["endpoint"]
    outcome={"row_count":len(rows),"source_pages":refs,"errors":[],"missing":[],"coverage_complete":False,
             "action_query_complete":None,"vendor_event_completeness":"unverified"}
    if endpoint=="identity":
        identity=identity_details(task["symbol"],rows[0]) if len(rows)==1 else {"verified":False}
        outcome["identity"]=identity
        if not identity["verified"]: errors.append("identity_unverified")
    elif endpoint in {"day","minute"}:
        times=[];days=[]
        for row in rows:
            try:
                if not isinstance(row.get("t"),RawNumber) or not str(row["t"]).isdigit(): raise ValueError()
                stamp=int(row["t"]);times.append(stamp)
                day=(daily_label(datetime.fromtimestamp(stamp/1000,timezone.utc)) if endpoint=="day" and daily_contract else datetime.fromtimestamp(stamp/1000,timezone.utc).astimezone(NY).date().isoformat());days.append(day)
                if not task["start"]<=day<=task["end"]: errors.append("observations_outside_request")
                values={k:Decimal(row[k]) for k in ("o","h","l","c","v") if isinstance(row.get(k),RawNumber)}
                if len(values)!=5 or any(not v.is_finite() for v in values.values()) or any(values[k]<=0 for k in ("o","h","l","c")) or values["v"]<0:
                    errors.append("invalid_bar")
                elif not values["l"]<=min(values["o"],values["c"])<=max(values["o"],values["c"])<=values["h"]:
                    errors.append("invalid_ohlc")
            except (KeyError,TypeError,ValueError,OverflowError,OSError,InvalidOperation): errors.append("invalid_bar")
        if len(times)!=len(set(times)) or times!=sorted(times): errors.append("duplicate_or_unordered_timestamp")
        if endpoint=="day":
            expected={s["date"] for s in task["sessions"]}
            if len(days)!=len(set(days)) or set(days)-expected: errors.append("unexpected_daily_session")
            if daily_contract is None and any(datetime.fromtimestamp(t/1000,NY).time().isoformat()!="00:00:00" for t in times): errors.append("unexpected_daily_timestamp")
            outcome["missing"]=sorted(expected-set(days))
        else:
            session=task["sessions"][0]
            lower,upper=milliseconds(session["open"]),milliseconds(session["close"])
            if any(not lower<=t<upper or (t-lower)%60000 for t in times): errors.append("invalid_minute_timestamp")
            outcome["missing"]=sorted(set(range(lower,upper,60000))-set(times))
            outcome["boundary_bars_present"]=lower in times and upper-60000 in times
            outcome["expected_minutes"]=(upper-lower)//60000
        outcome["observed_start"]=min(days) if days else None
        outcome["observed_end"]=max(days) if days else None
    else:
        field="ex_dividend_date" if endpoint=="dividends" else "execution_date"
        for row in rows:
            try:
                day=__import__("datetime").date.fromisoformat(row[field]).isoformat()
                if not task["start"]<=day<=task["end"]: errors.append("observations_outside_request")
                if row.get("ticker")!=task["symbol"]: errors.append("foreign_ticker")
            except (KeyError,TypeError,ValueError): errors.append("invalid_action_date")
        outcome["action_query_complete"]=not errors
        outcome["empty_no_events"]=not rows
        outcome["classification_complete"]=False
    outcome["errors"]=sorted(set(errors))
    outcome["coverage_complete"]=not errors and not outcome["missing"]
    return outcome
