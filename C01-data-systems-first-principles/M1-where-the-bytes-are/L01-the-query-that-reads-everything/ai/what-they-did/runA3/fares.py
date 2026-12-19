#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 — the "fares" tile: average fare per trip, and trips / average fare per day.

The dashboard calls this script and shows what it prints.

How it stays cheap: the monthly CSV exports are large (about 400 MB each) and never
change once delivered, so each file is read ONCE and boiled down to a small summary
(cache/<file>.json: trips and fare totals per pickup day, vendor, payment type and
fare class). Every later call only lists the data folder, sees that nothing changed,
adds the summaries up and prints — a few hundredths of a second, no CSV opened.
A new or replaced file is noticed by its size and modification time and summarised
on the next call (one process does it, the others wait for it and reuse its work).

Usage:
    python fares.py                 # the tile: text, the default rule
    python fares.py --format json   # the same numbers as JSON (or: csv)
    python fares.py --rule raw      # every row, exactly as the vendor sent it
    python fares.py --rule paid     # card and cash trips only
    python fares.py --no-refresh    # never read a CSV: print from the summaries as they are
    python fares.py --refresh-only  # only bring the summaries up to date (for cron)
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = "/data/tlc/yellow-2025-csv"
DEFAULT_CACHE = HERE / "cache"

SUMMARY_VERSION = 1          # raise it when the summary's shape or FARE_CAP changes
FARE_CAP = 1000              # dollars; a fare above it is counted as "over", not as a fare
SETTLE_SECONDS = 120         # a file modified this recently may still be arriving
BUILD_THREADS = 4            # the summarising pass must not take the whole machine
PICKUP, FARE = "tpep_pickup_datetime", "fare_amount"

# Which fare classes (and payment types) a rule counts as trips with a fare.
#   neg  fare < 0            zero  fare = 0          pos  0 < fare <= FARE_CAP
#   over fare > FARE_CAP     bad   no fare, or one that is not a number
RULES = {
    "valid": {"classes": {"zero", "pos"}, "payment": None,
              "says": f"fare from $0 to ${FARE_CAP:,}"},
    "raw": {"classes": {"neg", "zero", "pos", "over"}, "payment": None,
            "says": "every row as sent, negative and oversized fares included"},
    "paid": {"classes": {"zero", "pos"}, "payment": {"1", "2"},
             "says": f"card and cash trips only (payment_type 1, 2), fare from $0 to ${FARE_CAP:,}"},
}


def warn(msg: str) -> None:
    print(f"fares: {msg}", file=sys.stderr)


# ----------------------------------------------------------------- the summaries

def fingerprint(path: Path) -> dict:
    st = path.stat()
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "version": SUMMARY_VERSION}


def summary_path(cache: Path, csv: Path) -> Path:
    return cache / (csv.name + ".json")


def load_summary(cache: Path, csv: Path) -> dict | None:
    try:
        return json.loads(summary_path(cache, csv).read_text())
    except (OSError, ValueError):
        return None


def is_current(summary: dict | None, csv: Path) -> bool:
    return bool(summary) and summary.get("fingerprint") == fingerprint(csv)


