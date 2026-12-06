from typing import Optional


def qualifies(q: int, s: Optional[int]) -> bool:
    return q >= 10000 and q * 1000 >= s * 5


def exit_day(q: int, s: Optional[int], reading: str) -> bool:
    if q < 10000:
        return True
    if reading == 'strict-below':
        return not qualifies(q, s)
    return q <= 10000 or q * 1000 <= s * 5


def is_boundary(q: int, s: Optional[int]) -> bool:
    return q >= 10000 and qualifies(q, s) and (q == 10000 or q * 1000 == s * 5)


def lifecycle(
    series: list[tuple[str, int, Optional[int]]], reading: str
) -> tuple[list[tuple[str, Optional[str]]], list[tuple[str, str, str]]]:
    periods, events = [], []
    entry = None
    entry_index = 0
    run = 0

    def aggregate(last):
        count = 0
        for i in range(last, entry_index - 1, -1):
            if series[i][1] <= 0:
                break
            count += 1
        if count:
            events.append((series[last][0], 'info', f"aggregate-fail-days: count={count} listed settlement days in a row with aggregate fails above zero, ending on this date (aggregate days; Rule 203(b)(3)'s 13 days apply to each clearing participant, which this file cannot show)"))

    for i, (date, q, s) in enumerate(series):
        if entry is None:
            run = run + 1 if qualifies(q, s) else 0
            if run == 5:
                entry, entry_index, run = date, i, 0
                events.append((date, 'info', 'entered: fifth consecutive qualifying settlement day'))
        else:
            if is_boundary(q, s):
                events.append((date, 'warn', f'boundary-ambiguous: fails {q} equal the level for {s} shares outstanding; qualifying under strict-below, toward exit under not-exceed; reading used: {reading}'))
            run = run + 1 if exit_day(q, s, reading) else 0
            if run == 5:
                aggregate(i - 1)
                events.append((date, 'info', f'exited: fifth consecutive settlement day that counts toward exit; reading used: {reading}'))
                periods.append((entry, date))
                entry, run = None, 0
    if entry is not None:
        aggregate(len(series) - 1)
        periods.append((entry, None))
    return periods, events
