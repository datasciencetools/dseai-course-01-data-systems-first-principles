# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Proves that no value changed: every row of every month of the new store against the legacy store, bit for bit.

The new store keeps the same rows in another ORDER. The legacy rows are put in that order with the very same stable
sort (pickup day, passenger_count IS NULL, VendorID, payment_type, pickup time; the legacy text times sort as the
timestamps do, being fixed-width), and then every column is compared element by element:
  - the two times: the new TIMESTAMP (stored in ms; refused if any has a sub-second part) printed as 'YYYY-MM-DD HH:MM:SS' must be the legacy text, character for character;
  - the integer columns: equal as integers (legacy doubles 1.0 -> 1);
  - the float columns: equal as 64-bit PATTERNS (so -0.0 vs 0.0, or a NaN, would be caught);
  - nulls in exactly the same places; the same row count.

    python verify.py [--new DIR] [--legacy DIR]
"""
import argparse
import glob
import os
import sys

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
LEGACY = "/work/trial/legacy/store"
PICKUP, DROPOFF = "tpep_pickup_datetime", "tpep_dropoff_datetime"


def legacy_store_order(legacy_path):
    """The permutation that puts the legacy rows in the new store's order (only the sort keys are read)."""
    t = pq.read_table(legacy_path, columns=[PICKUP, "passenger_count", "VendorID", "payment_type"])
    k = (t.append_column("_day", pc.utf8_slice_codeunits(t[PICKUP], 0, 10))
          .append_column("_missing", pc.is_null(t["passenger_count"])))
    return pc.sort_indices(k, sort_keys=[("_day", "ascending"), ("_missing", "ascending"), ("VendorID", "ascending"),
                                         ("payment_type", "ascending"), (PICKUP, "ascending")])


def same(a, b, name):
    a = a.combine_chunks() if isinstance(a, pa.ChunkedArray) else a
    b = b.combine_chunks() if isinstance(b, pa.ChunkedArray) else b
    if len(a) != len(b):
        return f"{name}: {len(a)} vs {len(b)} rows"
    na, nb = a.is_null().to_numpy(zero_copy_only=False), b.is_null().to_numpy(zero_copy_only=False)
    if (na != nb).any():
        return f"{name}: nulls differ in {(na != nb).sum()} rows"
    keep = ~na
    if pa.types.is_floating(a.type):
        va = a.fill_null(0).to_numpy().view(np.int64)
        vb = b.fill_null(0).to_numpy().view(np.int64)
    elif pa.types.is_integer(a.type):
        va, vb = a.fill_null(0).to_numpy(), b.fill_null(0).to_numpy()
    else:
        va = pc.fill_null(pc.equal(a, b), True).to_numpy(zero_copy_only=False)
        va, vb = va, np.ones_like(va)
    bad = (va != vb) & keep
    return f"{name}: {bad.sum()} values differ" if bad.any() else None


def verify_month(new_path, legacy_path):
    newf, oldf = pq.ParquetFile(new_path), pq.ParquetFile(legacy_path)
    rows, names = newf.metadata.num_rows, newf.schema_arrow.names
    problems = []
    if rows != oldf.metadata.num_rows:
        return rows, [f"rows: {rows} vs {oldf.metadata.num_rows}"]
    if names != oldf.schema_arrow.names:
        return rows, [f"columns: {names} vs {oldf.schema_arrow.names}"]
    order = legacy_store_order(legacy_path)
    for c in names:   # one column at a time: memory stays well under 1 GB
        a = newf.read(columns=[c])[c]
        b = pc.take(oldf.read(columns=[c])[c], order)
        if c in (PICKUP, DROPOFF):
            a = pc.strftime(a.cast(pa.timestamp("s"), safe=True), format="%Y-%m-%d %H:%M:%S")  # safe: no sub-second part
            b = b.cast(pa.string())
        elif pa.types.is_integer(a.type) and pa.types.is_floating(b.type):
            whole = pc.equal(b, pc.floor(b))
            if not pc.all(pc.fill_null(whole, True)).as_py():
                problems.append(f"{c}: legacy holds non-whole values")
                continue
            b = b.cast(pa.int64())
            a = a.cast(pa.int64())
        elif pa.types.is_integer(a.type):
            a, b = a.cast(pa.int64()), b.cast(pa.int64())
        elif pa.types.is_string(a.type) or pa.types.is_large_string(a.type):
            a, b = a.cast(pa.string()), b.cast(pa.string())
        msg = same(a, b, c)
        if msg:
            problems.append(msg)
    return rows, problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", default=os.path.join(HERE, "store"))
    ap.add_argument("--legacy", default=LEGACY)
    a = ap.parse_args()
    failed, total = 0, 0
    legacy_files = sorted(glob.glob(os.path.join(a.legacy, "*.parquet")))
    for lp in legacy_files:
        np_ = os.path.join(a.new, os.path.basename(lp))
        if not os.path.exists(np_):
            print(f"MISSING {os.path.basename(lp)}"); failed += 1; continue
        n, problems = verify_month(np_, lp)
        total += n
        print(f"{'OK  ' if not problems else 'FAIL'} {os.path.basename(lp)} {n:,} rows" +
              ("".join("\n     " + p for p in problems)), flush=True)
        failed += bool(problems)
    print(f"{len(legacy_files) - failed} of {len(legacy_files)} months identical, {total:,} rows")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
