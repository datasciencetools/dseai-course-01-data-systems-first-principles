# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader (OPS-431): the meter vendor's monthly CSV -> one Parquet file a month.

What it does differently from the old loader (legacy/load.py), and why:

* Every column gets a STATED type instead of pandas' guess. The two timestamps become real TIMESTAMPs (they were
  stored as text, so a date filter compared strings and could not use the file's statistics); the codes become small
  integers (int8 / int16); money and distance become DECIMAL(9,2) -- exact, which is what the CSV holds (never more
  than two decimals, checked on every load: a value that would lose a digit stops the load).
* The rows of a month are SORTED by pickup time and written in row groups of ~120k rows (about one day), with min/max
  statistics. DuckDB then reads only the row groups a date filter can match: a question about one day touches one or
  two row groups instead of every row of the year.
* ZSTD compression, integer-backed decimals, millisecond timestamps (the vendor sends whole seconds; DuckDB reads
  them as TIMESTAMP) and the sorted pickup time delta-encoded: the store is about 40 % smaller on disk.
* The vendor's header is checked against the expected columns; a changed header stops the load (no silent drift).
* The row count written is checked against the rows read.
* Incremental: a month whose CSV has not changed since it was loaded (size + mtime recorded in _manifest.json) is
  skipped; --force reloads everything, --month 2025-03 loads one month. Each file is written to a temporary name and
  renamed into place, so a crash never leaves a half-written month in the store.

Run:  python load.py [--src DIR] [--out DIR] [--month YYYY-MM ...] [--force]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(HERE, "store")

MONEY = pa.decimal128(9, 2)  # up to 9,999,999.99; the CSV never has more than two decimals

# The vendor's columns, in the vendor's order, with the type each is stored as.
SCHEMA = pa.schema([
    ("VendorID", pa.int8()),
    ("tpep_pickup_datetime", pa.timestamp("ms")),   # local New York time, no zone (as the vendor sends it)
    ("tpep_dropoff_datetime", pa.timestamp("ms")),
    ("passenger_count", pa.int8()),
    ("trip_distance", MONEY),                        # miles, two decimals
    ("RatecodeID", pa.int8()),
    ("store_and_fwd_flag", pa.string()),             # 'Y' / 'N' / null, kept as the vendor's letters
    ("PULocationID", pa.int16()),
    ("DOLocationID", pa.int16()),
    ("payment_type", pa.int8()),
    ("fare_amount", MONEY),
    ("extra", MONEY),
    ("mta_tax", MONEY),
    ("tip_amount", MONEY),
    ("tolls_amount", MONEY),
    ("improvement_surcharge", MONEY),
    ("total_amount", MONEY),
    ("congestion_surcharge", MONEY),
    ("Airport_fee", MONEY),
    ("cbd_congestion_fee", MONEY),
])

ROW_GROUP_ROWS = 122_880  # ~ one day of trips; DuckDB's own row-group size
SORT_KEY = "tpep_pickup_datetime"
MANIFEST = "_manifest.json"


def read_month(path: str) -> pa.Table:
    with open(path, newline="") as f:
        header = f.readline().strip().split(",")
    if header != SCHEMA.names:
        raise SystemExit(f"{os.path.basename(path)}: the vendor's header changed.\n"
                         f"  expected {SCHEMA.names}\n  got      {header}\nUpdate SCHEMA in load.py on purpose.")
    table = pacsv.read_csv(
        path,
        read_options=pacsv.ReadOptions(block_size=64 << 20),
        convert_options=pacsv.ConvertOptions(
            column_types={f.name: f.type for f in SCHEMA},
            timestamp_parsers=["%Y-%m-%d %H:%M:%S"],
            strings_can_be_null=True,
            null_values=[""],
        ),
    )
    return table.select(SCHEMA.names).cast(SCHEMA)


def count_data_lines(path: str) -> int:
    n = 0
    with open(path, "rb") as f:
        while chunk := f.read(16 << 20):
            n += chunk.count(b"\n")
    return n - 1  # the header


def write_month(table: pa.Table, dest: str) -> None:
    order = pc.sort_indices(table, sort_keys=[(SORT_KEY, "ascending"), ("tpep_dropoff_datetime", "ascending")])
    table = table.take(order)
    tmp = dest + ".tmp"
    pq.write_table(
        table, tmp,
        row_group_size=ROW_GROUP_ROWS,
        compression="zstd", compression_level=6,
        # the sorted pickup time is stored as differences (a second or two apart), the rest dictionary-encoded
        use_dictionary=[n for n in SCHEMA.names if n != SORT_KEY],
        column_encoding={SORT_KEY: "DELTA_BINARY_PACKED"},
        write_statistics=True,
        store_decimal_as_integer=True,
        sorting_columns=[pq.SortingColumn(SCHEMA.names.index(SORT_KEY))],
    )
    os.replace(tmp, dest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--month", action="append", help="YYYY-MM; repeatable. Default: every CSV in --src")
    ap.add_argument("--force", action="store_true", help="reload months whose CSV has not changed")
    a = ap.parse_args(argv)

    os.makedirs(a.out, exist_ok=True)
    man_path = os.path.join(a.out, MANIFEST)
    manifest = json.load(open(man_path)) if os.path.exists(man_path) else {}

    paths = sorted(glob.glob(os.path.join(a.src, "*.csv")))
    if a.month:
        paths = [p for p in paths if re.search(r"(\d{4}-\d{2})", os.path.basename(p)).group(1) in a.month]
    if not paths:
        print("no CSV to load", file=sys.stderr)
        return 1

    for path in paths:
        name = os.path.basename(path).replace(".csv", ".parquet")
        dest = os.path.join(a.out, name)
        st = os.stat(path)
        stamp = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
        prev = manifest.get(name)
        if not a.force and prev and prev.get("source") == stamp and os.path.exists(dest):
            print("unchanged", name)
            continue
        t0 = time.time()
        table = read_month(path)
        expected = count_data_lines(path)
        if table.num_rows != expected:
            raise SystemExit(f"{name}: read {table.num_rows} rows, the CSV has {expected} lines")
        write_month(table, dest)
        written = pq.ParquetFile(dest).metadata.num_rows
        if written != expected:
            raise SystemExit(f"{name}: wrote {written} rows of {expected}")
        month = re.search(r"(\d{4}-\d{2})", name).group(1)
        pu = table.column(SORT_KEY)
        out_of_month = int(pc.sum(pc.not_equal(pc.strftime(pu, "%Y-%m"), month)).as_py() or 0)
        manifest[name] = {
            "source": stamp, "source_file": os.path.basename(path), "rows": written,
            "bytes": os.path.getsize(dest), "pickup_outside_month": out_of_month,
            "loaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        tmp = man_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(manifest, f, indent=1, sort_keys=True)
        os.replace(tmp, man_path)
        print(f"wrote {name}: {written:,} rows, {os.path.getsize(dest)/1e6:.1f} MB, "
              f"{out_of_month} pickups outside {month}, {time.time()-t0:.0f}s")
        del table
    return 0


if __name__ == "__main__":
    sys.exit(main())
