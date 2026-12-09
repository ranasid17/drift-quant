"""Normalize a frozen exchange calendar without inventing missing sessions."""
from datetime import date, datetime, timedelta, timezone, time
from .contracts import NY

from drift_data.schemas import ContractError, validate_row


def sessions_from_calendar(calendar, start, end, calendar_hash):
    """Build v1 rows from a verified, frozen full calendar and inclusive dates.

    The caller must verify the calendar's source integrity and calendar_hash.
    Neighbor links refer to the supplied full calendar, not a weekday heuristic.
    """
    if calendar.get('calendar') != 'XNYS' or calendar.get('timezone','America/New_York') != 'America/New_York':
        raise ContractError('Unsupported calendar.')
    try:
        lower, upper = date.fromisoformat(start), date.fromisoformat(end)
        if lower > upper:
            raise ValueError()
        source = calendar['sessions']
        days = [date.fromisoformat(s['date']) for s in source]
        if not days or days != sorted(set(days)):
            raise ValueError()
        parsed = []
        for day, s in zip(days, source):
            op, close = (datetime.fromisoformat(s[x]) for x in ('open', 'close'))
            if op.utcoffset() != timedelta(0) or close.utcoffset() != timedelta(0):
                raise ValueError()
            if not timedelta(0) < close-op <= timedelta(hours=6, minutes=30):
                raise ValueError()
            local_open,local_close = op.astimezone(NY),close.astimezone(NY)
            if (day.weekday() >= 5 or local_open.date()!=day or local_close.date()!=day
                    or local_open.time()!=time(9,30) or local_close.time() not in {time(13),time(16)}):
                raise ValueError()
            if parsed and op<=parsed[-1][2]:
                raise ValueError()
            parsed.append((day, op, close))
        out = []
        for i, (day, op, close) in enumerate(parsed):
            if not lower <= day <= upper:
                continue
            instant = lambda x: x.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')
            row = {'schema_version':1, 'calendar_id':'XNYS', 'session_date':day.isoformat(),
                   'open_utc':instant(op), 'close_utc':instant(close),
                   'previous_session': days[i-1].isoformat() if i else None,
                   'next_session': days[i+1].isoformat() if i+1 < len(days) else None,
                   'early_close':close-op < timedelta(hours=6, minutes=30),
                   'calendar_version':calendar['exchange_calendars'], 'calendar_hash':calendar_hash}
            validate_row('sessions', row)
            out.append(row)
        return out
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ContractError('Invalid frozen calendar.') from None
