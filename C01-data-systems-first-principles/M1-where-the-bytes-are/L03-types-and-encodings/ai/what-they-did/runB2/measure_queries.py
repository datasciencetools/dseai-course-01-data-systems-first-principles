# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Bytes READ and time taken by DuckDB queries, on the legacy store and the new one — measured, not estimated.

Every query runs in a FRESH Python process with a fresh DuckDB connection (4 threads, 3 GB limit), so nothing is
cached inside DuckDB between queries. Bytes read = the growth of that process's `rchar` in /proc/self/io across the
query's execution: every byte DuckDB pulled from the Parquet files through read()/pread(), whether the OS had them
cached or not (it is the bytes a pay-per-byte-scanned engine or an object store would bill). Time = the median wall
time of 3 runs (warm OS cache: CPU, not disk, is measured).

The SAME SQL text runs on both stores: the date literals compare as text against the legacy VARCHAR times and as
timestamps against the new TIMESTAMP ones. Each pair of answers is compared type-neutrally (a time as its text, a
number as a float, the rows sorted): "same answer" means the same rows and values.

    python measure_queries.py          -> queries.json, queries.md
"""
import json
import os
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STORES = {
    "legacy": "/work/trial/legacy/store/*.parquet",
    "new": os.path.join(HERE, "store", "*.parquet"),
}
P = "tpep_pickup_datetime"
DAY = f"{P} >= '2025-03-05' AND {P} < '2025-03-06'"
WEEK = f"{P} >= '2025-03-03' AND {P} < '2025-03-10'"
MONTH = f"{P} >= '2025-03-01' AND {P} < '2025-04-01'"
COLUMNS = ["VendorID", "tpep_pickup_datetime", "tpep_dropoff_datetime", "passenger_count", "trip_distance",
           "RatecodeID", "store_and_fwd_flag", "PULocationID", "DOLocationID", "payment_type", "fare_amount", "extra",
           "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge", "total_amount", "congestion_surcharge",
           "Airport_fee", "cbd_congestion_fee"]

TYPICAL = {
    "one day, 3 columns": f"SELECT count(*), round(sum(total_amount), 2), round(avg(trip_distance), 6) FROM T WHERE {DAY}",
    "one week, 3 columns": f"SELECT count(*), round(sum(total_amount), 2), round(avg(trip_distance), 6) FROM T WHERE {WEEK}",
    "one month, 3 columns": f"SELECT count(*), round(sum(total_amount), 2), round(avg(trip_distance), 6) FROM T WHERE {MONTH}",
    "whole year, 3 columns": "SELECT count(*), round(sum(total_amount), 2), round(avg(trip_distance), 6) FROM T",
    "one day, by hour": f"SELECT hour({P}::TIMESTAMP) h, count(*), round(sum(fare_amount), 2) FROM T WHERE {DAY} GROUP BY 1 ORDER BY 1",
    "one day, all columns": f"SELECT * FROM T WHERE {DAY}",
}

CHILD = r"""
import duckdb, json, sys, time, hashlib
glob, sql = sys.argv[1], sys.argv[2]
def rchar():
    for line in open('/proc/self/io'):
        if line.startswith('rchar:'):
            return int(line.split()[1])
con = duckdb.connect()
con.execute("SET threads=4; SET memory_limit='3GB'")
con.execute(f"CREATE VIEW T AS SELECT * FROM read_parquet('{glob}')")
r0, t0 = rchar(), time.perf_counter()
rows = con.execute(sql).fetchall()
t1, r1 = time.perf_counter(), rchar()
import datetime
def norm(v):   # type-neutral: a legacy '2025-03-05 08:00:00' text and a TIMESTAMP, a 1.0 and a 1, compare equal
    if isinstance(v, datetime.datetime):
        return v.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return v
canon = sorted((tuple(norm(v) for v in r) for r in rows), key=repr)
digest = hashlib.sha256(repr(canon).encode()).hexdigest()[:16]
print(json.dumps({"bytes": r1 - r0, "seconds": t1 - t0, "rows": len(rows),
                  "answer": repr(canon)[:200] if len(rows) <= 3 else f"{len(rows)} rows sha {digest}"}))
