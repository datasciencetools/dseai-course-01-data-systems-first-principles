#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Ingest the vendor's monthly CSV exports (OPS-412). Run by cron, NOT by the dashboard.

What it does, and only for months that are new or whose CSV changed (size or modification time):

  1. CSV -> one Parquet file per month, sorted by pickup time, zstd-compressed, with a fixed schema
     (store/trips/source_month=YYYY-MM/trips.parquet). This is the copy analysts query: a query reads
     only the columns and the row groups it needs instead of the whole CSV.
  2. Rebuilds the tiny daily summary the dashboard reads (store/fares_daily.json.gz) from the Parquet
     files (two columns of them).

With nothing new in the folder it reads no data at all (a directory listing and the summary's manifest).
Safe to run at any time and from several places at once (a lock; every file is replaced atomically).

    python ingest.py                 # ingest what is new or changed
    python ingest.py --resummarize   # rebuild the summary only (e.g. after changing FARE_CAP)
    python ingest.py --force         # convert every month again
"""
from __future__ import annotations

import argparse
import fcntl
import gzip
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone

import duckdb

from common import (FARE_CAP, LOCK, SOURCE_DIR, STORE_DIR, SUMMARY, TRIPS_DIR, human, io_bytes,
                    list_sources)

# The export's columns, in order, with the types we hold them to. A file whose header differs is
# refused (nothing of it is published) rather than guessed at.
COLUMNS = {
    "VendorID": "SMALLINT",
    "tpep_pickup_datetime": "TIMESTAMP",
    "tpep_dropoff_datetime": "TIMESTAMP",
    "passenger_count": "SMALLINT",
    "trip_distance": "DOUBLE",
    "RatecodeID": "SMALLINT",
    "store_and_fwd_flag": "VARCHAR",
    "PULocationID": "SMALLINT",
    "DOLocationID": "SMALLINT",
    "payment_type": "SMALLINT",
    "fare_amount": "DOUBLE",
    "extra": "DOUBLE",
    "mta_tax": "DOUBLE",
    "tip_amount": "DOUBLE",
    "tolls_amount": "DOUBLE",
    "improvement_surcharge": "DOUBLE",
    "total_amount": "DOUBLE",
    "congestion_surcharge": "DOUBLE",
    "Airport_fee": "DOUBLE",
    "cbd_congestion_fee": "DOUBLE",
}


class Refused(Exception):
    """A month's file that cannot be published as it is."""


def log(msg: str) -> None:
    print(f"[ingest] {msg}", file=sys.stderr, flush=True)


def read_manifest() -> dict:
    try:
        with gzip.open(SUMMARY, "rt") as f:
            return json.load(f).get("sources", {})
    except (OSError, ValueError):
        return {}


def check_header(path) -> None:
    with open(path, "r", newline="") as f:
        header = f.readline().rstrip("\r\n").split(",")
    if header != list(COLUMNS):
        raise Refused(f"its header is not the export's known header.\n"
                      f"  expected: {','.join(COLUMNS)}\n  found:    {','.join(header)}")


def convert_month(con: duckdb.DuckDBPyConnection, month: str, src) -> int:
    """One month's CSV -> Parquet. Returns the row count. Any malformed line stops the conversion."""
    check_header(src)
    out_dir = TRIPS_DIR / f"source_month={month}"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "trips.parquet.tmp"
    cols = ", ".join(f"'{k}': '{v}'" for k, v in COLUMNS.items())
    try:
        con.execute(f"""
        COPY (
            SELECT * FROM read_csv('{src}', header = true, columns = {{{cols}}},
                                   timestampformat = '%Y-%m-%d %H:%M:%S')
            ORDER BY tpep_pickup_datetime
        ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 122880)
        """)
    except duckdb.Error as e:
        tmp.unlink(missing_ok=True)
        raise Refused(f"a line does not parse as the export's columns.\n  {str(e).strip().splitlines()[0]}\n  "
                      + "\n  ".join(l for l in str(e).splitlines() if l.startswith(("Line", "  file", "Original"))))
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{tmp}')").fetchone()[0]
    # The CSV's own line count, counted independently of the CSV parser.
    lines = 0
    with open(src, "rb") as f:
        while chunk := f.read(1 << 24):
            lines += chunk.count(b"\n")
    if rows != lines - 1:
        tmp.unlink()
        raise Refused(f"{lines - 1} data lines but {rows} rows parsed.")
    os.replace(tmp, out_dir / "trips.parquet")
    return rows


def summarize(con: duckdb.DuckDBPyConnection, sources: dict) -> dict:
    """The daily summary, from the Parquet files (pickup time and fare only)."""
    days = con.execute(f"""
        SELECT strftime(CAST(tpep_pickup_datetime AS DATE), '%Y-%m-%d')       AS day,
               count(*)                                                        AS n_all,
               round(coalesce(sum(fare_amount), 0), 2)                         AS sum_all,
               count(*) FILTER (fare_amount < 0)                               AS n_neg,
               count(*) FILTER (fare_amount = 0)                               AS n_zero,
               count(*) FILTER (fare_amount > {FARE_CAP})                      AS n_over,
               count(*) FILTER (fare_amount IS NULL)                           AS n_null,
               count(*) FILTER (fare_amount > 0 AND fare_amount <= {FARE_CAP}) AS n_ok,
               round(coalesce(sum(fare_amount)
                     FILTER (fare_amount > 0 AND fare_amount <= {FARE_CAP}), 0), 2) AS sum_ok
        FROM read_parquet('{TRIPS_DIR}/*/trips.parquet')
        GROUP BY 1 ORDER BY 1
    """).fetchall()
    fields = ["day", "n_all", "sum_all", "n_neg", "n_zero", "n_over", "n_null", "n_ok", "sum_ok"]
    return {
        "version": 1,
        "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_dir": str(SOURCE_DIR),
        "fare_cap": FARE_CAP,
        "sources": sources,          # what was ingested: month -> name, size, mtime_ns, rows
        "fields": fields,
        "days": [list(r) for r in days],
    }


def write_summary(doc: dict) -> None:
    tmp = SUMMARY.with_suffix(".tmp")
    with open(tmp, "wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as gz:
            gz.write(json.dumps(doc, separators=(",", ":")).encode())
        raw.flush()
        os.fsync(raw.fileno())
    os.replace(tmp, SUMMARY)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="convert every month again")
    ap.add_argument("--resummarize", action="store_true", help="rebuild the daily summary only")
    args = ap.parse_args()

    STORE_DIR.mkdir(parents=True, exist_ok=True)
    TRIPS_DIR.mkdir(parents=True, exist_ok=True)
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another ingest is running; nothing done")
        return 0

    t0, b0 = time.time(), io_bytes()
    current = list_sources()
    known = read_manifest()

    def same(month: str) -> bool:
        k, c = known.get(month), current[month]
        return (bool(k) and k["size"] == c["size"] and k["mtime_ns"] == c["mtime_ns"]
                and (TRIPS_DIR / f"source_month={month}" / "trips.parquet").exists())

    todo = [m for m in current if args.force or not same(m)]
    gone = [m for m in known if m not in current]
    if not todo and not gone and not args.resummarize:
        log(f"up to date: {len(current)} month(s), nothing new. Bytes read: {human(io_bytes() - b0)}")
        return 0

    con = duckdb.connect()
    con.execute(f"SET temp_directory = '{STORE_DIR / '.duckdb-tmp'}'")
    sources = {m: known[m] for m in current if m in known and m not in todo}
    refused: list[str] = []
    for month in todo:
        src = SOURCE_DIR / current[month]["name"]
        t = time.time()
        try:
            rows = convert_month(con, month, src)
        except Refused as e:
            # The month's last good copy (if any) stays as it is; the other months go on.
            refused.append(month)
            if month in known and (TRIPS_DIR / f"source_month={month}" / "trips.parquet").exists():
                sources[month] = known[month]
            log(f"REFUSED {src.name}: {e}\n  Nothing of this file was published; the tile will keep "
                "warning that it is not ingested.")
            continue
        # The file as it was when we listed it; if the vendor was still writing it, the next run sees a change.
        sources[month] = {**current[month], "rows": rows}
        pq = TRIPS_DIR / f"source_month={month}" / "trips.parquet"
        log(f"{month}: {rows:,} rows, CSV {human(current[month]['size'])} -> Parquet "
            f"{human(pq.stat().st_size)} in {time.time() - t:.1f}s")
    for month in gone:
        shutil.rmtree(TRIPS_DIR / f"source_month={month}", ignore_errors=True)
        log(f"{month}: its CSV is gone from the folder; its Parquet copy was removed")

    doc = summarize(con, dict(sorted(sources.items())))
    write_summary(doc)
    shutil.rmtree(STORE_DIR / ".duckdb-tmp", ignore_errors=True)
    log(f"summary: {len(doc['days'])} pickup dates -> {SUMMARY.name} ({human(SUMMARY.stat().st_size)})")
    log(f"done in {time.time() - t0:.1f}s. Bytes read by this run: {human(io_bytes() - b0)}")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
