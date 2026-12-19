# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Bytes STORED per column, before and after, and which change bought them — measured on the whole year.

Each change is applied on top of the one before, in this order, and the year's twelve files are WRITTEN at every step
(with the loader's own functions) and their Parquet footers read: the bytes are each column chunk's
total_compressed_size summed over every row group of every month, plus each file's size.

  S0 legacy   the store as it is (read from its footers)
  S1 types    times parsed to TIMESTAMP, whole-number doubles to int16, codes/zones to int16; still CSV row order,
              snappy, pyarrow's default row groups (1,048,576 rows), dictionary on every column
  S2 layout   + rows ordered by pickup day (then missing-meter, VendorID, payment_type, time), one row group a day
  S3 zstd     + zstd level 3
  S4 delta    + DELTA_BINARY_PACKED on the two times = the new loader's store (checked against ./store)
  X1 option   (NOT applied) S4 with the drop-off stored as a trip duration in seconds instead of a timestamp

Writes storage.json and storage.md here. Intermediate files go to scratch/ and are deleted as soon as they are read.

    python measure_storage.py
"""
import glob
import json
import os

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

import load as L

HERE = os.path.dirname(os.path.abspath(__file__))
LEGACY = "/work/trial/legacy/store"
TMP = os.path.join(HERE, "scratch", "measure")
STEPS = ["S0 legacy", "S1 types", "S2 layout", "S3 zstd", "S4 delta"]


def footer_sizes(path):
    m = pq.ParquetFile(path).metadata
    d = {}
    for g in range(m.num_row_groups):
        rg = m.row_group(g)
        for i in range(rg.num_columns):
            c = rg.column(i)
            d[c.path_in_schema] = d.get(c.path_in_schema, 0) + c.total_compressed_size
    return d, os.path.getsize(path), m.num_row_groups


def add(acc, step, sizes, total, groups):
    a = acc.setdefault(step, {"columns": {}, "file_bytes": 0, "row_groups": 0})
    for k, v in sizes.items():
        a["columns"][k] = a["columns"].get(k, 0) + v
    a["file_bytes"] += total
    a["row_groups"] += groups


def main():
    os.makedirs(TMP, exist_ok=True)
    acc = {}
    snappy_all_dict = dict(compression="snappy", use_dictionary=True, write_statistics=True)
    zstd_all_dict = dict(compression="zstd", compression_level=3, use_dictionary=True, write_statistics=True)
    for csv in sorted(glob.glob(os.path.join(L.SRC, "*.csv"))):
        name = os.path.basename(csv).replace(".csv", ".parquet")
        add(acc, "S0 legacy", *footer_sizes(os.path.join(LEGACY, name)))
        t = L.read_month(csv)

        p = os.path.join(TMP, name)
        pq.write_table(t, p, **snappy_all_dict)                    # S1: pyarrow's default row groups
        add(acc, "S1 types", *footer_sizes(p)); os.remove(p)

        s, days = L.order_by_day(t)
        del t
        L.write_month(s, days, p, **snappy_all_dict)
        add(acc, "S2 layout", *footer_sizes(p)); os.remove(p)
        L.write_month(s, days, p, **zstd_all_dict)
        add(acc, "S3 zstd", *footer_sizes(p)); os.remove(p)
        L.write_month(s, days, p)                                  # the loader's own options
        add(acc, "S4 delta", *footer_sizes(p))
        mine = footer_sizes(os.path.join(HERE, "store", name))
        assert mine[0] == footer_sizes(p)[0], f"{name}: S4 is not what the loader wrote to ./store"
        os.remove(p)

        # X1 (not applied): drop-off as whole seconds after pickup
        secs = pc.subtract(s[L.DROPOFF].cast(pa.int64()), s[L.PICKUP].cast(pa.int64())).cast(pa.int32())
        x = s.set_column(s.schema.get_field_index(L.DROPOFF), "trip_seconds", secs)
        opts = dict(L.WRITE_OPTIONS)
        opts["use_dictionary"] = [c for c in x.column_names if c != L.PICKUP]
        opts["column_encoding"] = {L.PICKUP: "DELTA_BINARY_PACKED"}
        with pq.ParquetWriter(p, x.schema, **opts) as w:
            for a, b in days:
                w.write_table(x.slice(a, b - a), row_group_size=b - a)
        add(acc, "X1 dropoff as seconds (option)", *footer_sizes(p)); os.remove(p)
        print("measured", name, flush=True)

    json.dump(acc, open(os.path.join(HERE, "storage.json"), "w"), indent=1)
    write_md(acc)


def mb(n):
    return f"{n / 1e6:,.1f}"


def write_md(acc):
    cols = L.COLUMNS
    lines = ["# Bytes stored, whole year 2025 (12 files, 48,722,602 rows) — measured from the Parquet footers", "",
             "MB = 10^6 bytes. Each step is applied on top of the previous one; a column's 'bought by' is the step "
             "that saved it the most.", "",
             "| column | " + " | ".join(STEPS) + " | after/before | bought by (MB saved) |",
             "|---|" + "---:|" * len(STEPS) + "---:|---|"]
    tot = {s: 0 for s in STEPS}
    for c in cols:
        v = [acc[s]["columns"][c] for s in STEPS]
        for s, x in zip(STEPS, v):
            tot[s] += x
        saves = {STEPS[i]: v[i - 1] - v[i] for i in range(1, len(STEPS))}
        parts = ", ".join(f"{k.split()[1]} {mb(d)}" for k, d in sorted(saves.items(), key=lambda kv: -kv[1]) if abs(d) >= 5e4)
        lines.append(f"| {c} | " + " | ".join(mb(x) for x in v) + f" | {v[-1] / v[0]:.2f} | {parts} |")
    lines.append("| **all columns** | " + " | ".join(f"**{mb(tot[s])}**" for s in STEPS) +
                 f" | **{tot[STEPS[-1]] / tot[STEPS[0]]:.2f}** | |")
    lines.append("| files on disk | " + " | ".join(mb(acc[s]["file_bytes"]) for s in STEPS) +
                 f" | {acc[STEPS[-1]]['file_bytes'] / acc[STEPS[0]]['file_bytes']:.2f} | |")
    lines.append("| row groups | " + " | ".join(str(acc[s]["row_groups"]) for s in STEPS) + " | | |")
    x = acc["X1 dropoff as seconds (option)"]
    lines += ["", "Option NOT applied (X1): the drop-off stored as `trip_seconds` (int32) and derived in a view: "
              f"that column {mb(acc['S4 delta']['columns'][L.DROPOFF])} -> {mb(x['columns']['trip_seconds'])} MB, "
              f"files {mb(acc['S4 delta']['file_bytes'])} -> {mb(x['file_bytes'])} MB."]
    open(os.path.join(HERE, "storage.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
