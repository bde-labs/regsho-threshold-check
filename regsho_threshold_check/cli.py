import argparse
import sys
from pathlib import Path

from .errors import InputError
from .inputs import decode_ascii, parse_calendar_text, parse_ftd_text, parse_shares_text, parse_stated_text
from .evaluate import evaluate


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description='Check synthetic threshold-security series')
    parser.add_argument('--calendar', required=True)
    parser.add_argument('--shares', required=True)
    parser.add_argument('--stated')
    parser.add_argument('--exit-reading', choices=('strict-below', 'not-exceed'), default='strict-below')
    parser.add_argument('ftd_file')
    args = parser.parse_args(argv)
    def read(path, parse):
        try:
            return parse(decode_ascii(Path(path).read_bytes(), path))
        except (InputError, OSError) as exc:
            raise InputError(f'{path}: {exc}') from exc
    try:
        calendar = read(args.calendar, parse_calendar_text)
        shares = read(args.shares, parse_shares_text)
        stated = read(args.stated, lambda text: parse_stated_text(text, calendar)) if args.stated else None
        records = read(args.ftd_file, parse_ftd_text)
    except InputError as exc:
        print(f'input error: {exc}', file=sys.stderr)
        return 2
    lines, code = evaluate(records, calendar, shares, stated, args.exit_reading)
    for line in lines:
        print(line)
    return code


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:])
