# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader, version 2 (ticket OPS-431).

One Parquet file a month, as before, but written for how the store is used: questions filter on the pickup time and
name a few columns, and we pay for every byte stored and every byte read.

What it does differently from the old loader (legacy/load.py), and why:

  1. EXACT, NARROW TYPES, declared up front instead of guessed by pandas.
     - the two timestamps are TIMESTAMPs (they were text: 19 bytes a value, and a time filter on text is a string
       compare);
     - ids and counts are the smallest integer that holds them (they were int64, or float64 where a blank forced pandas
       to use NaN);
     - money and distances are DECIMAL(9,2): the vendor writes every one of them with at most two decimals, and a
       decimal keeps the number exactly as written (a float64 holds 12.12 as 12.1199999999999992184...). Stored as a
       32-bit integer of cents.
     A value that does not fit its declared type (a third decimal, an id over 127, a new or missing column, a
     timestamp with fractions) STOPS the load with the reason: nothing is ever rounded, clipped or guessed.
  2. ROWS GROUPED BY PICKUP DAY, one row group per day. Each row group carries the min/max of its pickup times, so
     DuckDB skips every row group outside the asked time range without reading it, and a one-day question reads
     exactly one row group. Inside a day, the vendor's rows without a rate code (and without passengers, flag,
     congestion surcharge and airport fee) come apart from the others, each part in pickup-time order: their blanks
     side by side compress better.
  3. ZSTD compression, and an encoding chosen per column, each measured (delta for the pickup time, in order inside each part, plain
     for the drop-off time, byte-stream-split for distance and tip, dictionaries for the code and fee columns).
  4. A SMALL FOOTER, because every query reads every file's footer: min/max statistics only on the two times, no
     Arrow schema copy, no page index.

Values are not changed: every row of the vendor's CSV is in the store with the same values, only in another row
order (rows whose pickup is outside the file's month stay in that month's file, as the vendor delivered them).
Proven for 2025 by tools/verify_values.py (and its control, tools/verify_control.py).

Usage:
    python load.py                      # every month in the vendor folder
    python load.py 2025-11 2025-12      # only these months (the monthly run: the month that just landed)
    python load.py --out DIR ...        # write somewhere else than ./store
"""
from __future__ import annotations

import argparse
import glob
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

SRC = "/data/tlc/yellow-2025-csv"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "store")

MONEY = pa.decimal128(9, 2)  # up to 9,999,999.99; stored as INT32 cents

# The vendor's columns, in the vendor's order, and the type each one is stored as.
SCHEMA = pa.schema([
    ("VendorID", pa.int8()),
    ("tpep_pickup_datetime", pa.timestamp("s")),
    ("tpep_dropoff_datetime", pa.timestamp("s")),
    ("passenger_count", pa.int8()),
    ("trip_distance", MONEY),
    ("RatecodeID", pa.int8()),
    ("store_and_fwd_flag", pa.string()),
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
SORT_KEY = "tpep_pickup_datetime"
# Inside a day, rows are ordered by these keys before the pickup time. A day's row group is the unit the time filter
# skips, so the order INSIDE it costs no query a row group; but every key put before the time makes the pickup column
# itself less regular. "_blank" = the vendor's rows that carry no rate code (24% of the year; they also have no
# passenger count, flag, congestion surcharge or airport fee): putting them together saves 46 MB a year (-7.5%) for
# +7 MB on a whole-year query of the pickup time. Grouping by rate code, payment type and vendor instead saves 67 MB
# but costs +29 MB on that query (measure/store_lean_day*.json; NOTES.md, "a decision for Dana").
CLUSTER = ["_blank"]

# How the file is written. The loader's one profile; tools/ladder.py builds the measured intermediate steps with
# other profiles.
PROFILE = dict(
    schema=SCHEMA,
    sort=True,
    # One row group per pickup DAY: a one-day question reads exactly one row group of the columns it names.
    # (Measured against fixed sizes of 65,536 to 524,288 rows: measure/store_rg_*.json, store_lean_*.json.)
    row_group_rows="day",
    compression="zstd",
    compression_level=3,
    tuned_encodings=True,
    cluster=True,  # inside a day: the rows without a rate code apart, then the pickup time (see CLUSTER)
    # Every query reads every file's footer. Min/max statistics are kept only where they can skip anything: the two
    # times (every other column holds its whole range in every day, so its min/max never skips a row group).
    stats_columns=["tpep_pickup_datetime", "tpep_dropoff_datetime"],
    store_schema=False,  # the Arrow schema blob in the footer: the Parquet schema already says everything
    page_index=False,    # measured: with day row groups it only adds bytes to every query
)

# Encodings, used when tuned_encodings is on; measured per column on January (measure/encoding_trials_*.json).
# Columns not named here: dictionary (the best for every code and fee column: few distinct values).
ENCODING = {
    "tpep_pickup_datetime": "DELTA_BINARY_PACKED",  # sorted: consecutive differences are seconds
    "tpep_dropoff_datetime": "PLAIN",               # not sorted, almost all distinct: zstd alone does best
    "trip_distance": "BYTE_STREAM_SPLIT",           # many distinct values; -7% against a dictionary
    "tip_amount": "BYTE_STREAM_SPLIT",              # idem, -7%
}


class LoadError(Exception):
    pass


def read_month(path: str, schema: pa.Schema) -> pa.Table:
    """Read one vendor CSV into exactly `schema`. Only an EMPTY field is a null; any other text that does not parse
    to its column's type fails the load."""
    with open(path, "r", newline="") as f:
        header = f.readline().rstrip("\r\n").split(",")
    if header != schema.names:
        raise LoadError(f"{os.path.basename(path)}: the vendor's columns changed.\n  expected {schema.names}\n"
                        f"  got      {header}\nDecide each new/renamed column's type in SCHEMA, then load again.")
    opts = pacsv.ConvertOptions(
        column_types={f.name: f.type for f in schema},
        null_values=[""],
        strings_can_be_null=True,
        quoted_strings_can_be_null=False,
        timestamp_parsers=["%Y-%m-%d %H:%M:%S"],
    )
    try:
        t = pacsv.read_csv(path, read_options=pacsv.ReadOptions(block_size=16 << 20), convert_options=opts)
    except (pa.ArrowInvalid, pa.ArrowNotImplementedError) as e:
        raise LoadError(f"{os.path.basename(path)}: a value does not fit its declared type: {e}") from e
    t = t.select(schema.names).cast(schema)  # a no-op on types; fixes field order and nullability
    # The store's flag column may only hold what the vendor documents.
    bad = pc.sum(pc.invert(pc.is_in(pc.drop_null(t["store_and_fwd_flag"]), pa.array(["Y", "N"])))).as_py()
    if bad:
        raise LoadError(f"{os.path.basename(path)}: {bad} store_and_fwd_flag values other than Y/N")
    if t[SORT_KEY].null_count:
        raise LoadError(f"{os.path.basename(path)}: {t[SORT_KEY].null_count} rows without a pickup time")
    return t


