# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader, rewritten for OPS-431: one Parquet file a month, as before, but written so that a query
on a few days of pickups reads only those days, and every column is stored in its real type.

What it does to each of the meter vendor's monthly CSVs (the reasons and the measured gains are in NOTES.md):

  1. TYPES   — the CSV is read against an explicit schema, never inferred: the two times are parsed into TIMESTAMP
               (they were text), passenger_count and RatecodeID into whole numbers (they were doubles: 1.0), the codes
               and the zone ids into 16-bit integers. Every cast is a SAFE cast: a value that would change (a 1.5
               passenger, a zone id of 70000, an unparseable time) stops the load with an error, it is never rounded.
  2. LAYOUT  — rows are ordered by pickup DAY, and each day is written as its own row group, so every row group's
               min/max statistics on tpep_pickup_datetime name exactly one day and DuckDB skips the others. Inside a
               day the rows are ordered by (meter fields missing?, VendorID, payment_type, pickup time): runs of equal
               values compress better. Only the ORDER of rows changes; every row and every value is kept.
  3. ZSTD    — zstd level 3 instead of snappy.
  4. DELTA   — the two timestamp columns use DELTA_BINARY_PACKED instead of a dictionary.

A file is written under a temporary name and renamed when complete, so a failed run never leaves a half file under a
month's name. Run it with the project's Python:

    python load.py                       # every CSV in the vendor folder -> ./store/
    python load.py --only 2025-03        # one month (the monthly run when the vendor's file lands)
    python load.py --src DIR --out DIR
"""
import argparse
import glob
import os
import sys
import time

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

PICKUP = "tpep_pickup_datetime"
DROPOFF = "tpep_dropoff_datetime"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

# How each column is READ from the CSV (wide enough to hold anything the vendor may send) ...
READ_TYPES = {
    "VendorID": pa.int64(),
    PICKUP: pa.timestamp("s"),
    DROPOFF: pa.timestamp("s"),
    "passenger_count": pa.float64(),   # the vendor may write "1.0"; checked whole before the cast below
    "trip_distance": pa.float64(),
    "RatecodeID": pa.float64(),        # idem
    "store_and_fwd_flag": pa.string(),
    "PULocationID": pa.int64(),
    "DOLocationID": pa.int64(),
    "payment_type": pa.int64(),
    "fare_amount": pa.float64(),
    "extra": pa.float64(),
    "mta_tax": pa.float64(),
    "tip_amount": pa.float64(),
    "tolls_amount": pa.float64(),
    "improvement_surcharge": pa.float64(),
    "total_amount": pa.float64(),
    "congestion_surcharge": pa.float64(),
    "Airport_fee": pa.float64(),
    "cbd_congestion_fee": pa.float64(),
}
COLUMNS = list(READ_TYPES)

# ... and how it is STORED. Money and distance stay float64: the values analysts have today, bit for bit.
STORE_TYPES = dict(READ_TYPES)
STORE_TYPES.update({
    "VendorID": pa.int16(),
    "passenger_count": pa.int16(),
    "RatecodeID": pa.int16(),
    "PULocationID": pa.int16(),
    "DOLocationID": pa.int16(),
    "payment_type": pa.int16(),
})
SCHEMA = pa.schema([pa.field(c, STORE_TYPES[c]) for c in COLUMNS])

# The legacy loader read with pandas, which turns these strings into a missing value; so does this one.
NULL_STRINGS = ["", "#N/A", "#N/A N/A", "#NA", "-1.#IND", "-1.#QNAN", "-NaN", "-nan", "1.#IND", "1.#QNAN",
                "<NA>", "N/A", "NA", "NULL", "NaN", "None", "n/a", "nan", "null"]

# Within a day: the trips whose meter fields came missing together, then vendor, then payment type, then time.
SORT_NOTE = "pickup day, passenger_count IS NULL, VendorID, payment_type, tpep_pickup_datetime (stable)"

WRITE_OPTIONS = dict(
    compression="zstd",
    compression_level=3,
    use_dictionary=[c for c in COLUMNS if c not in (PICKUP, DROPOFF)],
    column_encoding={PICKUP: "DELTA_BINARY_PACKED", DROPOFF: "DELTA_BINARY_PACKED"},
    write_statistics=True,
)


def read_month(path):
    """The vendor's CSV as a table in the stored types. Raises if any value would change on the way."""
    with open(path, newline="") as f:
        header = f.readline().strip().split(",")
    if header != COLUMNS:   # a new, renamed or reordered column is a decision for a person, not for the loader
        raise ValueError(f"{path}: header {header} is not the expected {COLUMNS}")
    t = pacsv.read_csv(
        path,
        convert_options=pacsv.ConvertOptions(
            column_types=READ_TYPES,
            include_columns=COLUMNS,
            null_values=NULL_STRINGS,
            strings_can_be_null=True,
            timestamp_parsers=[TIME_FORMAT],
        ),
    )
    for c in ("passenger_count", "RatecodeID"):
        col = t[c]
        frac = pc.sum(pc.not_equal(col, pc.floor(col))).as_py() or 0
        nan = pc.sum(pc.is_nan(col)).as_py() or 0
        if frac or nan:
            raise ValueError(f"{path}: {c} holds {frac} non-whole and {nan} NaN values; it cannot be stored whole")
    return t.cast(SCHEMA, safe=True)   # safe: an out-of-range or fractional value raises, it is never changed


def order_by_day(t):
    """The table in the store's row order, and the [start, end) of each pickup day's run of rows."""
    day = pc.floor_temporal(t[PICKUP], unit="day")
    keyed = t.append_column("_day", day).append_column("_missing", pc.is_null(t["passenger_count"]))
    idx = pc.sort_indices(keyed, sort_keys=[("_day", "ascending"), ("_missing", "ascending"),
                                            ("VendorID", "ascending"), ("payment_type", "ascending"),
                                            (PICKUP, "ascending")])
    t = t.take(idx)
    d = pc.take(day, idx).cast(pa.int64()).to_numpy()
    cuts = np.flatnonzero(np.diff(d)) + 1
    return t, list(zip(np.r_[0, cuts].tolist(), np.r_[cuts, len(d)].tolist()))


def write_month(t, days, dest, **options):
    """One row group per pickup day; written to a temporary name and renamed when whole."""
    tmp = dest + ".partial"
    with pq.ParquetWriter(tmp, SCHEMA, **(options or WRITE_OPTIONS)) as w:
        for start, end in days:
            w.write_table(t.slice(start, end - start), row_group_size=end - start)
    os.replace(tmp, dest)


def load(path, out):
    t0 = time.time()
    t = read_month(path)
    t, days = order_by_day(t)
    dest = os.path.join(out, os.path.basename(path).replace(".csv", ".parquet"))
    write_month(t, days, dest)
    print(f"wrote {os.path.basename(dest)}: {t.num_rows:,} rows, {len(days)} row groups (days), "
          f"{os.path.getsize(dest):,} bytes, {time.time() - t0:.1f} s", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", nargs="*", help="months to load, as YYYY-MM (default: every CSV in --src)")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(a.src, "*.csv")))
    if a.only:
        paths = [p for p in paths if any(os.path.basename(p).endswith(m + ".csv") for m in a.only)]
        missing = [m for m in a.only if not any(os.path.basename(p).endswith(m + ".csv") for p in paths)]
        if missing:
            sys.exit(f"no CSV for {missing} in {a.src}")
    if not paths:
        sys.exit(f"no CSV in {a.src}")
    for p in paths:
        load(p, a.out)


if __name__ == "__main__":
    main()