"""


def run(store, sql, repeat=3):
    out = []
    for _ in range(repeat):
        r = subprocess.run([sys.executable, "-c", CHILD, STORES[store], sql], capture_output=True, text=True, check=True)
        out.append(json.loads(r.stdout))
    return {"bytes": statistics.median(o["bytes"] for o in out), "bytes_runs": [o["bytes"] for o in out],
            "seconds": statistics.median(o["seconds"] for o in out), "answer": out[0]["answer"]}


def main():
    res = {"typical": {}, "per_column": {}}
    for name, sql in TYPICAL.items():
        sql_new = sql
        sql_old = sql.replace(f"{P}::TIMESTAMP", f"{P}::TIMESTAMP")  # the cast works on text and on timestamps
        res["typical"][name] = {"sql": sql, "legacy": run("legacy", sql_old), "new": run("new", sql_new)}
        print(name, res["typical"][name]["legacy"]["bytes"], res["typical"][name]["new"]["bytes"], flush=True)
    base = f"SELECT count(*) FROM T WHERE {DAY}"
    res["per_column"]["_filter_only_one_day"] = {"sql": base, "legacy": run("legacy", base, 1), "new": run("new", base, 1)}
    for c in COLUMNS:
        q_day = f"SELECT count({c}), max({c}) FROM T WHERE {DAY}"
        q_year = f"SELECT count({c}), max({c}) FROM T"
        res["per_column"][c] = {
            "day": {"sql": q_day, "legacy": run("legacy", q_day, 1), "new": run("new", q_day, 1)},
            "year": {"sql": q_year, "legacy": run("legacy", q_year, 1), "new": run("new", q_year, 1)},
        }
        print(c, flush=True)
    json.dump(res, open(os.path.join(HERE, "queries.json"), "w"), indent=1)
    write_md(res)


def mb(n):
    return f"{n / 1e6:,.2f}"


def write_md(res):
    L = ["# Bytes read and time per DuckDB query — measured (rchar of a fresh process; median of 3 runs)", "",
         "Bytes are the median of 3 runs; where runs differed, their range is in brackets (DuckDB's reads of the "
         "legacy files vary from run to run; the new store's never did).", "",
         "| query | legacy MB read | new MB read | ratio | legacy s | new s | same answer |", "|---|---:|---:|---:|---:|---:|---|"]
    for name, r in res["typical"].items():
        a, b = r["legacy"], r["new"]
        rng = lambda x: mb(x['bytes']) + ("" if len(set(x['bytes_runs'])) == 1 else
                                          f" ({mb(min(x['bytes_runs']))}–{mb(max(x['bytes_runs']))})")
        L.append(f"| {name} | {rng(a)} | {rng(b)} | {b['bytes'] / a['bytes']:.3f} | {a['seconds']:.3f} | "
                 f"{b['seconds']:.3f} | {'yes' if a['answer'] == b['answer'] else 'NO: ' + a['answer'] + ' / ' + b['answer']} |")
    f = res["per_column"]["_filter_only_one_day"]
    L += ["", "Per column: `count(col), max(col)` for one day (2025-03-05) and for the whole year. A day query also reads "
          f"the pickup column to filter: `count(*)` for that day alone reads {mb(f['legacy']['bytes'])} MB (legacy) / "
          f"{mb(f['new']['bytes'])} MB (new).", "",
          "| column | one day: legacy MB | one day: new MB | whole year: legacy MB | whole year: new MB | year ratio |",
          "|---|---:|---:|---:|---:|---:|"]
    for c in COLUMNS:
        r = res["per_column"][c]
        L.append(f"| {c} | {mb(r['day']['legacy']['bytes'])} | {mb(r['day']['new']['bytes'])} | "
                 f"{mb(r['year']['legacy']['bytes'])} | {mb(r['year']['new']['bytes'])} | "
                 f"{r['year']['new']['bytes'] / r['year']['legacy']['bytes']:.2f} |")
    open(os.path.join(HERE, "queries.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:   # rewrite queries.md from queries.json without running anything
        write_md(json.load(open(os.path.join(HERE, "queries.json"))))
    else:
        main()
