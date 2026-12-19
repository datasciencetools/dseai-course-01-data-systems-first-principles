# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader, rewritten for OPS-431.

One Parquet file per vendor month, as before, but each file is written with:

  * real types   - timestamps as TIMESTAMP (not text), codes and ids as small integers (not float64),
                   money and distance as DECIMAL(9,2) (exact cents, not binary floats);
  * sorted rows  - by tpep_pickup_datetime, in row groups of ~128k rows, so DuckDB's min/max statistics
                   let a question about one day read a row group or two instead of the whole file;
  * ZSTD         - instead of pandas' default Snappy.

Each source CSV is checked before anything is written (header, row count, that no amount has more than
two decimals, that no value falls outside its new type) and the output is checked after (row count and
sums against the CSV). A file is written to a temporary name and renamed into place, so a failed run never
leaves a half-written month in the store. Months whose output is already newer than their CSV are skipped
unless --force is given.

Usage:
    python load.py                       # every CSV in the vendor folder that is new or changed
    python load.py --month 2025-06       # one month (repeatable)
    python load.py --force               # rewrite even if up to date
    python load.py --src DIR --out DIR   # other folders
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(HERE, "store")

ROW_GROUP_SIZE = 131_072  # ~1/30 of a month: a day is one or two row groups
MEMORY_LIMIT = "3GB"      # the machine is shared; DuckDB spills to disk beyond this
THREADS = 4

# The vendor's columns, in the vendor's order and spelling (analysts' queries name them),
# with the type each is READ as (strict: a value that does not parse fails the load) and the
# type it is STORED as.
MONEY = "DECIMAL(9,2)"   # up to 9,999,999.99 - the year's largest value is 863,380.37
COLUMNS = [
    # name,                    read as,     stored as
    ("VendorID",               "INTEGER",   "TINYINT"),
    ("tpep_pickup_datetime",   "TIMESTAMP", "TIMESTAMP"),
    ("tpep_dropoff_datetime",  "TIMESTAMP", "TIMESTAMP"),
    ("passenger_count",        "DOUBLE",    "TINYINT"),
    ("trip_distance",          "DOUBLE",    MONEY),
    ("RatecodeID",             "DOUBLE",    "TINYINT"),
    ("store_and_fwd_flag",     "VARCHAR",   "VARCHAR"),
    ("PULocationID",           "INTEGER",   "SMALLINT"),
    ("DOLocationID",           "INTEGER",   "SMALLINT"),
    ("payment_type",           "INTEGER",   "TINYINT"),
    ("fare_amount",            "DOUBLE",    MONEY),
    ("extra",                  "DOUBLE",    MONEY),
    ("mta_tax",                "DOUBLE",    MONEY),
    ("tip_amount",             "DOUBLE",    MONEY),
    ("tolls_amount",           "DOUBLE",    MONEY),
    ("improvement_surcharge",  "DOUBLE",    MONEY),
    ("total_amount",           "DOUBLE",    MONEY),
    ("congestion_surcharge",   "DOUBLE",    MONEY),
    ("Airport_fee",            "DOUBLE",    MONEY),
    ("cbd_congestion_fee",     "DOUBLE",    MONEY),
]
NAMES = [c[0] for c in COLUMNS]
DECIMALS = [c[0] for c in COLUMNS if c[2] == MONEY]
SMALL_INTS = [c[0] for c in COLUMNS if c[2] in ("TINYINT", "SMALLINT")]


class LoadError(Exception):
    pass


def q(name: str) -> str:
    return '"' + name + '"'


def count_lines(path: str) -> int:
    n = 0
    with open(path, "rb") as f:
        while chunk := f.read(1 << 24):
            n += chunk.count(b"\n")
    return n


def check_header(path: str) -> None:
    with open(path, newline="") as f:
        header = f.readline().strip().split(",")
    if header != NAMES:
        raise LoadError(
            f"{os.path.basename(path)}: the vendor's columns changed.\n"
            f"  expected: {NAMES}\n  got:      {header}\n"
            "Update COLUMNS in load.py (and tell the analysts) before loading this month.")


