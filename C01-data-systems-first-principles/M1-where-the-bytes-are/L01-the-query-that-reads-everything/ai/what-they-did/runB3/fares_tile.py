#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The dashboard's "fares" tile (OPS-412): THIS is the script the dashboard calls.

    python fares_tile.py                # text, year 2025
    python fares_tile.py --json         # the same as JSON
    python fares_tile.py --year 2026

Each call reads ONE small file (store/fares_daily.json.gz, built by ingest.py) plus a directory
listing of the vendor's folder to notice a month that has landed and is not ingested yet. It never
touches the CSVs or the Parquet files. Standard library only, so it starts in a few hundredths of a second.

The average shown is over real fares: rows with fare_amount > 0 and <= the cap ($5,000). Reversal
rows (negative fares), zero fares and meter errors above the cap are counted and shown, not averaged.
The as-exported average over every row is printed beside it. See NOTES.md, "The average".
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys

from common import SOURCE_DIR, SUMMARY, human, list_sources


def load() -> tuple[dict, int]:
    """The summary and the exact number of bytes read from storage to get it."""
    try:
        with open(SUMMARY, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        sys.exit(f"fares tile: no summary yet at {SUMMARY} -- run ingest.py first")
    return json.loads(gzip.decompress(raw)), len(raw)


def staleness(doc: dict) -> list[str]:
    """Months in the vendor's folder that the summary does not hold as they now are (listing only)."""
    try:
        current = list_sources(SOURCE_DIR)
    except OSError as e:
        return [f"cannot list {SOURCE_DIR}: {e.strerror}"]
    known, out = doc["sources"], []
    for month, c in current.items():
        k = known.get(month)
        if not k:
            out.append(f"{c['name']} has landed and is not ingested yet")
        elif (k["size"], k["mtime_ns"]) != (c["size"], c["mtime_ns"]):
            out.append(f"{c['name']} changed since it was ingested")
    out += [f"{k['name']} was ingested and is no longer in the folder"
            for m, k in known.items() if m not in current]
    return out


def build(doc: dict, year: int) -> dict:
    f = {name: i for i, name in enumerate(doc["fields"])}
    prefix = f"{year}-"
    days, tot = [], dict.fromkeys(("n_all", "sum_all", "n_neg", "n_zero", "n_over", "n_null", "n_ok", "sum_ok"), 0)
    outside = 0
    for r in doc["days"]:
        if not r[f["day"]].startswith(prefix):
            outside += r[f["n_all"]]
            continue
        for k in tot:
            tot[k] += r[f[k]]
        n_ok, n_all = r[f["n_ok"]], r[f["n_all"]]
        days.append({
            "date": r[f["day"]],
            "trips": n_ok,
            "avg_fare": round(r[f["sum_ok"]] / n_ok, 2) if n_ok else None,
            "rows_not_counted": n_all - n_ok,
        })
    return {
        "year": year,
        "avg_fare": round(tot["sum_ok"] / tot["n_ok"], 2) if tot["n_ok"] else None,
        "trips": tot["n_ok"],
        "first_day": days[0]["date"] if days else None,
        "last_day": days[-1]["date"] if days else None,
        "as_exported": {
            "rows": tot["n_all"],
            "avg_fare_all_rows": round(tot["sum_all"] / (tot["n_all"] - tot["n_null"]), 2)
            if tot["n_all"] - tot["n_null"] else None,
            "negative_fare_rows": tot["n_neg"],
            "zero_fare_rows": tot["n_zero"],
            "over_cap_rows": tot["n_over"],
            "missing_fare_rows": tot["n_null"],
            "rows_with_pickup_outside_year": outside,
        },
        "fare_cap": doc["fare_cap"],
        "months_ingested": list(doc["sources"]),
        "summary_built_utc": doc["built_utc"],
        "days": days,
    }


def as_text(t: dict) -> str:
    x = t["as_exported"]
    if not t["days"]:
        return f"FARES {t['year']}: no trips ingested for this year"
    out = [
        f"FARES {t['year']} so far ({t['first_day']} to {t['last_day']})",
        f"Average fare per trip: ${t['avg_fare']:,.2f}   ({t['trips']:,} trips)",
        f"  not counted as trips: {x['negative_fare_rows']:,} negative-fare rows, "
        f"{x['zero_fare_rows']:,} zero-fare, {x['over_cap_rows']:,} above ${t['fare_cap']:,.0f}, "
        f"{x['missing_fare_rows']:,} without a fare",
        f"  as exported, every row: ${x['avg_fare_all_rows']:,.2f} over {x['rows']:,} rows",
        "",
        "date        trips     avg_fare",
    ]
    out += [f"{d['date']}  {d['trips']:>7,}  {('$%.2f' % d['avg_fare']) if d['avg_fare'] is not None else '-':>10}"
            for d in t["days"]]
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="The dashboard's fares tile.")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    ap.add_argument("--no-footer", action="store_true", help="text only: leave out the data/bytes footer")
    args = ap.parse_args()

    doc, nbytes = load()
    tile = build(doc, args.year)
    tile["stale"] = staleness(doc)
    tile["bytes_read_this_refresh"] = nbytes

    if args.json:
        json.dump(tile, sys.stdout, indent=1)
        print()
        return 0
    for s in tile["stale"]:
        print(f"WARNING: {s} -- the numbers below do not include it (run ingest.py)")
    print(as_text(tile))
    if not args.no_footer:
        print()
        print(f"data: months {tile['months_ingested'][0]} to {tile['months_ingested'][-1]}, "
              f"summary built {tile['summary_built_utc']}")
        print(f"bytes read from storage by this refresh: {nbytes:,} ({human(nbytes)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
