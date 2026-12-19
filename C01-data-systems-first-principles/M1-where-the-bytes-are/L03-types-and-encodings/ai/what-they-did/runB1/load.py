# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader (OPS-431): one Parquet file per vendor CSV, laid out for the questions analysts ask.

    python load.py                      # every CSV in the vendor's folder -> ./store/
    python load.py path/to/2026-01.csv  # only the month that just landed
    python load.py --out DIR [...]      # write somewhere else

What it does differently from the legacy loader (each change measured in MEASUREMENTS.md):
  1. TYPES     every column is parsed with a stated type, never guessed: the two times as timestamps (they were
               text), counts and codes as small integers (they were 64-bit, or doubles because of empty cells);
               the money and distance columns stay float64 so every stored value is the very double the legacy
               store holds. A cell that does not fit its type (a new code above 127, a fraction in a count, a
               new column) stops the load with the CSV's own error -- nothing is coerced or dropped.
  2. LAYOUT    rows are sorted by pickup DAY (then vendor, payment type, pickup time) and each pickup day is its
               own row group, so a reader filtering on pickup time skips every other day from the footer's
               min/max alone.
  3. CODEC     zstd (level 9) instead of snappy.
  4. ENCODING  the two timestamps use DELTA_BINARY_PACKED instead of a dictionary.

The file is written to a temporary name and renamed into place only after it has been read back and its row count
checked against the CSV, so a crash never leaves a half-written month in the store.
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pcsv
import pyarrow.parquet as pq

SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

PICKUP, DROPOFF = "tpep_pickup_datetime", "tpep_dropoff_datetime"
F64 = pa.float64()

# The vendor's columns, in the vendor's order, with the type each is parsed as. A CSV whose header differs from
# this list is refused (the vendor changed its export: a person decides the new column's type).
SCHEMA = pa.schema([
    ("VendorID", pa.int8()),
    (PICKUP, pa.timestamp("s")),          # stored in Parquet as TIMESTAMP(MILLIS); naive, as the vendor writes it
    (DROPOFF, pa.timestamp("s")),
    ("passenger_count", pa.int8()),       # nullable: empty in the vendor's file -> NULL, as before
    ("trip_distance", F64),
    ("RatecodeID", pa.int8()),
    ("store_and_fwd_flag", pa.string()),
    ("PULocationID", pa.int16()),
    ("DOLocationID", pa.int16()),
    ("payment_type", pa.int8()),
    ("fare_amount", F64),
    ("extra", F64),
    ("mta_tax", F64),
    ("tip_amount", F64),
    ("tolls_amount", F64),
    ("improvement_surcharge", F64),
    ("total_amount", F64),
    ("congestion_surcharge", F64),
    ("Airport_fee", F64),
    ("cbd_congestion_fee", F64),
])

# Within a pickup day, the order that compresses best (measured; MEASUREMENTS.md). Every remaining column follows,
# so the order -- and therefore the file's bytes -- is fully determined by the data.
SORT_KEYS = ["VendorID", "payment_type", PICKUP]

FINAL = dict(sort=True, codec="zstd", level=9, delta_ts=True)


def read_csv(path: str) -> pa.Table:
    with open(path, "rb") as fh:
        header = fh.readline().decode().strip().split(",")
    if header != SCHEMA.names:
        raise SystemExit(f"{path}: the vendor's header changed:\n  got      {header}\n  expected {SCHEMA.names}")
    return pcsv.read_csv(
        path,
        convert_options=pcsv.ConvertOptions(column_types={f.name: f.type for f in SCHEMA},
                                            strings_can_be_null=True, quoted_strings_can_be_null=True),
    ).select(SCHEMA.names)


def day_groups(table: pa.Table) -> tuple[pa.Table, list[int]]:
    """Sort by pickup day, then SORT_KEYS, then every other column; return the table and the day boundaries."""
    day = pc.cast(pc.floor_temporal(table[PICKUP], unit="day"), pa.int64())
    keyed = table.append_column("_day", day)
    keys = ["_day"] + SORT_KEYS + [c for c in table.column_names if c not in SORT_KEYS]
    keyed = keyed.take(pc.sort_indices(keyed, [(k, "ascending") for k in keys]))  # NULLs sort last
    d = keyed["_day"].to_numpy()
    bounds = [0, *(np.flatnonzero(np.diff(d)) + 1).tolist(), len(d)]
    return keyed.drop_columns(["_day"]), bounds


def write(table: pa.Table, dest: str, sort=True, codec="zstd", level=9, delta_ts=True) -> None:
    """Write one month. The keyword switches exist so MEASUREMENTS.md can attribute each change; the loader
    always uses FINAL."""
    kw: dict = dict(compression=codec, compression_level=level if codec == "zstd" else None)
    if delta_ts:
        kw["use_dictionary"] = [c for c in table.column_names if c not in (PICKUP, DROPOFF)]
        kw["column_encoding"] = {PICKUP: "DELTA_BINARY_PACKED", DROPOFF: "DELTA_BINARY_PACKED"}
    tmp = dest + ".partial"
    if sort:
        table, bounds = day_groups(table)
        with pq.ParquetWriter(tmp, table.schema, **kw) as w:
            for a, b in zip(bounds[:-1], bounds[1:]):
                w.write_table(table.slice(a, b - a), row_group_size=b - a)
    else:  # pyarrow's default row groups, in the CSV's order (as the legacy store)
        pq.write_table(table, tmp, **kw)
    got = pq.ParquetFile(tmp).metadata.num_rows
    if got != table.num_rows:
        os.remove(tmp)
        raise SystemExit(f"{dest}: wrote {got} rows of {table.num_rows}")
    os.replace(tmp, dest)


def load(csv_path: str, out_dir: str, **opts) -> str:
    opts = {**FINAL, **opts}
    table = read_csv(csv_path)
    dest = os.path.join(out_dir, os.path.basename(csv_path)[: -len(".csv")] + ".parquet")
    write(table, dest, **opts)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="*", help="vendor CSVs to load (default: every CSV in the vendor's folder)")
    ap.add_argument("--out", default=OUT, help=f"the store's folder (default: {OUT})")
    args = ap.parse_args()
    paths = args.csv or sorted(glob.glob(os.path.join(SRC, "*.csv")))
    if not paths:
        sys.exit(f"no CSV in {SRC}")
    os.makedirs(args.out, exist_ok=True)
    for p in paths:
        print("wrote", load(p, args.out), flush=True)


if __name__ == "__main__":
    main()