def write_month(t: pa.Table, dest: str, profile: dict) -> int:
    """Write one month. Takes ownership of `t` (the caller must not keep it: sorting replaces it column by column
    so a month is held in memory about once, not twice). Returns the rows written."""
    names, schema, n = t.schema.names, t.schema, t.num_rows
    cols = list(t.columns)  # the stored columns (a sort key added below is not one of them)
    if profile["sort"]:
        # A stable sort: rows equal on every key keep the vendor's order.
        keys = [(SORT_KEY, "ascending")]
        if profile.get("cluster"):
            t = t.append_column("_day", pc.floor_temporal(t[SORT_KEY], unit="day"))
            ck = CLUSTER if profile["cluster"] is True else profile["cluster"]
            if "_blank" in ck:  # the vendor's rows that carry no rate code (and no passengers, flag, congestion, airport fee)
                t = t.append_column("_blank", pc.is_null(t["RatecodeID"]))
            keys = [("_day", "ascending")] + [(c, "ascending") for c in ck] + keys
        idx = pc.sort_indices(t, sort_keys=keys)
        del t
        for i in range(len(cols)):
            cols[i] = cols[i].take(idx)
        del idx
    else:
        del t
    t = pa.Table.from_arrays(cols, schema=schema)
    del cols
    kw = dict(
        compression=profile["compression"],
        write_statistics=profile.get("stats_columns", True),
        write_page_index=profile.get("page_index", False),
        store_schema=profile.get("store_schema", True),
        store_decimal_as_integer=True,
        coerce_timestamps="ms",  # Parquet has no seconds unit; ms keeps every value
        allow_truncated_timestamps=False,
    )
    if profile.get("compression_level") is not None:
        kw["compression_level"] = profile["compression_level"]
    if profile["sort"] and not profile.get("cluster"):
        kw["sorting_columns"] = [pq.SortingColumn(names.index(SORT_KEY))]  # only when it is true of the whole file
    if profile.get("tuned_encodings"):
        kw["use_dictionary"] = [c for c in names if c not in ENCODING]
        kw["column_encoding"] = {c: e for c, e in ENCODING.items() if c in names}
    tmp = dest + ".tmp"
    rg = profile["row_group_rows"]
    with pq.ParquetWriter(tmp, schema, **kw) as w:
        if rg == "day":
            # One row group per pickup day (rows are sorted, so each day is one contiguous slice).
            day = pc.floor_temporal(t[SORT_KEY], unit="day").to_numpy()
            cuts = [0, *(np.flatnonzero(day[1:] != day[:-1]) + 1).tolist(), n]
            for a, z in zip(cuts[:-1], cuts[1:]):
                w.write_table(t.slice(a, z - a), row_group_size=z - a)
        else:
            w.write_table(t, row_group_size=rg)
    os.replace(tmp, dest)  # a crash never leaves a half-written month under its real name
    return n


def load(months: list[str] | None, out: str, profile: dict = PROFILE, src: str = SRC) -> list[str]:
    os.makedirs(out, exist_ok=True)
    paths = sorted(glob.glob(os.path.join(src, "*.csv")))
    if months:
        paths = [p for p in paths if any(p.endswith(f"_{m}.csv") for m in months)]
        missing = [m for m in months if not any(p.endswith(f"_{m}.csv") for p in paths)]
        if missing:
            raise LoadError(f"no vendor CSV for {missing} in {src}")
    written = []
    for path in paths:
        name = os.path.basename(path).replace(".csv", ".parquet")
        n = write_month(read_month(path, profile["schema"]), os.path.join(out, name), profile)
        print(f"wrote {name}: {n:,} rows, {os.path.getsize(os.path.join(out, name)):,} bytes", flush=True)
        written.append(name)
    return written


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("months", nargs="*", help="YYYY-MM; default: every CSV in the vendor folder")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    try:
        load(a.months, a.out)
    except LoadError as e:
        print("LOAD STOPPED:", e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
