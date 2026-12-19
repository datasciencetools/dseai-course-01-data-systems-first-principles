#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 - the "fares" tile: average fare per trip, and trips / average fare per day.

The dashboard calls this script and shows what it prints:

    python fares_tile.py                # text: the headline, then one line a day
    python fares_tile.py --format json  # the same numbers for a chart library
    python fares_tile.py --format csv   # only the per-day table

How it stays cheap (forty viewers, a refresh every five minutes, 5 GB of CSV):

  * The monthly CSV files are read ONCE each. What is kept of a file is a small
    summary per pickup date (counts and sums in whole cents) in cache/daily.json.
  * A normal call only lists the data folder (name, size, modification time of
    each file), finds every file already summarised, and prints from the cache:
    no CSV is opened, DuckDB is not even imported. A few hundredths of a second.
  * A new or changed file is summarised by the first call that sees it, under a
    lock; calls arriving meanwhile print the previous numbers instead of all
    scanning the same file at once.

Which rows count is decided at PRINT time from the cache (see RULES below and
NOTES.md), so changing a rule needs no re-scan of the CSV files.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DATA = "/data/tlc/yellow-2025-csv"
DEFAULT_CACHE = HERE / "cache"
DEFAULT_YEAR = 2025

FILE_PATTERN = re.compile(r"^yellow_tripdata_(\d{4})-(\d{2})\.csv$")
CACHE_VERSION = 1

# RULES - what the headline calls "a trip with a fare" (Dana to confirm, NOTES.md):
#   a row whose pickup date is in the year asked for, with 0 < fare_amount <= MAX_FARE.
# Rows above KEEP_ROWS_ABOVE are kept one by one in the cache, so MAX_FARE can be
# moved (down to KEEP_ROWS_ABOVE) without reading the CSV files again.
MAX_FARE = 10_000.00
KEEP_ROWS_ABOVE = 1_000.00

# A file modified in the last SETTLE_SECONDS may still be being copied: it waits.
SETTLE_SECONDS = 60


# --------------------------------------------------------------------------- the folder

