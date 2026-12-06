import datetime
import json
import re
from typing import NamedTuple, Optional

from .errors import InputError


class Record(NamedTuple):
    date: str
    cusip: str
    quantity: int


def decode_ascii(data: bytes, name: str) -> str:
    try:
        return data.decode('ascii')
    except UnicodeDecodeError as exc:
        raise InputError('non-ASCII input') from exc


def match(pattern, value):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def date8(value):
    if not match(r'[0-9]{8}', value):
        raise InputError('invalid date')
    try:
        datetime.date(int(value[:4]), int(value[4:6]), int(value[6:]))
    except ValueError as exc:
        raise InputError('invalid date') from exc
    if value < '20080916':
        raise InputError('date before 20080916')
    return value


def lines(text, empty_ok=False):
    text = text.replace('\r\n', '\n')
    if '\r' in text:
        raise InputError('bare carriage return')
    if not text and empty_ok:
        return []
    result = text.split('\n')
    if result[-1] == '':
        result.pop()
    if not result or any(not line for line in result):
        raise InputError('empty line')
    return result


def parse_ftd_text(text: str) -> list[Record]:
    result = []
    header = 'SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE'
    for i, line in enumerate(lines(text, True)):
        if i == 0 and line == header:
            continue
        fields = line.split('|')
        if len(fields) != 6:
            raise InputError('invalid FTD field count')
        date, cusip, symbol, quantity, description, price = fields
        date8(date)
        if not all((match(r'[0-9A-Z]{9}', cusip), match(r'[A-Z0-9.\-]{0,10}', symbol),
                    match(r'0|[1-9][0-9]{0,11}', quantity),
                    match(r'[\x20-\x7e]{0,30}', description),
                    match(r'\.|(0|[1-9][0-9]{0,9})(\.[0-9]{1,6})?', price))):
            raise InputError('invalid FTD field')
        result.append(Record(date, cusip, int(quantity)))
    return result


def parse_calendar_text(text: str) -> list[str]:
    result = lines(text)
    for date in result:
        date8(date)
    if any(a >= b for a, b in zip(result, result[1:])):
        raise InputError('calendar must be strictly ascending')
    return result


def json_object(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise InputError('duplicate JSON key')
            result[key] = value
        return result
    def constant(value):
        raise InputError('invalid JSON constant')
    try:
        result = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, RecursionError) as exc:
        raise InputError('invalid JSON') from exc
    if not isinstance(result, dict):
        raise InputError('expected JSON object')
    return result


def parse_shares_text(text: str) -> dict[str, list[tuple[str, int]]]:
    result = {}
    for cusip, entries in json_object(text).items():
        if not match(r'[0-9A-Z]{9}', cusip) or not isinstance(entries, dict) or not entries:
            raise InputError('invalid shares entry')
        values = []
        for date, shares in entries.items():
            if not match(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', date):
                raise InputError('invalid shares date')
            compact = date.replace('-', '')
            # Shares effective dates may precede the FTD cutoff.
            try:
                datetime.date(int(compact[:4]), int(compact[4:6]), int(compact[6:]))
            except ValueError as exc:
                raise InputError('invalid shares date') from exc
            if not match(r'[1-9][0-9]{0,14}', shares):
                raise InputError('invalid shares value')
            values.append((compact, int(shares)))
        result[cusip] = sorted(values)
    return result


def parse_stated_text(text: str, calendar: list[str]) -> dict[str, list[tuple[str, Optional[str]]]]:
    result = {}
    for cusip, value in json_object(text).items():
        if not match(r'[0-9A-Z]{9}', cusip):
            raise InputError('invalid CUSIP')
        periods = value if isinstance(value, list) else [value]
        if not periods:
            raise InputError('empty periods')
        parsed = []
        for period in periods:
            if not isinstance(period, dict) or set(period) != {'on_list_from', 'off_list_from'}:
                raise InputError('invalid period')
            start, end = period['on_list_from'], period['off_list_from']
            if not isinstance(start, str) or start not in calendar or (end is not None and (not isinstance(end, str) or end not in calendar or end <= start)):
                raise InputError('invalid period date')
            if parsed and (parsed[-1][1] is None or start < parsed[-1][1]):
                raise InputError('overlapping or unordered periods')
            parsed.append((start, end))
        result[cusip] = parsed
    return result