def summarise(csv: Path) -> dict:
    """Read one export, once: rows and fare cents per day, vendor, payment type, fare class."""
    import duckdb  # only needed here; the everyday path is standard library only

    before = fingerprint(csv)
    con = duckdb.connect()
    con.execute(f"SET threads = {BUILD_THREADS}")
    # Everything is read as text and converted with TRY_CAST, so one odd value in a
    # 4-million-row file is counted as "bad" instead of failing the whole month.
    rows = con.execute(
        f"""
        WITH src AS (
            SELECT TRY_CAST("{PICKUP}" AS TIMESTAMP) AS ts,
                   TRY_CAST("{FARE}" AS DECIMAL(18, 2)) AS fare,
                   COALESCE("VendorID", '') AS vendor,
                   COALESCE("payment_type", '') AS payment
            FROM read_csv(?, header = true, all_varchar = true)
        )
        SELECT COALESCE(strftime(ts, '%Y-%m-%d'), 'bad') AS day,
               vendor, payment,
               CASE WHEN fare IS NULL THEN 'bad'
                    WHEN fare < 0 THEN 'neg'
                    WHEN fare = 0 THEN 'zero'
                    WHEN fare <= {FARE_CAP} THEN 'pos'
                    ELSE 'over' END AS cls,
               COUNT(*) AS trips,
               CAST(COALESCE(SUM(fare), 0) * 100 AS HUGEINT) AS cents
        FROM src GROUP BY ALL ORDER BY ALL
        """,
        [str(csv)],
    ).fetchall()
    if fingerprint(csv) != before:
        raise RuntimeError("the file changed while it was being read")
    return {
        "file": csv.name,
        "fingerprint": before,
        "fare_cap": FARE_CAP,
        "rows": sum(r[4] for r in rows),
        "cells": [[r[0], r[1], r[2], r[3], int(r[4]), int(r[5])] for r in rows],
    }


