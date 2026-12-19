#!/usr/bin/env python
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Bring the trip store up to date with the vendor's CSV folder (OPS-412).

Run it from a scheduler (hourly or daily is plenty) — NOT from the dashboard.
It is safe to run at any time and as often as you like:

  * a CSV that is new, or whose size or modification time changed, is converted
    to Parquet (all rows, all columns) and counted per pickup date;
  * a CSV already converted is not opened at all — a run with nothing new reads
    one directory listing and one small JSON file;
  * every file is written under a temporary name and renamed when complete, so
    the dashboard never sees half a file; one run at a time (a lock).

    python ingest.py            # convert what is new or changed
    python ingest.py --status   # say what a run would do, change nothing
    python ingest.py --rebuild  # convert everything again
"""
from __future__ import annotations

import argparse
import fcntl
import json
import sys
import time
from datetime import datetime, timezone

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

import tripstore as ts


def plan(sources: dict, manifest: dict, rebuild: bool, min_age_s: float):
    """Which CSV files to convert, which to wait for, which have gone."""
    todo, waiting = [], []
    now_ns = time.time_ns()
    for name, st in sources.items():
        have = manifest["sources"].get(name)
        same = (have and have["size"] == st["size"]
                and have["mtime_ns"] == st["mtime_ns"]
                and (ts.TRIPS_DIR / have["parquet"]).exists()
                and (ts.DAILY_BY_FILE_DIR / have["parquet"]).exists())
        if same and not rebuild:
            continue
        # A file still being copied into the folder must not be converted half.
        if (now_ns - st["mtime_ns"]) / 1e9 < min_age_s:
            waiting.append(name)
        else:
            todo.append(name)
    gone = [n for n in manifest["sources"] if n not in sources]
    return todo, waiting, gone


def convert(con: duckdb.DuckDBPyConnection, name: str) -> dict:
    """One CSV -> trips/<stem>.parquet and daily_by_file/<stem>.parquet."""
    src = ts.CSV_DIR / name
    stem = name[:-4]
    before = src.stat()

    header = [c[0] for c in con.execute(
        f"DESCRIBE SELECT * FROM read_csv({ts.sql_str(src)}, header=true, all_varchar=true)"
    ).fetchall()]
    missing = [c for c in ts.REQUIRED_COLUMNS if c not in header]
    if missing:
        raise RuntimeError(f"{name}: no column {missing} — not converted")
    # Stated types for the columns we know; a column the vendor adds later is
    # kept with the type DuckDB reads it as (and reported, below).
    types = {c: t for c, t in ts.COLUMN_TYPES.items() if c in header}
    types_sql = "{" + ", ".join(f"{ts.sql_str(c)}: {ts.sql_str(t)}" for c, t in types.items()) + "}"

    out = ts.TRIPS_DIR / f"{stem}.parquet"
    tmp = out.with_name(out.name + ".tmp")
    # Sorted by pickup time: each row group then covers a narrow span of time,
    # and a query with a date filter reads only the groups of its dates.
    rows = con.execute(f"""
        COPY (
            SELECT CAST(tpep_pickup_datetime AS DATE) AS pickup_date, *
            FROM read_csv({ts.sql_str(src)}, header=true, types={types_sql})
            ORDER BY tpep_pickup_datetime
        ) TO {ts.sql_str(tmp)}
        (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 122880)
    """).fetchone()[0]

    after = src.stat()
    if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{name}: changed while it was being read — not converted")
    stored = con.execute(f"SELECT count(*) FROM read_parquet({ts.sql_str(tmp)})").fetchone()[0]
    if stored != rows or rows == 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{name}: {rows} rows read, {stored} stored — not converted")

    # That file's rows per pickup date. `trips` counts every row; the other
    # columns let the dashboard apply a fare rule without reading trips again.
    daily = ts.DAILY_BY_FILE_DIR / f"{stem}.parquet"
    daily_tmp = daily.with_name(daily.name + ".tmp")
    con.execute(f"""
        COPY (
            SELECT pickup_date,
                   count(*)                                             AS trips,
                   count(fare_amount)                                   AS fare_trips,
                   coalesce(sum(fare_amount), 0)::DECIMAL(18,2)         AS fare_sum,
                   count(*) FILTER (fare_amount < 0)                    AS neg_trips,
                   coalesce(sum(fare_amount) FILTER (fare_amount < 0), 0)::DECIMAL(18,2) AS neg_fare_sum,
                   count(*) FILTER (fare_amount = 0)                    AS zero_trips,
                   count(*) FILTER (fare_amount > {ts.BIG_FARE})        AS big_trips,
                   coalesce(sum(fare_amount) FILTER (fare_amount > {ts.BIG_FARE}), 0)::DECIMAL(18,2) AS big_fare_sum
            FROM read_parquet({ts.sql_str(tmp)})
            GROUP BY pickup_date ORDER BY pickup_date
        ) TO {ts.sql_str(daily_tmp)} (FORMAT parquet, COMPRESSION zstd)
    """)
    tmp.replace(out)
    daily_tmp.replace(daily)
    return {
        "size": before.st_size, "mtime_ns": before.st_mtime_ns,
        "rows": rows, "parquet": out.name, "parquet_bytes": out.stat().st_size,
        "columns": header,
        "ingested_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def build_daily_fares(con: duckdb.DuckDBPyConnection, manifest: dict) -> int:
    """Add the per-file day counts up into the one file the dashboard reads."""
    parts = [str(ts.DAILY_BY_FILE_DIR / s["parquet"]) for s in manifest["sources"].values()]
    if not parts:
        return 0
    files = "[" + ", ".join(ts.sql_str(p) for p in parts) + "]"
    # A pickup date can lie in two files (a trip just after midnight on the
    # 1st sits in the month before's export): the files are added up.
    table = con.sql(f"""
        SELECT pickup_date,
               sum(trips)::BIGINT AS trips, sum(fare_trips)::BIGINT AS fare_trips,
               sum(fare_sum)::DECIMAL(18,2) AS fare_sum,
               sum(neg_trips)::BIGINT AS neg_trips, sum(neg_fare_sum)::DECIMAL(18,2) AS neg_fare_sum,
               sum(zero_trips)::BIGINT AS zero_trips,
               sum(big_trips)::BIGINT AS big_trips, sum(big_fare_sum)::DECIMAL(18,2) AS big_fare_sum
        FROM read_parquet({files})
        GROUP BY pickup_date ORDER BY pickup_date
    """).to_arrow_table()
    # What it was built from travels INSIDE the file, so the dashboard's script
    # can tell "a new CSV is waiting" from this one read.
    meta = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "big_fare": ts.BIG_FARE,
        "sources": {n: [s["size"], s["mtime_ns"], s["rows"]] for n, s in manifest["sources"].items()},
    }
    table = table.replace_schema_metadata({"tripstore": json.dumps(meta, separators=(",", ":"))})
    sink = pa.BufferOutputStream()
    pq.write_table(table, sink, compression="zstd", compression_level=19,
                   write_statistics=False, use_dictionary=False)
    data = sink.getvalue().to_pybytes()
    ts.write_atomic(ts.DAILY_FARES, data)
    return len(data)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="say what a run would do; change nothing")
    ap.add_argument("--rebuild", action="store_true", help="convert every CSV again")
    ap.add_argument("--min-age-seconds", type=float, default=120,
                    help="leave a CSV alone until it has not changed for this long (default 120)")
    args = ap.parse_args()

    sources = ts.list_sources()
    manifest = ts.load_manifest()
    todo, waiting, gone = plan(sources, manifest, args.rebuild, args.min_age_seconds)

    if args.status:
        print(f"CSV folder : {ts.CSV_DIR}  ({len(sources)} files)")
        print(f"store      : {ts.STORE_DIR}  ({len(manifest['sources'])} files converted)")
        print(f"to convert : {', '.join(todo) or 'nothing'}")
        if waiting:
            print(f"too fresh  : {', '.join(waiting)}")
        if gone:
            print(f"GONE from the CSV folder (still in the store): {', '.join(gone)}")
        return 0

    for d in (ts.TRIPS_DIR, ts.DAILY_BY_FILE_DIR):
        d.mkdir(parents=True, exist_ok=True)
    lock = open(ts.LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("another ingest is running — nothing done", file=sys.stderr)
        return 3

    con = duckdb.connect()
    con.execute(f"SET temp_directory = {ts.sql_str(ts.STORE_DIR / '.tmp')}")
    con.execute("SET memory_limit = '8GB'")
    con.execute("SET preserve_insertion_order = true")

    failed = []
    known = [c for s in manifest["sources"].values() for c in s["columns"]]
    for name in todo:
        t0 = time.time()
        try:
            entry = convert(con, name)
        except Exception as e:  # one bad file must not stop the others
            failed.append(name)
            print(f"FAILED  {name}: {e}", file=sys.stderr)
            continue
        new_cols = [c for c in entry["columns"] if known and c not in known]
        lost_cols = sorted({c for c in known if c not in entry["columns"]})
        manifest["sources"][name] = entry
        manifest["sources"] = dict(sorted(manifest["sources"].items()))
        # After every file: a crash keeps what is already converted.
        ts.write_atomic(ts.MANIFEST, json.dumps(manifest, indent=1).encode())
        print(f"converted {name}: {entry['rows']:,} rows, "
              f"{entry['size']:,} -> {entry['parquet_bytes']:,} bytes, {time.time() - t0:.1f} s")
        if new_cols:
            print(f"  NOTE: columns not seen before: {new_cols}")
        if lost_cols:
            print(f"  NOTE: columns of earlier files that this one lacks: {lost_cols}")

    if todo or not ts.DAILY_FARES.exists():
        n = build_daily_fares(con, manifest)
        print(f"daily_fares.parquet rebuilt: {n:,} bytes")
    else:
        print("nothing new — no CSV was opened")
    if waiting:
        print(f"left for the next run (changed under {args.min_age_seconds:.0f} s ago): {', '.join(waiting)}")
    if gone:
        print(f"WARNING: in the store but no longer in the CSV folder: {', '.join(gone)} "
              f"(kept; remove them by hand and run --rebuild if that is wanted)", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