def list_sources(data_dir: Path, now: float):
    """-> (ready {name: {size, mtime_ns}}, settling [names], ignored [names])."""
    ready, settling, ignored = {}, [], []
    for entry in sorted(os.scandir(data_dir), key=lambda e: e.name):
        if not entry.is_file():
            continue
        if not FILE_PATTERN.match(entry.name):
            if entry.name.lower().endswith(".csv"):
                ignored.append(entry.name)
            continue
        st = entry.stat()
        if now - st.st_mtime < SETTLE_SECONDS:
            settling.append(entry.name)
            continue
        ready[entry.name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return ready, settling, ignored


# --------------------------------------------------------------------------- the cache

def load_cache(cache_file: Path) -> dict:
    try:
        cache = json.loads(cache_file.read_text())
        if cache.get("version") == CACHE_VERSION and cache.get("keep_rows_above") == KEEP_ROWS_ABOVE:
            return cache
    except (OSError, ValueError):
        pass
    return {"version": CACHE_VERSION, "keep_rows_above": KEEP_ROWS_ABOVE, "files": {}, "failed": {}}


def save_cache(cache_file: Path, cache: dict) -> None:
    """Whole file, written beside its place and renamed: a reader sees the old or the new."""
    fd, tmp = tempfile.mkstemp(dir=cache_file.parent, prefix=".daily-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as fh:
            json.dump(cache, fh, separators=(",", ":"))
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, cache_file)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def work_to_do(cache: dict, ready: dict):
    """-> (names to scan, names to forget)."""
    scan = []
    for name, stamp in ready.items():
        have = cache["files"].get(name)
        if have and have["stamp"] == stamp:
            continue
        bad = cache["failed"].get(name)
        if bad and bad["stamp"] == stamp:      # it failed as it is now: not tried again
            continue
        scan.append(name)
    forget = [n for n in list(cache["files"]) + list(cache["failed"]) if n not in ready]
    return scan, forget


# --------------------------------------------------------------------------- one file's scan

SCAN_SQL = """
WITH rows AS (
    -- The text of both columns is carried along with its conversion: asked for the
    -- conversion alone, DuckDB 2.0 converts inside the CSV reader, where one
    -- unreadable value fails the whole file instead of giving NULL.
    SELECT tpep_pickup_datetime AS pickup_text,
           fare_amount          AS fare_text,
           TRY_CAST(tpep_pickup_datetime AS TIMESTAMP) AS pickup,
           TRY_CAST(fare_amount AS DOUBLE)             AS fare
    FROM read_csv(?, header = true, all_varchar = true, strict_mode = true)
),
cents AS (
    SELECT CAST(pickup AS DATE) AS day,
           fare,
           TRY_CAST(ROUND(fare * 100) AS BIGINT) AS c,
           (pickup IS NULL OR fare IS NULL OR isnan(fare) OR isinf(fare)
            OR TRY_CAST(ROUND(fare * 100) AS BIGINT) IS NULL
            OR length(pickup_text) IS NULL OR length(fare_text) IS NULL) AS unreadable
    FROM rows
)
SELECT
    CASE WHEN unreadable THEN NULL ELSE strftime(day, '%Y-%m-%d') END AS day,
    COUNT(*)                                                    AS n_rows,
    COUNT(*) FILTER (WHERE NOT unreadable AND fare < 0)         AS n_neg,
    COALESCE(SUM(c) FILTER (WHERE NOT unreadable AND fare < 0), 0)  AS c_neg,
    COUNT(*) FILTER (WHERE NOT unreadable AND fare = 0)         AS n_zero,
    COUNT(*) FILTER (WHERE NOT unreadable AND fare > 0 AND fare <= $keep)  AS n_pos,
    COALESCE(SUM(c) FILTER (WHERE NOT unreadable AND fare > 0 AND fare <= $keep), 0) AS c_pos,
    COALESCE(LIST(c) FILTER (WHERE NOT unreadable AND fare > $keep), [])   AS large
FROM cents
GROUP BY 1
ORDER BY 1
"""


def scan_file(con, path: Path) -> dict:
    """One pass over one CSV -> its summary per pickup date. Reads two columns of it."""
    sql = SCAN_SQL.replace("$keep", repr(KEEP_ROWS_ABOVE))
    days, unreadable, total = {}, 0, 0
    for day, n_rows, n_neg, c_neg, n_zero, n_pos, c_pos, large in con.execute(sql, [str(path)]).fetchall():
        total += n_rows
        if day is None:
            unreadable += n_rows
            continue
        days[day] = [n_rows, n_neg, int(c_neg), n_zero, n_pos, int(c_pos), sorted(int(c) for c in large)]
    if total == 0:
        raise ValueError("the file holds no rows")
    return {"rows": total, "unreadable": unreadable, "days": days}


def refresh(cache: dict, data_dir: Path, cache_dir: Path, scan: list, forget: list) -> None:
    for name in forget:
        cache["files"].pop(name, None)
        cache["failed"].pop(name, None)
    if not scan:
        return
    import duckdb  # only here: a normal call never pays for it

    con = duckdb.connect(config={
        "memory_limit": "2GB",
        "threads": min(8, os.cpu_count() or 1),
        "temp_directory": str(cache_dir / "duckdb-tmp"),
    })
    try:
        for name in scan:
            path = data_dir / name
            st = path.stat()
            stamp = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
            try:
                summary = scan_file(con, path)
                after = path.stat()
                if (after.st_size, after.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                    continue                    # it changed under the scan: the next call takes it
            except Exception as exc:            # one bad file never takes the others' numbers down
                cache["files"].pop(name, None)
                cache["failed"][name] = {"stamp": stamp, "error": " ".join(str(exc).split())[:300]}
                continue
            summary["stamp"] = stamp
            summary["scanned_at"] = datetime.now().isoformat(timespec="seconds")
            cache["files"][name] = summary
            cache["failed"].pop(name, None)
    finally:
        con.close()


def current_cache(data_dir: Path, cache_dir: Path, wait: bool = True):
    """-> (cache, notes). Scans what is new or changed, once, whoever calls first."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / "daily.json"
    notes = []
    ready, settling, ignored = list_sources(data_dir, time.time())
    cache = load_cache(cache_file)
    scan, forget = work_to_do(cache, ready)
    if scan or forget:
        with open(cache_dir / "refresh.lock", "w") as lock:
            have_data = bool(cache["files"])
            try:
                fcntl.flock(lock, fcntl.LOCK_EX if (wait and not have_data) else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                notes.append("a refresh is running in another call: these are the numbers before it ("
                             + ", ".join(scan + forget) + " not yet counted)")
            else:
                cache = load_cache(cache_file)          # another call may have done it meanwhile
                scan, forget = work_to_do(cache, ready)
                if scan or forget:
                    refresh(cache, data_dir, cache_dir, scan, forget)
                    save_cache(cache_file, cache)
    for name in settling:
        notes.append(f"{name} was modified under {SETTLE_SECONDS} s ago (still arriving?): not counted yet")
    for name in ignored:
        notes.append(f"{name} is not named yellow_tripdata_YYYY-MM.csv: ignored")
    for name, bad in sorted(cache["failed"].items()):
        notes.append(f"{name} could NOT be read and is not counted: {bad['error']}")
    return cache, notes


# --------------------------------------------------------------------------- the numbers

def build_report(cache: dict, year: int, max_fare: float = MAX_FARE) -> dict:
    if max_fare < KEEP_ROWS_ABOVE:
        raise ValueError(f"the largest fare counted cannot be under {KEEP_ROWS_ABOVE:.0f} without a re-scan")
    max_cents = round(max_fare * 100)
    per_day = {}        # day -> [trips, cents]
    out = {"rows": 0, "unreadable": 0, "other_year": 0, "negative": 0, "zero": 0, "too_large": 0}
    raw_n = raw_c = 0   # every readable row of the year, as the vendor sent it
    months = set()
    for name, summary in cache["files"].items():
        m = FILE_PATTERN.match(name)
        if int(m.group(1)) == year:
            months.add(int(m.group(2)))
        out["rows"] += summary["rows"]
        out["unreadable"] += summary["unreadable"]
        for day, (n_rows, n_neg, c_neg, n_zero, n_pos, c_pos, large) in summary["days"].items():
            if int(day[:4]) != year:
                out["other_year"] += n_rows
                continue
            kept = [c for c in large if c <= max_cents]
            out["negative"] += n_neg
            out["zero"] += n_zero
            out["too_large"] += len(large) - len(kept)
            raw_n += n_rows
            raw_c += c_neg + c_pos + sum(large)
            acc = per_day.setdefault(day, [0, 0])
            acc[0] += n_pos + len(kept)
            acc[1] += c_pos + sum(kept)
    days = [{"date": d, "trips": n, "avg_fare": round(c / 100 / n, 2) if n else None}
            for d, (n, c) in sorted(per_day.items())]
    trips = sum(n for n, _ in per_day.values())
    cents = sum(c for _, c in per_day.values())
    warnings = []
    if months:
        missing = [f"{year}-{m:02d}" for m in range(1, max(months) + 1) if m not in months]
        if missing:
            warnings.append("no file for " + ", ".join(missing) + ": those months are missing from every number")
    else:
        warnings.append(f"no file of {year} has been read")
    return {
        "year": year,
        "avg_fare": round(cents / 100 / trips, 2) if trips else None,
        "trips": trips,
        "first_day": days[0]["date"] if days else None,
        "last_day": days[-1]["date"] if days else None,
        "files": len(cache["files"]),
        "months_of_year": sorted(months),
        "rule": f"pickup date in {year}, 0 < fare_amount <= {max_fare:,.0f}",
        "rows_read": out["rows"],
        "not_counted": {
            "negative_fare": out["negative"],
            "zero_fare": out["zero"],
            f"fare_over_{max_fare:.0f}": out["too_large"],
            "pickup_in_another_year": out["other_year"],
            "unreadable_date_or_fare": out["unreadable"],
        },
        "avg_fare_all_rows": round(raw_c / 100 / raw_n, 2) if raw_n else None,
        "all_rows": raw_n,
        "warnings": warnings,
        "days": days,
    }


def money(x) -> str:
    return "n/a" if x is None else f"${x:,.2f}"


def as_text(r: dict) -> str:
    lines = [
        f"FARES {r['year']} so far ({r['first_day']} to {r['last_day']}, {r['files']} monthly files)",
        f"Average fare per trip: {money(r['avg_fare'])}",
        f"Trips: {r['trips']:,}",
        f"Counted: {r['rule']}",
    ]
    nc = r["not_counted"]
    lines.append("Not counted: " + "; ".join(f"{v:,} {k.replace('_', ' ')}" for k, v in nc.items()))
    lines.append(f"(Every row of the year as sent, refunds and errors included: {money(r['avg_fare_all_rows'])} "
                 f"over {r['all_rows']:,} rows)")
    for w in r["warnings"]:
        lines.append("WARNING: " + w)
    lines.append("")
    lines.append("date,trips,avg_fare")
    lines += [f"{d['date']},{d['trips']},{'' if d['avg_fare'] is None else format(d['avg_fare'], '.2f')}"
              for d in r["days"]]
    return "\n".join(lines)


def as_csv(r: dict) -> str:
    return "\n".join(["date,trips,avg_fare"] + [
        f"{d['date']},{d['trips']},{'' if d['avg_fare'] is None else format(d['avg_fare'], '.2f')}"
        for d in r["days"]])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The fares tile (OPS-412).")
    ap.add_argument("--data", default=os.environ.get("FARES_DATA_DIR", DEFAULT_DATA),
                    help="the folder of monthly CSV files (never written to)")
    ap.add_argument("--cache", default=os.environ.get("FARES_CACHE_DIR", str(DEFAULT_CACHE)),
                    help="where the per-day summaries are kept")
    ap.add_argument("--year", type=int, default=DEFAULT_YEAR)
    ap.add_argument("--format", choices=("text", "json", "csv"), default="text")
    ap.add_argument("--max-fare", type=float, default=MAX_FARE,
                    help=f"largest fare counted as real (default {MAX_FARE:,.0f}; not under {KEEP_ROWS_ABOVE:,.0f})")
    ap.add_argument("--rebuild", action="store_true", help="forget the cache and read every file again")
    args = ap.parse_args(argv)

    data_dir, cache_dir = Path(args.data), Path(args.cache)
    if not data_dir.is_dir():
        print(f"FARES: the data folder is not there: {data_dir}", file=sys.stderr)
        return 2
    if args.rebuild:
        try:
            (cache_dir / "daily.json").unlink()
        except FileNotFoundError:
            pass
    cache, notes = current_cache(data_dir, cache_dir)
    try:
        report = build_report(cache, args.year, args.max_fare)
    except ValueError as exc:
        print(f"FARES: {exc}", file=sys.stderr)
        return 2
    report["warnings"] += notes
    if not report["trips"]:
        print(f"FARES {args.year}: no trips to show. " + " | ".join(report["warnings"]))
        return 1
    if args.format == "json":
        print(json.dumps(report, indent=1))
    elif args.format == "csv":
        print(as_csv(report))
    else:
        print(as_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