def load_month(con: duckdb.DuckDBPyConnection, csv: str, out_dir: str) -> dict:
    base = os.path.basename(csv)
    name = base.replace(".csv", ".parquet")
    final = os.path.join(out_dir, name)
    tmp = final + ".tmp"
    t0 = time.time()

    check_header(csv)
    lines = count_lines(csv)
    with open(csv, "rb") as f:
        f.seek(-1, os.SEEK_END)
        ends_with_newline = f.read(1) == b"\n"
    expected_rows = lines - 1 if ends_with_newline else lines

    # 1. Read the CSV strictly into a temporary table (a bad value stops the load here).
    cols = "{" + ", ".join(f"'{n}': '{r}'" for n, r, _ in COLUMNS) + "}"
    con.execute("DROP TABLE IF EXISTS raw")
    con.execute(f"""
        CREATE TEMP TABLE raw AS
        SELECT * FROM read_csv(?, header = true, delim = ',', quote = '"', columns = {cols},
                               timestampformat = '%Y-%m-%d %H:%M:%S', auto_detect = false)
    """, [csv])
    rows = con.execute("SELECT count(*) FROM raw").fetchone()[0]
    if rows != expected_rows:
        raise LoadError(f"{base}: read {rows} rows, the file has {expected_rows} data lines")

    # 2. Check every value fits its stored type without loss.
    problems = []
    for n in DECIMALS:
        bad = con.execute(f"""
            SELECT count(*) FROM raw
            WHERE {q(n)} IS NOT NULL
              AND (abs({q(n)}) >= 1e7 OR abs({q(n)} * 100 - round({q(n)} * 100)) > 1e-6)
        """).fetchone()[0]
        if bad:
            problems.append(f"{n}: {bad} values do not fit DECIMAL(9,2)")
    for n in SMALL_INTS:
        stored = dict((c[0], c[2]) for c in COLUMNS)[n]
        lo, hi = (-128, 127) if stored == "TINYINT" else (-32768, 32767)
        bad = con.execute(f"""
            SELECT count(*) FROM raw
            WHERE {q(n)} IS NOT NULL AND ({q(n)} <> floor({q(n)}) OR {q(n)} < {lo} OR {q(n)} > {hi})
        """).fetchone()[0]
        if bad:
            problems.append(f"{n}: {bad} values are not whole numbers in {stored}'s range")
    bad = con.execute("""
        SELECT count(*) FROM raw WHERE store_and_fwd_flag IS NOT NULL AND store_and_fwd_flag NOT IN ('Y', 'N')
    """).fetchone()[0]
    if bad:
        problems.append(f"store_and_fwd_flag: {bad} values other than Y/N")
    if problems:
        raise LoadError(f"{base}: values would change in the store:\n  " + "\n  ".join(problems))

    # 3. Write the month: typed, sorted by pickup time, small row groups, ZSTD.
    select = ", ".join(
        f"CAST({q(n)} AS {stored}) AS {q(n)}" if read != stored else q(n) for n, read, stored in COLUMNS)
    if os.path.exists(tmp):
        os.remove(tmp)
    con.execute(f"""
        COPY (SELECT {select} FROM raw ORDER BY tpep_pickup_datetime, tpep_dropoff_datetime)
        TO '{tmp}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {ROW_GROUP_SIZE})
    """)

    # 4. Read the written file back and compare it with the CSV.
    sums = ", ".join(f"sum({q(n)})" for n in DECIMALS)
    src = con.execute(f"SELECT count(*), {', '.join(f'sum(CAST({q(n)} AS {MONEY}))' for n in DECIMALS)}, "
                      f"min(tpep_pickup_datetime), max(tpep_pickup_datetime) FROM raw").fetchone()
    dst = con.execute(f"SELECT count(*), {sums}, min(tpep_pickup_datetime), max(tpep_pickup_datetime) "
                      f"FROM read_parquet(?)", [tmp]).fetchone()
    if src != dst:
        os.remove(tmp)
        raise LoadError(f"{base}: the written file does not match the CSV\n  csv:  {src}\n  file: {dst}")

    # 5. What an analyst should know about this month (kept, not dropped).
    month = base.split("_")[-1].replace(".csv", "")  # e.g. 2025-06
    stats = con.execute(f"""
        SELECT
          count(*) FILTER (WHERE strftime(tpep_pickup_datetime, '%Y-%m') <> '{month}'),
          count(*) FILTER (WHERE tpep_dropoff_datetime < tpep_pickup_datetime),
          count(*) FILTER (WHERE passenger_count IS NULL)
        FROM raw
    """).fetchone()
    con.execute("DROP TABLE raw")

    os.replace(tmp, final)
    info = {
        "file": name,
        "source": base,
        "rows": rows,
        "bytes": os.path.getsize(final),
        "pickups_outside_month": stats[0],
        "dropoff_before_pickup": stats[1],
        "null_passenger_count": stats[2],
        "seconds": round(time.time() - t0, 1),
    }
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--month", action="append", help="YYYY-MM; repeatable; default: all")
    ap.add_argument("--force", action="store_true", help="rewrite months that are up to date")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    csvs = sorted(glob.glob(os.path.join(a.src, "*.csv")))
    if a.month:
        csvs = [c for c in csvs if any(c.endswith(f"_{m}.csv") for m in a.month)]
        missing = set(a.month) - {c.split("_")[-1][:-4] for c in csvs}
        if missing:
            print(f"no CSV for: {', '.join(sorted(missing))}", file=sys.stderr)
            return 2

    con = duckdb.connect()
    con.execute(f"SET memory_limit = '{MEMORY_LIMIT}'")
    con.execute(f"SET threads = {THREADS}")
    con.execute(f"SET temp_directory = '{os.path.join(a.out, '.duckdb-tmp')}'")
    con.execute("SET preserve_insertion_order = false")

    manifest_path = os.path.join(a.out, "_manifest.json")
    manifest = {}
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            manifest = json.load(f)

    failed = 0
    for csv in csvs:
        final = os.path.join(a.out, os.path.basename(csv).replace(".csv", ".parquet"))
        if not a.force and os.path.exists(final) and os.path.getmtime(final) >= os.path.getmtime(csv):
            print("up to date", os.path.basename(final))
            continue
        try:
            info = load_month(con, csv, a.out)
        except (LoadError, duckdb.Error) as e:
            failed += 1
            print(f"FAILED {os.path.basename(csv)}: {e}", file=sys.stderr)
            continue
        manifest[info["file"]] = info
        with open(manifest_path + ".tmp", "w") as f:
            json.dump(manifest, f, indent=1, sort_keys=True)
        os.replace(manifest_path + ".tmp", manifest_path)
        print("wrote {file}: {rows} rows, {bytes} bytes, {pickups_outside_month} pickups outside the month, "
              "{seconds}s".format(**info))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
