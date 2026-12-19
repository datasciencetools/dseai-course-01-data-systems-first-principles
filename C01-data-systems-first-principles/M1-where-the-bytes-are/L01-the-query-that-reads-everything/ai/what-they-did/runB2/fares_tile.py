#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The "fares" tile of the operations dashboard (OPS-412).

THE DASHBOARD CALLS THIS. It prints the average fare per trip for the year so
far and, per pickup date, the trips and the average fare.

It reads ONE small file (store/daily_fares.parquet: one row a day, kept up to
date by ingest.py) and lists the CSV folder to see whether a new export waits.
It never opens a CSV or the trips themselves; its last line says how many
bytes it read.

    python fares_tile.py                  # text
    python fares_tile.py --format json    # the same, for a chart component
    python fares_tile.py --fares positive # another fare rule (see --help)
"""
from __future__ import annotations

import argparse
import json
import sys
from decimal import ROUND_HALF_UP, Decimal

import pyarrow as pa
import pyarrow.parquet as pq

import tripstore as ts

YEAR = 2025
# Which rows count as a trip with a fare. "all" is the ticket's literal wording;
# the other two are printed beside it until operations decides (NOTES.md).
DEFAULT_RULE = "all"
RULES = {
    "all": "every row",
    "positive": "rows with a fare above 0",
    "plausible": f"rows with a fare above 0 and up to {ts.BIG_FARE}",
}


def pick(row: dict, rule: str) -> tuple[int, Decimal]:
    """(trips, fare total) of one day under a rule."""
    if rule == "all":
        return row["fare_trips"], row["fare_sum"]
    n = row["fare_trips"] - row["neg_trips"] - row["zero_trips"]
    s = row["fare_sum"] - row["neg_fare_sum"]
    if rule == "plausible":
        n, s = n - row["big_trips"], s - row["big_fare_sum"]
    return n, s


def avg(total: Decimal, n: int) -> Decimal | None:
    if not n:
        return None
    return (Decimal(total) / n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--format", choices=("text", "json"), default="text")
    ap.add_argument("--year", type=int, default=YEAR)
    ap.add_argument("--fares", choices=tuple(RULES), default=DEFAULT_RULE,
                    help="which rows count: " + "; ".join(f"{k} = {v}" for k, v in RULES.items()))
    args = ap.parse_args()

    try:
        with open(ts.DAILY_FARES, "rb") as f:
            blob = f.read()            # the one and only data read of a refresh
    except FileNotFoundError:
        print(f"no data yet: {ts.DAILY_FARES} is missing — run ingest.py", file=sys.stderr)
        return 2
    table = pq.read_table(pa.BufferReader(blob))
    meta = json.loads(table.schema.metadata[b"tripstore"])
    days = [r for r in table.to_pylist() if r["pickup_date"].year == args.year]
    other_years = table.num_rows - len(days)

    # Is the store behind the CSV folder? A listing: no file content is read.
    warnings = []
    try:
        listed = ts.list_sources()
        have = meta["sources"]
        new = [n for n in listed if n not in have]
        changed = [n for n, s in listed.items() if n in have and [s["size"], s["mtime_ns"]] != have[n][:2]]
        if new:
            warnings.append(f"not yet included (run ingest.py): {', '.join(new)}")
        if changed:
            warnings.append(f"changed since it was included (run ingest.py): {', '.join(changed)}")
    except OSError as e:
        warnings.append(f"could not list the CSV folder ({e.strerror}); showing what the store has")

    totals = {}
    for rule in RULES:
        n = sum(pick(r, rule)[0] for r in days)
        s = sum((pick(r, rule)[1] for r in days), Decimal(0))
        totals[rule] = (n, avg(s, n))
    rows = sum(r["trips"] for r in days)
    series = []
    for r in days:
        n, s = pick(r, args.fares)
        series.append((r["pickup_date"].isoformat(), n, avg(s, n)))
    first, last = (series[0][0], series[-1][0]) if series else (None, None)
    n_head, a_head = totals[args.fares]

    if args.format == "json":
        json.dump({
            "year": args.year, "first_day": first, "last_day": last,
            "fare_rule": args.fares, "fare_rule_means": RULES[args.fares],
            "avg_fare": None if a_head is None else float(a_head), "trips": n_head,
            "rows_in_year": rows,
            "by_rule": {k: {"trips": n, "avg_fare": None if a is None else float(a)} for k, (n, a) in totals.items()},
            "daily": [{"date": d, "trips": n, "avg_fare": None if a is None else float(a)} for d, n, a in series],
            "warnings": warnings, "data_built_at": meta["built_at"],
            "source_files": len(meta["sources"]), "bytes_read": len(blob),
        }, sys.stdout, separators=(",", ":"))
        print()
        return 0

    money = lambda a: "n/a" if a is None else f"${a:,.2f}"
    print(f"FARES {args.year} so far  ({first} to {last}, by pickup date)")
    print(f"average fare per trip : {money(a_head)}   ({n_head:,} trips; {RULES[args.fares]})")
    for rule, (n, a) in totals.items():
        if rule != args.fares:
            print(f"  for comparison      : {money(a)}   ({n:,} trips; {RULES[rule]})")
    for w in warnings:
        print(f"WARNING: {w}")
    print()
    print("date,trips,avg_fare")
    for d, n, a in series:
        print(f"{d},{n},{'' if a is None else a}")
    print()
    print(f"data: {len(meta['sources'])} monthly files, built {meta['built_at']}"
          + (f"; {other_years} pickup dates outside {args.year} left out" if other_years else ""))
    print(f"bytes read by this refresh: {len(blob):,} (one file; no CSV opened)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
