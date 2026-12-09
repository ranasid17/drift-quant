"""Versioned daily aggregate timestamp semantics; pure offline interpretation."""
from datetime import datetime, timedelta, timezone, time
from zoneinfo import ZoneInfo
from importlib.resources import files
from drift_data.schemas import ContractError

with files('tzdata').joinpath('zoneinfo/America/New_York').open('rb') as zone_file:
    NY = ZoneInfo.from_file(zone_file,key='America/New_York')
DAILY_CONTRACT = 'aggregates-day-et-overnight-20261207-v1'
CONTRACT = {
 'version': DAILY_CONTRACT, 'effective_session': '2026-12-07',
 'before': '00:00 Eastern on the labelled date',
 'after': '21:00 Eastern on the preceding calendar date',
 'docs_url': 'https://massive.com/docs/rest/stocks/aggregates/custom-bars',
 'reviewed_on': '2026-12-09',
 'scope': 'vendor aggregate, includes sessions outside regular trading hours',
 'timezone_source': 'installed pinned tzdata package; no host timezone lookup',
}

def daily_label(value):
    if value.tzinfo is None:
        raise ContractError('Aware daily timestamp required.')
    local = value.astimezone(NY)
    if local.time() == time(0) and local.date().isoformat() < '2026-12-07':
        return local.date().isoformat()
    label = (local.date()+timedelta(days=1)).isoformat()
    if local.time() == time(21) and label >= '2026-12-07':
        return label
    raise ContractError('Daily timestamp violates versioned endpoint contract.')

def daily_end(label):
    """End at next labelled day's vendor start, accounting for the transition."""
    day = datetime.fromisoformat(label).date()+timedelta(days=1)
    if day.isoformat() >= '2026-12-07':
        return datetime.combine(day-timedelta(days=1), time(21), NY).astimezone(timezone.utc)
    return datetime.combine(day,time(0),NY).astimezone(timezone.utc)
