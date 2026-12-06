import json
import subprocess
import sys
import unittest
from pathlib import Path

from regsho_threshold_check.errors import InputError
from regsho_threshold_check.inputs import decode_ascii, parse_calendar_text, parse_ftd_text, parse_shares_text, parse_stated_text
from regsho_threshold_check.evaluate import evaluate
from regsho_threshold_check.rules import lifecycle

ROOT = Path(__file__).resolve().parent.parent
CAL = parse_calendar_text((ROOT / 'samples/calendar.txt').read_text())
C = '000000AA1'
HEADER = 'SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE'


def row(date, q, cusip=C, price='1'):
    return f'{date}|{cusip}|TEST|{q}|TEST|{price}'


def run_series(qs, reading='strict-below', shares=1000000, calendar=CAL, stated=None):
    records = parse_ftd_text('\n'.join(row(d, q) for d, q in zip(calendar, qs) if q is not None))
    values = parse_shares_text(json.dumps({C: {'2026-11-01': str(shares)}}))
    return evaluate(records, calendar, values, stated, reading)


class Tests(unittest.TestCase):
    def test_five_days_12000_enters_on_day_5(self):
        periods, events = lifecycle([(d, 12000, 1000000) for d in CAL[:5]], 'strict-below')
        self.assertEqual(periods, [(CAL[4], None)])
        self.assertIn('entered:', events[0][2])

    def test_missing_record_breaks_run(self):
        lines, _ = run_series([12000, 12000, None] + [12000]*5)
        self.assertTrue(any(CAL[7] in line and 'entered:' in line for line in lines))

    def test_zero_quantity_record_is_zero(self):
        self.assertEqual(run_series([12000, 12000, 0]+[12000]*5), run_series([12000, 12000, None]+[12000]*5))

    def test_exactly_10000_qualifies(self):
        self.assertTrue(any('entered:' in x for x in run_series([10000]*5)[0]))

    def test_percentage_binds_at_5m_shares(self):
        for q in (20000, 24999):
            self.assertEqual(run_series([q]*5, shares=5000000)[0], [])
        self.assertTrue(any('entered:' in x for x in run_series([25000]*5, shares=5000000)[0]))

    def test_exit_after_five_low_days(self):
        periods, _ = lifecycle([(d, q, 1000000) for d, q in zip(CAL, [12000]*5+[9999]*5)], 'strict-below')
        self.assertEqual(periods, [(CAL[4], CAL[9])])
        lines, _ = run_series([12000]*5+[9999]*5)
        self.assertTrue(any(CAL[8] in x and 'count=5' in x for x in lines))
        self.assertTrue(any(CAL[9] in x and 'exited:' in x for x in lines))

    def test_dip_resets_exit_run(self):
        lines, _ = run_series([12000]*5+[9999]*4+[12000]+[9999]*5)
        self.assertTrue(any(CAL[14] in x and 'exited:' in x for x in lines))
        self.assertTrue(any(CAL[13] in x and 'count=10' in x for x in lines))

    def test_boundary_ambiguity_both_readings(self):
        for reading in ('strict-below', 'not-exceed'):
            series = [(d, q, 1000000) for d, q in zip(CAL[:10], [12000]*5+[10000]*5)]
            periods, _ = lifecycle(series, reading)
            self.assertEqual(periods, [(CAL[4], CAL[9] if reading == 'not-exceed' else None)])
            lines, code = run_series([12000]*5+[10000]*5, reading, calendar=CAL[:10])
            warns = [x for x in lines if 'boundary-ambiguous:' in x]
            self.assertEqual(warns, [
                f'{C} {date} entry-exit warn: boundary-ambiguous: fails 10000 equal the level for 1000000 shares outstanding; qualifying under strict-below, toward exit under not-exceed; reading used: {reading}'
                for date in CAL[5:10]
            ])
            exits = [x for x in lines if 'exited:' in x]
            expected_exit = f'{C} {CAL[9]} entry-exit info: exited: fifth consecutive settlement day that counts toward exit; reading used: {reading}'
            self.assertEqual(exits, [expected_exit] if reading == 'not-exceed' else [])
            self.assertEqual(code, 0)

    def test_reentry_after_exit(self):
        series = [(d, q, 1000000 if q else None) for d, q in zip(CAL, [12000]*5+[0]*5+[12000]*5)]
        periods, events = lifecycle(series, 'strict-below')
        self.assertEqual(periods, [(CAL[4], CAL[9]), (CAL[14], None)])
        self.assertFalse(any(e[0] == CAL[8] and 'aggregate' in e[2] for e in events))

    def test_latest_shares_entry_applies(self):
        records = parse_ftd_text('\n'.join(row(d, 12000) for d in CAL[:10]))
        for date, enters in [('2026-11-06', False), ('2026-11-09', True)]:
            shares = parse_shares_text(json.dumps({C: {'2026-11-01': '1000000', date: '5000000'}}))
            lines, _ = evaluate(records, CAL[:10], shares, None, 'strict-below')
            self.assertEqual(any('entered:' in x for x in lines), enters)
            self.assertEqual(any('exited:' in x for x in lines), enters)

    def test_missing_shares_only_when_needed(self):
        for q, code in [(12000, 1), (9999, 0)]:
            lines, actual = evaluate(parse_ftd_text(row(CAL[0], q)), CAL, {}, None, 'strict-below')
            self.assertEqual(actual, code)
            expected = [
                f'{C} {CAL[0]} qualify-day error: missing-shares: no shares-outstanding entry on or before this date',
                f'{C} {CAL[0]} entry-exit info: not-evaluated: entry and exit not computed because of errors for this CUSIP',
            ] if code else []
            self.assertEqual(lines, expected)

    def test_calendar_gap_and_unknown_date_errors(self):
        lines, code = evaluate(parse_ftd_text(row('20261121', 1)), CAL, {}, None, 'strict-below')
        self.assertEqual(code, 1)
        self.assertEqual(lines, [
            f'{C} 20261121 ftd-parse error: date-not-in-calendar: settlement date is not in the calendar',
            f'{C} 20261121 entry-exit info: not-evaluated: entry and exit not computed because of errors for this CUSIP',
        ])
        for text in ('20261102\n20261102', '20261103\n20261102'):
            with self.assertRaises(InputError): parse_calendar_text(text)

    def test_duplicate_record_error(self):
        lines, code = evaluate(parse_ftd_text('\n'.join([row(CAL[1], 1)]*2)), CAL, {}, None, 'strict-below')
        self.assertEqual(code, 1)
        self.assertIn('duplicate-record', lines[0])
        self.assertIn('not-evaluated', lines[1])

    def test_price_dot_accepted(self):
        for price in ('.', '0', '10.25', '4.5'):
            self.assertEqual(len(parse_ftd_text(row(CAL[0], 1, price=price))), 1)

    def test_header_only_first_line_and_crlf(self):
        self.assertEqual(len(parse_ftd_text(HEADER+'\r\n'+row(CAL[0], 1)+'\r\n')), 1)
        with self.assertRaises(InputError): parse_ftd_text(row(CAL[0], 1)+'\n'+HEADER)

    def test_aggregate_fail_days_wording(self):
        line = next(x for x in run_series([12000]*5+[9999]*5)[0] if 'aggregate-fail-days:' in x)
        self.assertEqual(line, "000000AA1 20261112 entry-exit info: aggregate-fail-days: count=5 listed settlement days in a row with aggregate fails above zero, ending on this date (aggregate days; Rule 203(b)(3)'s 13 days apply to each clearing participant, which this file cannot show)")

    def test_stated_list_too_early_and_never(self):
        other = '000000BB2'
        records = parse_ftd_text('\n'.join(row(d, 12000, c) for c in (C, other) for d in CAL[:5]))
        shares = parse_shares_text(json.dumps({c: {'2026-11-01': '1000000'} for c in (C, other)}))
        stated = parse_stated_text(json.dumps({C: {'on_list_from': CAL[3], 'off_list_from': CAL[9]}}), CAL)
        lines, code = evaluate(records, CAL, shares, stated, 'strict-below')
        self.assertEqual(code, 1)
        self.assertEqual([x for x in lines if 'stated-compare' in x], [
            '000000AA1 20261105 stated-compare error: listed-too-early: stated entry 20261105 is before computed entry 20261106',
            '000000BB2 20261106 stated-compare error: listed-never: computed entry 20261106 has no stated listing period',
        ])

    def test_stated_list_too_late_and_unsupported(self):
        other = '000000BB2'
        records = parse_ftd_text('\n'.join(row(d, 12000) for d in CAL[:5]))
        shares = parse_shares_text(json.dumps({C: {'2026-11-01': '1000000'}}))
        stated = parse_stated_text(json.dumps({
            C: {'on_list_from': CAL[6], 'off_list_from': CAL[9]},
            other: {'on_list_from': CAL[6], 'off_list_from': None},
        }), CAL)
        lines, code = evaluate(records, CAL, shares, stated, 'strict-below')
        self.assertEqual(code, 1)
        self.assertEqual([x for x in lines if 'stated-compare' in x], [
            '000000AA1 20261106 stated-compare error: listed-too-late: stated entry 20261110 is after computed entry 20261106',
            '000000BB2 20261110 stated-compare error: listed-unsupported: stated listing period from 20261110 has no computed listing period',
        ])

    def test_stated_delist_branches(self):
        cases = [
            ([12000]*5+[9999]*10, CAL[7], '20261111 stated-compare error: delisted-too-early: stated exit 20261111 is before computed exit 20261113'),
            ([12000]*5+[9999]*10, CAL[10], '20261113 stated-compare error: delisted-too-late: stated exit 20261116 is after computed exit 20261113'),
            ([12000]*5+[9999]*10, None, '20261113 stated-compare error: delisted-too-late: stated list never removes it; computed exit 20261113'),
            ([12000]*15, CAL[9], '20261113 stated-compare error: delisted-too-early: stated exit 20261113; computed listing continues past the last calendar date'),
        ]
        for quantities, exit_date, expected in cases:
            with self.subTest(exit_date=exit_date, quantities=quantities):
                stated = parse_stated_text(json.dumps({C: {'on_list_from': CAL[4], 'off_list_from': exit_date}}), CAL)
                lines, code = run_series(quantities, stated=stated)
                self.assertEqual(code, 1)
                self.assertEqual([x for x in lines if 'stated-compare' in x], [C + ' ' + expected])

    def test_stated_exact_match_two_periods_clean(self):
        stated = {C: [(CAL[4], CAL[9]), (CAL[14], None)]}
        for value in (stated, None):
            lines, code = run_series([12000]*5+[None]*5+[12000]*5, stated=value)
            self.assertEqual(code, 0)
            self.assertFalse(any('stated-compare' in x for x in lines))

    def test_malformed_ftd_inputs(self):
        good = row(CAL[0], 12000)
        cases = ['|'.join(good.split('|')[:-1]), good+'|x', good.replace(CAL[0], '20261131'), good.replace(CAL[0], '20080915')]
        cases += [good.replace('|12000|', '|'+q+'|') for q in ('1,000', '12.5', '-1', '012000')]
        cases += [good[:-1]+p for p in ('abc', '1.')]
        cases += [good.replace(C, x) for x in ('000000aa1', '000000AA')]
        cases += [good.replace('|TEST|', '|ABCDEFGHIJK|', 1), good.replace('|12000|TEST|', '|12000|'+('x'*31)+'|'), good.replace('|12000|TEST|', '|12000|a\tb|'), good+'\r', good+'\n\n'+good]
        for text in cases:
            with self.subTest(text=text), self.assertRaises(InputError): parse_ftd_text(text)
        for data in (b'\xc3\xa9', b'\xef\xbb\xbf'):
            with self.assertRaises(InputError): decode_ascii(data, 'test')

    def test_malformed_calendar_inputs(self):
        for text in ('', '20261102\n\n20261103', '20261131', '20080915'):
            with self.subTest(text=text), self.assertRaises(InputError): parse_calendar_text(text)

    def test_malformed_shares_inputs(self):
        cases = ['{"000000AA1":{"2026-11-01":1}}', '{"000000AA1":{"2026-11-01":"0"}}', '{"000000AA1":{"2026-11-01":"01000"}}', '{"000000AA1":{"2026-13-01":"1"}}', '{"000000AA1":{"20261101":"1"}}', '{"000000AA1":{},"000000AA1":{}}', '{"000000aa1":{"2026-11-01":"1"}}', '{"000000AA1":{}}', '[]', '{"x":NaN}', '{']
        for text in cases:
            with self.subTest(text=text), self.assertRaises(InputError): parse_shares_text(text)

    def test_malformed_stated_inputs(self):
        def p(a, b): return {'on_list_from': a, 'off_list_from': b}
        cases = [p(CAL[1], CAL[1]), p(CAL[1], CAL[0]), p('20261121', None), [p(CAL[0], CAL[3]), p(CAL[2], None)], [p(CAL[0], None), p(CAL[2], None)], dict(p(CAL[0], None), extra=1), {'on_list_from': CAL[0]}, [], p(5, None)]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(InputError): parse_stated_text(json.dumps({C:value}), CAL)
        with self.assertRaises(InputError): parse_stated_text(json.dumps({'000000aa1':p(CAL[0], None)}), CAL)

    def cli(self, *args):
        return subprocess.run([sys.executable, '-B', '-m', 'regsho_threshold_check', *args], cwd=ROOT, capture_output=True, text=True)

    def sample(self, name, *extra):
        base = f'samples/{name}'
        return self.cli('--calendar', 'samples/calendar.txt', '--shares', base+'/shares.json', '--stated', base+'/stated.json', *extra, base+'/ftd.txt')

    def test_cli_clean_sample_exit_0(self):
        result = self.sample('clean')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, (ROOT/'samples/clean/expected.txt').read_text())

    def test_cli_bad_sample_exit_1(self):
        result = self.sample('bad')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, (ROOT/'samples/bad/expected.txt').read_text())

    def test_cli_exit_reading_not_exceed(self):
        result = self.sample('bad', '--exit-reading', 'not-exceed')
        self.assertEqual(result.returncode, 1)
        self.assertIn('000000DD4 20261113 entry-exit info: exited: fifth consecutive settlement day that counts toward exit; reading used: not-exceed', result.stdout)

    def test_cli_usage_and_input_errors_exit_2(self):
        cal = ['--calendar', 'samples/calendar.txt']
        shares = ['--shares', 'samples/clean/shares.json']
        ftd = ['samples/clean/ftd.txt']
        for args in (shares+ftd, cal+ftd, cal+shares, cal+shares+['--exit-reading', 'below']+ftd, cal+shares+['missing'], ['--calendar', 'samples/clean/shares.json']+shares+ftd):
            with self.subTest(args=args):
                result = self.cli(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')
