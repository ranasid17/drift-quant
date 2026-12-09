"""D5 exact-number conversion and versioned source semantics."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from drift_data.schemas import ContractError
from drift_data.provider.sanitize import RawNumber
from drift_data.provider.aggregate_contract import NY, DAILY_CONTRACT, CONTRACT, daily_label, daily_end

METHOD_CONTRACT = {
 'version':'regular-session-method-v2',
 'interval':'[scheduled_open, scheduled_close)',
 'open':'open of first scheduled minute bar; unavailable if that minute is absent',
 'close':'close of final scheduled minute bar; unavailable if that minute is absent',
 'high_low_volume':'only from complete scheduled minute coverage',
 'print_timestamps':'unknown; retained as null',
 'execution_semantics':'qualifying-trade minute references, not guaranteed fills or auction prices',
 'historical_availability':'unknown',
 'source_docs':'https://massive.com/docs/rest/stocks/aggregates/custom-bars',
}

def instant(value):
    if value.tzinfo is None:
        raise ContractError('Aware timestamp required.')
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')

def decimal_text(value):
    """Canonical exact decimal with no float conversion or rounding."""
    try:
        if isinstance(value,(float,bool)):
            raise ValueError()
        number = Decimal(value)
        if not number.is_finite():
            raise ValueError()
        digits = number.as_tuple().digits
        exponent = number.as_tuple().exponent
        trailing = 0
        for digit in reversed(digits):
            if digit != 0:
                break
            trailing += 1
        # Bound exponent expansion before formatting an untrusted vendor token.
        if number != 0 and (number.adjusted() >= 16 or max(0,-(exponent+trailing)) > 12):
            raise ValueError()
        text = format(number, 'f') if number != 0 else '0'
        if '.' in text:
            text = text.rstrip('0').rstrip('.')
        return text
    except (InvalidOperation, ValueError, TypeError):
        raise ContractError('Decimal exceeds exact v1 representation.') from None

def timestamp(value):
    if not isinstance(value, RawNumber) or not str(value).isdigit() or len(str(value)) > 15:
        raise ContractError('Invalid millisecond timestamp.')
    try:
        return datetime(1970,1,1,tzinfo=timezone.utc) + timedelta(milliseconds=int(value))
    except (OverflowError, ValueError):
        raise ContractError('Invalid millisecond timestamp.') from None