def write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)    # the dashboard may run as another user than the builder
        os.replace(tmp, path)   # a reader sees the old summary or the new one, never half
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def refresh(data: Path, cache: Path) -> list[str]:
    """Summarise every export that is new or changed. Returns what could not be done."""
    csvs = sorted(data.glob("*.csv"))
    if all(is_current(load_summary(cache, c), c) for c in csvs):
        return []
    problems = []
    cache.mkdir(parents=True, exist_ok=True)
    with open(cache / ".lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # one builder; the others wait, then find it done
        for csv in csvs:
            if is_current(load_summary(cache, csv), csv):
                continue
            age = time.time() - csv.stat().st_mtime
            if age < SETTLE_SECONDS:
                problems.append(f"{csv.name} arrived {int(age)} s ago and may still be "
                                f"copying; it is read once it has rested {SETTLE_SECONDS} s")
                continue
            started = time.time()
            try:
                summary = summarise(csv)
            except Exception as exc:  # one bad file never takes the tile down
                problems.append(f"{csv.name} could not be read ({str(exc).splitlines()[0]})")
                continue
            write_atomic(summary_path(cache, csv), json.dumps(summary))
            warn(f"summarised {csv.name}: {summary['rows']:,} rows in "
                 f"{time.time() - started:.1f} s")
    return problems


# ----------------------------------------------------------------- the numbers

def collect(data: Path, cache: Path, year: int, rule_name: str) -> dict:
    rule = RULES[rule_name]
    csvs = sorted(data.glob("*.csv"))
    days: dict[str, list[int]] = {}       # day -> [trips, cents] under the rule
    left_out = {"neg": 0, "over": 0, "bad": 0, "other_year": 0, "other_payment": 0}
    every = [0, 0]                         # every row of the year with a fare: trips, cents
    files, notes, per_file_days = [], [], {}
    for csv in csvs:
        summary = load_summary(cache, csv)
        if summary is None:
            notes.append(f"{csv.name} is NOT in these numbers (no summary yet)")
            continue
        if not is_current(summary, csv):
            notes.append(f"{csv.name} changed since it was summarised; the numbers "
                         f"hold its earlier content")
        files.append(csv.name)
        mine: dict[str, int] = {}
        for day, _vendor, payment, cls, trips, cents in summary["cells"]:
            if day == "bad" or not day.startswith(f"{year:04d}-"):
                left_out["bad" if day == "bad" else "other_year"] += trips
                continue
            mine[day] = mine.get(day, 0) + trips
            if cls != "bad":
                every[0] += trips
                every[1] += cents
            if cls not in rule["classes"]:
                left_out[cls] += trips
            elif rule["payment"] is not None and payment not in rule["payment"]:
                left_out["other_payment"] += trips
            else:
                slot = days.setdefault(day, [0, 0])
                slot[0] += trips
                slot[1] += cents
        per_file_days[csv.name] = mine

    # The same month delivered twice under two names would count every trip twice.
    names = sorted(per_file_days)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            shared = [d for d, n in per_file_days[a].items()
                      if n >= 1000 and per_file_days[b].get(d, 0) >= 1000]
            if shared:
                notes.append(f"{a} and {b} both hold {len(shared)} of the same days "
                             f"(from {min(shared)}): is one month there twice?")

    trips = sum(v[0] for v in days.values())
    cents = sum(v[1] for v in days.values())
    return {
        "year": year,
        "rule": rule_name,
        "rule_says": rule["says"],
        "files": files,
        "data_through": max(days) if days else None,
        "trips": trips,
        "average_fare": round(cents / trips / 100, 2) if trips else None,
        "every_row": {"trips": every[0],
                      "average_fare": round(every[1] / every[0] / 100, 2) if every[0] else None},
        "left_out": left_out,
        "notes": notes,
        "daily": [{"date": d, "trips": t, "average_fare": round(c / t / 100, 2)}
                  for d, (t, c) in sorted(days.items())],
    }


def as_text(r: dict) -> str:
    if not r["trips"]:
        lines = [f"Fares {r['year']}: no trips to show."]
        return "\n".join(lines + [f"WARNING: {n}" for n in r["notes"]])
    lo = r["left_out"]
    out = [
        f"Fares {r['year']} so far - data through {r['data_through']} ({len(r['files'])} monthly files)",
        f"Average fare per trip: ${r['average_fare']:,.2f}  ({r['trips']:,} trips)",
        f"Counted: pickups in {r['year']}, {r['rule_says']}.",
    ]
    parts = [(lo["neg"], "with a negative fare"), (lo["over"], f"above ${FARE_CAP:,}"),
             (lo["other_payment"], "of another payment type"),
             (lo["bad"], "unreadable"), (lo["other_year"], f"picked up outside {r['year']}")]
    parts = [f"{n:,} {what}" for n, what in parts if n]
    if parts:
        out.append("Left out: rows " + "; ".join(parts) + ".")
    if r["rule"] != "raw":
        e = r["every_row"]
        out.append(f"Every row as sent: ${e['average_fare']:,.2f} over {e['trips']:,} rows.")
    out += [f"WARNING: {n}" for n in r["notes"]]
    out += ["", "date,trips,average_fare"]
    out += [f"{d['date']},{d['trips']},{d['average_fare']:.2f}" for d in r["daily"]]
    return "\n".join(out)


def as_csv(r: dict) -> str:
    return "\n".join(["date,trips,average_fare"] +
                     [f"{d['date']},{d['trips']},{d['average_fare']:.2f}" for d in r["daily"]])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The fares tile (OPS-412).")
    ap.add_argument("--data", default=os.environ.get("FARES_DATA", DEFAULT_DATA),
                    help="the folder of monthly CSV exports (read only)")
    ap.add_argument("--cache", default=os.environ.get("FARES_CACHE", str(DEFAULT_CACHE)),
                    help="where the per-file summaries are kept")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--rule", choices=sorted(RULES), default="valid")
    ap.add_argument("--format", choices=["text", "json", "csv"], default="text")
    ap.add_argument("--no-refresh", action="store_true")
    ap.add_argument("--refresh-only", action="store_true")
    args = ap.parse_args(argv)
    data, cache = Path(args.data), Path(args.cache)

    if not data.is_dir():
        print(f"WARNING: the data folder is not there: {data}")
        return 2
    problems = [] if args.no_refresh else refresh(data, cache)
    for p in problems:
        warn(p)
    if args.refresh_only:
        return 1 if problems else 0

    result = collect(data, cache, args.year, args.rule)
    result["notes"] = problems + [n for n in result["notes"]
                                  if not any(p.split()[0] == n.split()[0] for p in problems)]
    if args.format == "json":
        print(json.dumps(result, indent=1))
    elif args.format == "csv":
        print(as_csv(result))
    else:
        print(as_text(result))
    return 0 if result["trips"] else 1


if __name__ == "__main__":
    sys.exit(main())
