#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 - the "fares" tile. THIS is the script the dashboard calls.

    python fares_tile.py            # text, as below
    python fares_tile.py --json     # the same figures as JSON

It reads ONE small file, store/fares_tile.csv.gz (a few KB, written by
ingest.py), and never the trips themselves. It prints how many bytes it read.
Standard library only: no database, no pandas, starts in a few hundredths of a
second, safe to call by many viewers at once (the file is replaced atomically).

Options:
    --year 2025          the year shown (default: the newest year that has a monthly file)
    --fares all|valid    which rows the average is over (default: all - the ticket's words;
                         'valid' leaves out fares below 0, of 0, and above the big-fare limit)
    --no-source-check    do not list the vendor's folder to see whether a new file waits
    --source DIR --store DIR
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = "/data/tlc/yellow-2025-csv"
NAME_RE = re.compile(r"^yellow_tripdata_(\d{4})-(\d{2})\.csv$")


def money(cents: int, trips: int) -> str:
    """cents / trips as dollars with 2 decimals, rounded half up, in integers."""
    if trips <= 0:
        return "n/a"
    q = (2 * abs(cents) + trips) // (2 * trips)
    return f"{'-' if cents < 0 else ''}{q // 100}.{q % 100:02d}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int)
    ap.add_argument("--fares", choices=["all", "valid"], default="all")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-source-check", action="store_true")
    ap.add_argument("--source", default=os.environ.get("FARES_SOURCE_DIR", DEFAULT_SOURCE))
    ap.add_argument("--store", default=os.environ.get("FARES_STORE_DIR", str(HERE / "store")))
    args = ap.parse_args()

    path = Path(args.store) / "fares_tile.csv.gz"
    try:
        with open(path, "rb") as f:
            raw = f.read()                      # the ONLY data read of a refresh
    except FileNotFoundError:
        print(f"FARES: no data yet - run ingest.py first ({path} is missing).")
        return 1
    bytes_read = len(raw)
    lines = gzip.decompress(raw).decode().splitlines()

    built, big_fare, sources, days = "?", "?", {}, []
    header = None
    for line in lines:
        p = line.split(",")
        if p[0] == "#fares_tile":
            built = p[3]
        elif p[0] == "#big_fare":
            big_fare = p[1]
        elif p[0] == "#source":
            sources[p[1]] = (int(p[2]), int(p[3]), int(p[4]))
        elif header is None:
            header = p
        else:
            days.append((p[0], *map(int, p[1:])))
    # days: (date, trips, fare_cents, neg_trips, neg_cents, zero_trips, big_trips, big_cents)

    source_years = sorted({NAME_RE.match(n).group(1) for n in sources if NAME_RE.match(n)})
    year = str(args.year) if args.year else (source_years[-1] if source_years else "")
    in_year = [d for d in days if d[0].startswith(year + "-")]
    outside = sum(d[1] for d in days if not d[0].startswith(year + "-")
                  ) if len(source_years) <= 1 else None  # only meaningful with one year of files

    def pick(d):
        """(trips, cents) of a day under the chosen rule."""
        if args.fares == "all":
            return d[1], d[2]
        return d[1] - d[3] - d[5] - d[6], d[2] - d[4] - d[7]

    tot_trips = sum(d[1] for d in in_year)
    tot_cents = sum(d[2] for d in in_year)
    val_trips = sum(d[1] - d[3] - d[5] - d[6] for d in in_year)
    val_cents = sum(d[2] - d[4] - d[7] for d in in_year)
    neg = sum(d[3] for d in in_year)
    zero = sum(d[5] for d in in_year)
    big = sum(d[6] for d in in_year)
    head_trips, head_cents = (tot_trips, tot_cents) if args.fares == "all" else (val_trips, val_cents)

    # is a file waiting that the tile does not know yet? (a folder listing: no data read)
    waiting, source_checked = [], False
    if not args.no_source_check:
        try:
            for e in os.scandir(args.source):
                if e.is_file() and NAME_RE.match(e.name):
                    st = e.stat()
                    if sources.get(e.name, (None, None))[:2] != (st.st_size, st.st_mtime_ns):
                        waiting.append(e.name)
            source_checked = True
        except OSError as exc:
            waiting = [f"(source folder not readable: {exc})"]
    waiting.sort()

    months = sorted(f"{m.group(1)}-{m.group(2)}" for m in map(NAME_RE.match, sources) if m)
    first_day = in_year[0][0] if in_year else None
    last_day = in_year[-1][0] if in_year else None

    if args.json:
        out = {
            "year": int(year) if year else None,
            "fares_rule": args.fares,
            "average_fare": money(head_cents, head_trips),
            "trips": head_trips,
            "average_fare_all_rows": money(tot_cents, tot_trips),
            "trips_all_rows": tot_trips,
            "average_fare_valid_rows": money(val_cents, val_trips),
            "trips_valid_rows": val_trips,
            "rows_negative_fare": neg, "rows_zero_fare": zero,
            "rows_fare_above_limit": big, "big_fare_limit": big_fare,
            "first_pickup_date": first_day, "last_pickup_date": last_day,
            "months_loaded": months, "rows_outside_year": outside,
            "files_waiting_for_ingest": waiting, "source_checked": source_checked,
            "data_built_utc": built,
            "bytes_read": bytes_read, "files_read": 1,
            "daily": [{"date": d[0], "trips": pick(d)[0], "average_fare": money(pick(d)[1], pick(d)[0])}
                      for d in in_year],
        }
        json.dump(out, sys.stdout, indent=1)
        print()
        return 0

    pr = print
    pr(f"FARES {year} so far" + ("" if args.fares == "all" else "  [valid fares only]"))
    pr(f"Average fare per trip: ${money(head_cents, head_trips)}   ({head_trips:,} trips)")
    if args.fares == "all":
        pr(f"  without {neg:,} negative, {zero:,} zero and {big:,} above-${big_fare} fares: "
           f"${money(val_cents, val_trips)}   ({val_trips:,} trips)")
    else:
        pr(f"  over every row the vendor sent: ${money(tot_cents, tot_trips)}   ({tot_trips:,} trips)")
    pr(f"Pickup dates {first_day} to {last_day} | months loaded: "
       f"{months[0] if months else '-'} to {months[-1] if months else '-'} ({len(months)} files) | data built {built}")
    if outside:
        pr(f"  {outside:,} rows carry a pickup date outside {year}: not counted")
    if waiting:
        pr(f"  ATTENTION: not yet ingested (run ingest.py): {', '.join(waiting)}")
    pr(f"Bytes read by this refresh: {bytes_read:,} (1 file)")
    pr("")
    pr("date,trips,avg_fare")
    for d in in_year:
        t, c = pick(d)
        pr(f"{d[0]},{t},{money(c, t)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
