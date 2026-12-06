from typing import Optional


def compare_periods(
    computed: list[tuple[str, Optional[str]]],
    stated: list[tuple[str, Optional[str]]],
) -> list[tuple[str, str]]:
    result = []
    for i in range(max(len(computed), len(stated))):
        if i >= len(stated):
            ce = computed[i][0]
            result.append((ce, f'listed-never: computed entry {ce} has no stated listing period'))
            continue
        if i >= len(computed):
            se = stated[i][0]
            result.append((se, f'listed-unsupported: stated listing period from {se} has no computed listing period'))
            continue
        ce, cx = computed[i]
        se, sx = stated[i]
        if se < ce:
            result.append((se, f'listed-too-early: stated entry {se} is before computed entry {ce}'))
        elif se > ce:
            result.append((ce, f'listed-too-late: stated entry {se} is after computed entry {ce}'))
        if cx != sx:
            if cx is None:
                result.append((sx, f'delisted-too-early: stated exit {sx}; computed listing continues past the last calendar date'))
            elif sx is None:
                result.append((cx, f'delisted-too-late: stated list never removes it; computed exit {cx}'))
            elif sx < cx:
                result.append((sx, f'delisted-too-early: stated exit {sx} is before computed exit {cx}'))
            else:
                result.append((cx, f'delisted-too-late: stated exit {sx} is after computed exit {cx}'))
    return result
