#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 - ingest the meter vendor's monthly CSV exports.

Run this when a new month's file lands (or from cron, e.g. hourly: it does
nothing and reads no data when nothing changed). It is the ONLY step that
reads the big CSV files, and it reads each one exactly once:

  <source>/yellow_tripdata_YYYY-MM.csv
      -> store/trips/source_month=YYYY-MM/trips.parquet   every column, every
                                                          row, sorted by pickup
                                                          time (for analysts)
      -> store/daily_by_source/YYYY-MM.csv                per-day counts and sums
  all of the per-day files
      -> store/fares_tile.csv.gz                          the few KB the
                                                          dashboard tile reads

A file is (re)ingested when it is new or its size / modification time changed
(a corrected re-send replaces that month). Nothing in the source folder is
ever written, moved or deleted.

Usage:
    python ingest.py                 # ingest what is new or changed
    python ingest.py --verify        # also count the CSV's lines independently
    python ingest.py --force         # re-ingest everything
    python ingest.py --source DIR --store DIR --settle-seconds 120
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import fcntl
import gzip
import io
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = "/data/tlc/yellow-2025-csv"
NAME_RE = re.compile(r"^yellow_tripdata_(\d{4}-\d{2})\.csv$")

# The vendor's columns, stated: a file whose header differs is REFUSED rather
# than silently mis-read. Money stays DOUBLE (exactly what the CSV says).
COLUMNS = {
    "VendorID": "SMALLINT",
    "tpep_pickup_datetime": "TIMESTAMP",
    "tpep_dropoff_datetime": "TIMESTAMP",
    "passenger_count": "SMALLINT",
    "trip_distance": "DOUBLE",
    "RatecodeID": "SMALLINT",
    "store_and_fwd_flag": "VARCHAR",
    "PULocationID": "INTEGER",
    "DOLocationID": "INTEGER",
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

# A fare above this is counted separately so the tile can show the average
# with and without it (one 2025 row carries a fare of $863,372.12).
# Dana's to confirm - see NOTES.md.
BIG_FARE = 1000.0

DAILY_FIELDS = [
    "pickup_date", "trips", "fare_cents",
    "neg_trips", "neg_cents", "zero_trips", "big_trips", "big_cents",
]


def log(msg: str) -> None:
    print(msg, flush=True)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_header(path: Path) -> list[str]:
    with open(path, "rb") as f:
        return f.readline().decode("utf-8-sig").rstrip("\r\n").split(",")


def count_data_lines(path: Path) -> int:
    """An independent row count: newlines in the file, less the header."""
    n = 0
    last = b"\n"
    with open(path, "rb", buffering=0) as f:
        while chunk := f.read(1 << 24):
            n += chunk.count(b"\n")
            last = chunk[-1:]
    if last != b"\n":
        n += 1
    return n - 1


def ingest_one(con, src: Path, month: str, store: Path, verify: bool) -> dict:
    header = read_header(src)
    if header != list(COLUMNS):
        raise SystemExit(
            f"REFUSED {src.name}: its header is not the one this was built for.\n"
            f"  expected: {','.join(COLUMNS)}\n  found:    {','.join(header)}\n"
            "Nothing was changed. Update COLUMNS in ingest.py after checking the new layout."
        )
    st = src.stat()
    out_dir = store / "trips" / f"source_month={month}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "trips.parquet"
    tmp = out_dir / f".trips.parquet.tmp{os.getpid()}"
    cols_sql = ", ".join(f"'{k}': '{v}'" for k, v in COLUMNS.items())
    t0 = time.time()
    # strict parsing (DuckDB's default): a row that does not fit the stated
    # types stops the ingest; nothing is skipped quietly.
    con.execute(
        f"""
        COPY (
            SELECT * FROM read_csv('{src}', header = true, columns = {{{cols_sql}}},
                                   auto_detect = false, delim = ',', quote = '"')
            ORDER BY tpep_pickup_datetime
        ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 122880)
        """
    )
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{tmp}')").fetchone()[0]
    if verify:
        lines = count_data_lines(src)
        if lines != rows:
            os.unlink(tmp)
            raise SystemExit(
                f"REFUSED {src.name}: {lines:,} data lines in the CSV but {rows:,} rows parsed."
            )
    # the per-day figures, from the Parquet just written (2 columns of it)
    daily = con.execute(
        f"""
        SELECT CAST(tpep_pickup_datetime AS DATE)                                   AS pickup_date,
               count(*)                                                             AS trips,
               CAST(sum(round(fare_amount * 100)) AS BIGINT)                        AS fare_cents,
               count(*) FILTER (fare_amount < 0)                                    AS neg_trips,
               CAST(coalesce(sum(round(fare_amount * 100)) FILTER (fare_amount < 0), 0) AS BIGINT) AS neg_cents,
               count(*) FILTER (fare_amount = 0)                                    AS zero_trips,
               count(*) FILTER (fare_amount > {BIG_FARE})                           AS big_trips,
               CAST(coalesce(sum(round(fare_amount * 100)) FILTER (fare_amount > {BIG_FARE}), 0) AS BIGINT) AS big_cents,
               count(*) FILTER (fare_amount IS NULL)                                AS null_fares,
               count(*) FILTER (abs(fare_amount * 100 - round(fare_amount * 100)) > 1e-6) AS not_whole_cents
        FROM read_parquet('{tmp}')
        GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    null_fares = sum(r[8] for r in daily)
    not_cents = sum(r[9] for r in daily)
    null_dates = sum(r[1] for r in daily if r[0] is None)
    if null_fares or null_dates:
        # the tile's average would silently be over fewer trips than it counts
        os.unlink(tmp)
        raise SystemExit(
            f"REFUSED {src.name}: {null_fares:,} rows without a fare, {null_dates:,} without a pickup time. "
            "Decide how the tile should count them, then adjust ingest.py."
        )
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(DAILY_FIELDS)
    for r in daily:
        w.writerow([r[0].isoformat(), *r[1:8]])
    (store / "daily_by_source").mkdir(parents=True, exist_ok=True)
    # the Parquet first, then the per-day file, then (by the caller) the manifest:
    # a crash in between leaves the manifest saying "not ingested" -> done again.
    os.replace(tmp, out)
    atomic_write_bytes(store / "daily_by_source" / f"{month}.csv", buf.getvalue().encode())
    st2 = src.stat()
    if (st2.st_size, st2.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
        raise SystemExit(f"{src.name} changed while it was being read; run ingest again.")
    return {
        "source_month": month,
        "csv_bytes": st.st_size,
        "csv_mtime_ns": st.st_mtime_ns,
        "rows": rows,
        "parquet": str(out.relative_to(store)),
        "parquet_bytes": out.stat().st_size,
        "fares_not_whole_cents": not_cents,
        "line_count_verified": bool(verify),
        "seconds": round(time.time() - t0, 1),
        "ingested_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def build_tile_file(store: Path, manifest: dict) -> int:
    """All per-day files -> ONE small gzip the dashboard reads. Returns its size."""
    days: dict[str, list[int]] = {}
    for name in sorted(manifest["files"]):
        month = manifest["files"][name]["source_month"]
        with open(store / "daily_by_source" / f"{month}.csv", newline="") as f:
            for row in csv.DictReader(f):
                acc = days.setdefault(row["pickup_date"], [0] * (len(DAILY_FIELDS) - 1))
                for i, k in enumerate(DAILY_FIELDS[1:]):
                    acc[i] += int(row[k])
    buf = io.StringIO()
    buf.write(f"#fares_tile,1,built,{dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}\n")
    buf.write(f"#big_fare,{BIG_FARE:g}\n")
    for name in sorted(manifest["files"]):
        e = manifest["files"][name]
        buf.write(f"#source,{name},{e['csv_bytes']},{e['csv_mtime_ns']},{e['rows']}\n")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(DAILY_FIELDS)
    for d in sorted(days):
        w.writerow([d, *days[d]])
    data = gzip.compress(buf.getvalue().encode(), compresslevel=9, mtime=0)
    atomic_write_bytes(store / "fares_tile.csv.gz", data)
    return len(data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=os.environ.get("FARES_SOURCE_DIR", DEFAULT_SOURCE))
    ap.add_argument("--store", default=os.environ.get("FARES_STORE_DIR", str(HERE / "store")))
    ap.add_argument("--force", action="store_true", help="re-ingest every file")
    ap.add_argument("--verify", action="store_true", help="count each CSV's lines independently (reads it twice)")
    ap.add_argument("--settle-seconds", type=int, default=120,
                    help="leave a file alone until it has not changed for this long (a file still being copied in)")
    args = ap.parse_args()

    source, store = Path(args.source), Path(args.store)
    if not source.is_dir():
        raise SystemExit(f"source folder not found: {source}")
    store.mkdir(parents=True, exist_ok=True)

    lock = open(store / ".ingest.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another ingest is running; nothing done.")
        return 0

    mpath = store / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {"files": {}}

    todo, ignored = [], []
    now = time.time()
    for entry in sorted(os.scandir(source), key=lambda e: e.name):
        if not entry.is_file():
            continue
        m = NAME_RE.match(entry.name)
        if not m:
            ignored.append(entry.name)
            continue
        st = entry.stat()
        known = manifest["files"].get(entry.name)
        unchanged = known and (known["csv_bytes"], known["csv_mtime_ns"]) == (st.st_size, st.st_mtime_ns)
        if unchanged and not args.force:
            continue
        if now - st.st_mtime < args.settle_seconds:
            log(f"WAIT  {entry.name}: modified {int(now - st.st_mtime)} s ago, may still be arriving; next run.")
            continue
        todo.append((Path(entry.path), m.group(1), "changed" if known else "new"))
    for name in ignored:
        log(f"NOTE  {name}: not named yellow_tripdata_YYYY-MM.csv, ignored.")
    for name in sorted(set(manifest["files"]) - {e.name for e in os.scandir(source)}):
        log(f"NOTE  {name}: ingested earlier, no longer in the source folder; its trips are KEPT.")

    csv_bytes_read = 0
    if todo:
        import duckdb  # only needed when there is work

        con = duckdb.connect()
        con.execute(f"SET temp_directory = '{store / '.duckdb_tmp'}'")
        for src, month, why in todo:
            log(f"READ  {src.name} ({why}, {src.stat().st_size:,} bytes) ...")
            entry = ingest_one(con, src, month, store, args.verify)
            csv_bytes_read += entry["csv_bytes"] * (2 if args.verify else 1)
            manifest["files"][src.name] = entry
            atomic_write_bytes(mpath, json.dumps(manifest, indent=1, sort_keys=True).encode())
            warn = (f"  WARNING {entry['fares_not_whole_cents']:,} fares are not whole cents (rounded in the tile)"
                    if entry["fares_not_whole_cents"] else "")
            log(f"  ok  {entry['rows']:,} rows -> {entry['parquet']} "
                f"({entry['parquet_bytes']:,} bytes, {entry['seconds']} s){warn}")

    tile = store / "fares_tile.csv.gz"
    if todo or not tile.exists():
        if manifest["files"]:
            size = build_tile_file(store, manifest)
            log(f"TILE  {tile} rebuilt: {size:,} bytes")
    total_csv = sum(e["csv_bytes"] for e in manifest["files"].values())
    total_pq = sum(e["parquet_bytes"] for e in manifest["files"].values())
    total_rows = sum(e["rows"] for e in manifest["files"].values())
    log(f"DONE  {len(todo)} file(s) ingested this run, {csv_bytes_read:,} CSV bytes read. "
        f"Store: {len(manifest['files'])} months, {total_rows:,} trips, "
        f"{total_csv:,} CSV bytes -> {total_pq:,} Parquet bytes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
