from typing import Optional

from .compare import compare_periods
from .inputs import Record
from .rules import lifecycle


def evaluate(
    records: list[Record],
    calendar: list[str],
    shares: dict[str, list[tuple[str, int]]],
    stated: Optional[dict[str, list[tuple[str, Optional[str]]]]],
    reading: str,
) -> tuple[list[str], int]:
    output = []
    order = {'ftd-parse': 0, 'qualify-day': 1, 'entry-exit': 2, 'stated-compare': 3}
    event_order = {'entered': 0, 'boundary-ambiguous': 1, 'aggregate-fail-days': 2, 'exited': 3, 'not-evaluated': 4}
    def emit(cusip, date, check, severity, message):
        tie = event_order[message.split(':', 1)[0]] if check == 'entry-exit' else 0
        output.append((cusip, date, order[check], tie, len(output), f'{cusip} {date} {check} {severity}: {message}', severity))
    not_evaluated = 'not-evaluated: entry and exit not computed because of errors for this CUSIP'
    dates = set(calendar)
    for cusip in sorted({r.cusip for r in records} | (set(stated) if stated is not None else set())):
        quantities = {}
        errors = []
        for record in records:
            if record.cusip != cusip:
                continue
            if record.date not in dates:
                message = 'date-not-in-calendar: settlement date is not in the calendar'
            elif record.date in quantities:
                message = 'duplicate-record: second record for this CUSIP and settlement date'
            else:
                quantities[record.date] = record.quantity
                continue
            emit(cusip, record.date, 'ftd-parse', 'error', message)
            errors.append(record.date)
        if errors:
            emit(cusip, min(errors), 'entry-exit', 'info', not_evaluated)
            continue
        series = []
        values = shares.get(cusip, [])
        pos, current = 0, None
        for date in calendar:
            while pos < len(values) and values[pos][0] <= date:
                current = values[pos][1]
                pos += 1
            q = quantities.get(date, 0)
            if q >= 10000 and current is None:
                emit(cusip, date, 'qualify-day', 'error', 'missing-shares: no shares-outstanding entry on or before this date')
                emit(cusip, date, 'entry-exit', 'info', not_evaluated)
                break
            series.append((date, q, current))
        else:
            periods, events = lifecycle(series, reading)
            for date, severity, message in events:
                emit(cusip, date, 'entry-exit', severity, message)
            if stated is not None:
                for date, message in compare_periods(periods, stated.get(cusip, [])):
                    emit(cusip, date, 'stated-compare', 'error', message)
    output.sort(key=lambda item: item[:5])
    return [item[5] for item in output], int(any(item[6] == 'error' for item in output))
