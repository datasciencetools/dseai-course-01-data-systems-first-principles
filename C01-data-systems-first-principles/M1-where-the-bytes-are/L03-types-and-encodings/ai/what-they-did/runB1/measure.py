# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Measure what each change buys: bytes stored per column, and bytes DuckDB actually reads per question.

    python measure.py            # writes MEASUREMENTS.md and measurements.json next to this file

The changes are applied one at a time, cumulatively, in this order, by load.py's own write() (one code path):
    S0 legacy   the store as it is (read-only, measured in place)
    S1 types    stated types; otherwise as before (snappy, pyarrow's default ~1M-row groups, the CSV's row order)
    S2 layout   + rows sorted by pickup day (then vendor, payment type, pickup), one row group per pickup day
    S3 codec    + zstd level 9 instead of snappy
    S4 encoding + DELTA_BINARY_PACKED for the two timestamps  (= the new store, ./store, measured in place)
S1-S3 are written to ./steps/<name>/, measured, and deleted.

"Stored" is each column chunk's compressed size from the files' own footers, summed over the year (exact bytes on
disk; the remainder of each file is its footer). "Read" is the bytes the DuckDB process read from the files while
running the query (/proc/self/io rchar, a fresh process per query, DuckDB's file cache off), and, per column, the
compressed bytes of the column chunks in the row groups DuckDB cannot skip from the footer's min/max.
"""
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys

import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import load  # noqa: E402

PY = sys.executable
LEGACY = os.path.normpath(os.path.join(HERE, "..", "legacy", "store"))
FINAL = os.path.join(HERE, "store")
STEPS = [
    ("S0 legacy", None, None),
    ("S1 types", "s1", dict(sort=False, codec="snappy", delta_ts=False)),
    ("S2 layout", "s2", dict(sort=True, codec="snappy", delta_ts=False)),
    ("S3 codec", "s3", dict(sort=True, codec="zstd", level=9, delta_ts=False)),
    ("S4 encoding", None, None),
]
CHANGE = {"S1 types": "stated types", "S2 layout": "sort + a row group per pickup day",
          "S3 codec": "zstd(9) instead of snappy", "S4 encoding": "delta encoding of the timestamps"}

P = "tpep_pickup_datetime"
QUERIES = {
    "day": (f"SELECT count(*), sum(fare_amount), sum(tip_amount) FROM S "
            f"WHERE {P} >= '2025-03-14' AND {P} < '2025-03-15'", ("2025-03-14", "2025-03-15")),
    "day, column cast": (f"SELECT count(*), sum(fare_amount), sum(tip_amount) FROM S "
                         f"WHERE CAST({P} AS TIMESTAMP) >= TIMESTAMP '2025-03-14' "
                         f"AND CAST({P} AS TIMESTAMP) < TIMESTAMP '2025-03-15'", None),
    "day, cast to date": (f"SELECT count(*), sum(fare_amount), sum(tip_amount) FROM S "
                          f"WHERE CAST({P} AS TIMESTAMP)::DATE = DATE '2025-03-14'", None),
    "week": (f"SELECT PULocationID, count(*), avg(trip_distance) FROM S "
             f"WHERE {P} >= '2025-06-02' AND {P} < '2025-06-09' GROUP BY 1 ORDER BY 1", ("2025-06-02", "2025-06-09")),
    "month": (f"SELECT payment_type, count(*), sum(total_amount) FROM S "
              f"WHERE {P} >= '2025-10-01' AND {P} < '2025-11-01' GROUP BY 1 ORDER BY 1", ("2025-10-01", "2025-11-01")),
    "year": ("SELECT payment_type, count(*), sum(total_amount) FROM S GROUP BY 1 ORDER BY 1", None),
    "year, exact sum": ("SELECT payment_type, count(*), sum(total_amount::DECIMAL(18, 2)) FROM S GROUP BY 1 ORDER BY 1",
                        None),
}
QCOLS = {"day": [P, "fare_amount", "tip_amount"], "week": [P, "PULocationID", "trip_distance"],
         "month": [P, "payment_type", "total_amount"]}

CHILD = r"""
import duckdb, json, sys, time
def rchar():
    return int(dict(l.split(': ') for l in open('/proc/self/io').read().splitlines())['rchar'])
store, sql = sys.argv[1], sys.argv[2]
con = duckdb.connect()
con.execute("SET threads=4; SET memory_limit='2GB'; SET enable_progress_bar=false; SET enable_external_file_cache=false")
sql = sql.replace(' S ', " read_parquet('" + store + "/*.parquet') ", 1)
a = rchar(); t = time.perf_counter()
rows = con.sql(sql).fetchall()
t = time.perf_counter() - t; b = rchar()
print(json.dumps({"bytes": b - a, "s": t, "rows": [list(r) for r in rows]}, default=str))
"""


def stored(store):
    cols, files, rgs = {}, 0, 0
    for f in sorted(glob.glob(os.path.join(store, "*.parquet"))):
        m = pq.ParquetFile(f).metadata
        files += os.path.getsize(f)
        rgs += m.num_row_groups
        for g in range(m.num_row_groups):
            rg = m.row_group(g)
            for i in range(rg.num_columns):
                c = rg.column(i)
                cols[c.path_in_schema] = cols.get(c.path_in_schema, 0) + c.total_compressed_size
    cols["(footers and headers)"] = files - sum(cols.values())
    return cols, files, rgs


def chunks_read(store, cols, lo, hi):
    """Compressed bytes of each named column in the row groups whose pickup min/max overlaps [lo, hi)."""
    out = {c: 0 for c in cols}
    kept = total = 0
    for f in sorted(glob.glob(os.path.join(store, "*.parquet"))):
        m = pq.ParquetFile(f).metadata
        names = [m.schema.column(i).name for i in range(m.num_columns)]
        for g in range(m.num_row_groups):
            rg = m.row_group(g)
            s = rg.column(names.index(P)).statistics
            mn, mx = str(s.min), str(s.max)  # text in the legacy store, a datetime in the new one: both sort as text
            total += 1
            if mx < lo or mn >= hi:
                continue
            kept += 1
            for c in cols:
                out[c] += rg.column(names.index(c)).total_compressed_size
    return out, kept, total


def run_query(store, sql, n=3):
    runs = []
    for _ in range(n):
        r = subprocess.run([PY, "-c", CHILD, store, sql], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit(r.stderr)
        runs.append(json.loads(r.stdout))
    return {"bytes": statistics.median(x["bytes"] for x in runs), "s": statistics.median(x["s"] for x in runs),
            "rows": runs[0]["rows"]}


def measure(store):
    cols, size, rgs = stored(store)
    q = {}
    for name, (sql, rng) in QUERIES.items():
        q[name] = run_query(store, sql)
        if rng:
            per, kept, total = chunks_read(store, QCOLS[name], *rng)
            q[name].update(per_column=per, row_groups=f"{kept} of {total}")
        print(f"   {name:<20} {q[name]['bytes'] / 1e6:9.1f} MB read  {q[name]['s']:.3f} s", flush=True)
    return {"stored": cols, "size": size, "row_groups": rgs, "queries": q}


def main():
    csvs = sorted(glob.glob(os.path.join(load.SRC, "*.csv")))
    res = {}
    for label, sub, opts in STEPS:
        print(label, flush=True)
        if label == "S0 legacy":
            res[label] = measure(LEGACY)
        elif label == "S4 encoding":
            res[label] = measure(FINAL)
        else:
            d = os.path.join(HERE, "steps", sub)
            os.makedirs(d, exist_ok=True)
            for c in csvs:
                load.load(c, d, **opts)
            res[label] = measure(d)
            shutil.rmtree(d)
    shutil.rmtree(os.path.join(HERE, "steps"), ignore_errors=True)
    json.dump(res, open(os.path.join(HERE, "measurements.json"), "w"), indent=1, default=str)
    report(res)


def mb(b):
    return f"{b / 1e6:,.1f}"


def report(res):
    labels = [s[0] for s in STEPS]
    first, last = res[labels[0]], res[labels[-1]]
    L = ["# OPS-431 — measurements", "",
         "Produced by `measure.py` (see its docstring for the method). MB = 10^6 bytes. Every figure is read from "
         "the files or from the running process, none is estimated.", ""]
    L += ["## The whole store", "", "| | " + " | ".join(labels) + " |", "|---|" + "---:|" * len(labels)]
    L.append("| bytes stored (MB) | " + " | ".join(mb(res[k]["size"]) for k in labels) + " |")
    L.append("| row groups | " + " | ".join(str(res[k]["row_groups"]) for k in labels) + " |")
    L += ["", "## Bytes stored, per column (MB, the year)", "",
          "Cumulative: each column shows the store after each change; the last two columns say what changed it.", "",
          "| column | " + " | ".join(labels) + " | saved | bought by (MB saved per change) |",
          "|---|" + "---:|" * len(labels) + "---:|---|"]
    for col in first["stored"]:
        v = [res[k]["stored"].get(col, 0) for k in labels]
        parts = []
        for i in range(1, len(labels)):
            d = v[i - 1] - v[i]
            if abs(d) >= 0.05e6:
                parts.append(f"{CHANGE[labels[i]]} {'+' if d > 0 else '−'}{mb(abs(d))}")
        L.append(f"| {col} | " + " | ".join(mb(x) for x in v) + f" | {100 * (v[0] - v[-1]) / v[0]:.0f}% | "
                 + "; ".join(parts) + " |")
    L += ["", "(+ = saved by that change, − = that change cost bytes in that column.)", ""]
    L += ["## Bytes read per question (DuckDB, the whole year's store)", "",
          "Median of three runs, each a fresh DuckDB process; 4 threads. The query text is the same on both stores.",
          ""]
    L += ["| question | " + " | ".join(labels) + " | legacy → new |", "|---|" + "---:|" * len(labels) + "---:|"]
    for q in QUERIES:
        v = [res[k]["queries"][q]["bytes"] for k in labels]
        L.append(f"| {q} (MB) | " + " | ".join(mb(x) for x in v) + f" | ÷{v[0] / max(v[-1], 1):.0f} |")
        t = [res[k]["queries"][q]["s"] for k in labels]
        L.append(f"| {q} (s) | " + " | ".join(f"{x:.3f}" for x in t) + f" | ÷{t[0] / t[-1]:.1f} |")
    L += ["", "### Per column, for the filtered questions", "",
          "Compressed bytes of the column chunks in the row groups whose pickup min/max can match the filter.", ""]
    for q in QCOLS:
        L += [f"**{q}** — `{QUERIES[q][0]}`", "",
              "| column | " + " | ".join(labels) + " |", "|---|" + "---:|" * len(labels)]
        L.append("| row groups that must be read | " + " | ".join(res[k]["queries"][q]["row_groups"] for k in labels) + " |")
        for c in QCOLS[q]:
            L.append(f"| {c} (MB) | " + " | ".join(mb(res[k]["queries"][q]["per_column"][c]) for k in labels) + " |")
        L.append("")
    L += ["## Same answers", "",
          "Integers and exact (DECIMAL) sums must be equal; a float sum may differ in its last digits, because "
          "DuckDB adds floats in whatever order its threads finish (the legacy store alone does that from one run to "
          "the next), so floats are compared by their largest relative difference.", ""]
    for q in QUERIES:
        rows = [res[k]["queries"][q]["rows"] for k in labels]
        exact, rel = True, 0.0
        for other in rows[1:]:
            if len(other) != len(rows[0]):
                exact = False
                continue
            for r0, r1 in zip(rows[0], other):
                for a, b in zip(r0, r1):
                    if isinstance(a, float) or isinstance(b, float):
                        rel = max(rel, abs(a - b) / max(abs(a), abs(b), 1e-300))
                    elif a != b:
                        exact = False
        L.append(f"- {q}: " + ("integers and exact sums IDENTICAL on every step" if exact else "**DIFFERENT**")
                 + (f"; floats within a relative {rel:.1e}" if rel else ""))
    open(os.path.join(HERE, "MEASUREMENTS.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        report(json.load(open(os.path.join(HERE, "measurements.json"))))
    else:
        main()
