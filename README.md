# regsho-threshold-check

Recompute Reg SHO threshold-list entry and exit from fails-to-deliver records and compare the result with stated listing periods.

[![Checks](https://github.com/bde-labs/regsho-threshold-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/regsho-threshold-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/regsho-threshold-check regsho-threshold-check --calendar calendar.txt --shares shares.json ftd.txt

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/regsho-threshold-check
regsho-threshold-check --calendar calendar.txt --shares shares.json ftd.txt

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/regsho-threshold-check.git && cd regsho-threshold-check
python3 -B -m regsho_threshold_check --calendar samples/calendar.txt --shares samples/bad/shares.json --stated samples/bad/stated.json samples/bad/ftd.txt
python3 -B -m regsho_threshold_check --calendar samples/calendar.txt --shares samples/clean/shares.json --stated samples/clean/stated.json samples/clean/ftd.txt
bash check
```

Output of `python3 -B -m regsho_threshold_check --calendar samples/calendar.txt --shares samples/bad/shares.json --stated samples/bad/stated.json samples/bad/ftd.txt` (exit code 1):

```text
000000AA1 20261105 stated-compare error: listed-too-early: stated entry 20261105 is before computed entry 20261106
000000AA1 20261106 entry-exit info: entered: fifth consecutive qualifying settlement day
000000AA1 20261112 entry-exit info: aggregate-fail-days: count=5 listed settlement days in a row with aggregate fails above zero, ending on this date (aggregate days; Rule 203(b)(3)'s 13 days apply to each clearing participant, which this file cannot show)
000000AA1 20261113 entry-exit info: exited: fifth consecutive settlement day that counts toward exit; reading used: strict-below
000000AA1 20261113 stated-compare error: delisted-too-late: stated exit 20261116 is after computed exit 20261113
000000CC3 20261103 ftd-parse error: duplicate-record: second record for this CUSIP and settlement date
000000CC3 20261103 entry-exit info: not-evaluated: entry and exit not computed because of errors for this CUSIP
000000DD4 20261106 entry-exit info: entered: fifth consecutive qualifying settlement day
000000DD4 20261106 stated-compare error: listed-never: computed entry 20261106 has no stated listing period
000000DD4 20261109 entry-exit warn: boundary-ambiguous: fails 10000 equal the level for 1000000 shares outstanding; qualifying under strict-below, toward exit under not-exceed; reading used: strict-below
000000DD4 20261110 entry-exit warn: boundary-ambiguous: fails 10000 equal the level for 1000000 shares outstanding; qualifying under strict-below, toward exit under not-exceed; reading used: strict-below
000000DD4 20261116 entry-exit info: aggregate-fail-days: count=7 listed settlement days in a row with aggregate fails above zero, ending on this date (aggregate days; Rule 203(b)(3)'s 13 days apply to each clearing participant, which this file cannot show)
000000DD4 20261117 entry-exit info: exited: fifth consecutive settlement day that counts toward exit; reading used: strict-below
000000EE5 20261121 ftd-parse error: date-not-in-calendar: settlement date is not in the calendar
000000EE5 20261121 entry-exit info: not-evaluated: entry and exit not computed because of errors for this CUSIP
000000FF6 20261110 stated-compare error: listed-unsupported: stated listing period from 20261110 has no computed listing period
000000GG7 20261102 qualify-day error: missing-shares: no shares-outstanding entry on or before this date
000000GG7 20261102 entry-exit info: not-evaluated: entry and exit not computed because of errors for this CUSIP
```

This offline Python 3.9+ tool recomputes threshold-security entry and exit from a settlement calendar and synthetic fails-to-deliver records using integer arithmetic. It can compare the result with stated listing periods. Only made-up data is included. This is engineering software, not trading or investment advice.

Run from this directory:

```sh
python3 -B -m regsho_threshold_check --calendar samples/calendar.txt --shares samples/clean/shares.json --stated samples/clean/stated.json samples/clean/ftd.txt
bash check
```

Exit 0 means no errors, 1 means a reported evaluation error, and 2 means invalid input, a file error, or a command usage error. Warnings do not change the exit code.

All inputs must be ASCII. The calendar has one ascending `YYYYMMDD` settlement date per line. FTD records have six pipe-separated fields: settlement date, nine-character CUSIP, symbol, integer quantity, description, and price. A header is optional on the first line. These header, ASCII, and absence-of-trailer assumptions are based on reading the SEC page's layout table, not a real file. Remove any non-record line, such as a trailer, before use. Dates before 2008-09-16 are refused because older data omits smaller balances.

Shares are a JSON object mapping CUSIPs to nonempty objects of `YYYY-MM-DD` effective dates and positive integer strings. The latest effective value applies. Shares are needed only on days with at least 10,000 fails; only the first missing date is reported. Stated listings are a JSON object mapping CUSIPs to a period or nonempty array of periods, each with `on_list_from` and `off_list_from` calendar dates in `YYYYMMDD` form; the latter may be null. Daily-list form is not supported; convert it to periods. Stated and computed periods are paired by index, so a missing period can produce several comparison lines.

The security is assumed not listed before the first calendar date. Five consecutive qualifying settlement days produce entry. The entry day does not count toward exit, and the exit day does not count toward re-entry. The default exit reading, `strict-below`, counts days that do not qualify. `--exit-reading not-exceed` also counts days exactly at either threshold toward exit. Every listed day exactly at the level after entry, including the exit day, gets a warning.

The list that counts is the one published by a self-regulatory organization. This tool compares an input with a recomputation and is not a ruling on any list. Aggregate days cannot show Rule 203(b)(3)'s 13 days for each clearing participant. The SEC says fails are not necessarily the result of short selling and it cannot guarantee the data's accuracy.

Sources:

- https://www.ecfr.gov/current/title-17/section-242.203
- https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data

## Contributing

Bug reports and rule corrections are welcome. Open an issue at https://github.com/bde-labs/regsho-threshold-check/issues, or start a
thread at https://github.com/bde-labs/regsho-threshold-check/discussions. Run `bash check` before you send a change; it must exit 0.
