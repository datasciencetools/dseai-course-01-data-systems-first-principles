# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Times the analysts' kind of question on a store: one day vs the whole year (DuckDB, cold-ish, best of 3).
Usage: python bench.py <store_dir> [--typed]"""
import sys, time, duckdb
store = sys.argv[1]
typed = "--typed" in sys.argv
glob = f"'{store}/*.parquet'"
pu = "tpep_pickup_datetime" if typed else "CAST(tpep_pickup_datetime AS TIMESTAMP)"
Q = {
 "one day  (count, sum total)": f"SELECT count(*), sum(total_amount) FROM {glob} WHERE {pu} >= TIMESTAMP '2025-03-15' AND {pu} < TIMESTAMP '2025-03-16'",
 "one day  (CAST AS DATE =)": f"SELECT count(*), sum(total_amount) FROM {glob} WHERE CAST({pu} AS DATE) = DATE '2025-03-15'",
 "one hour (avg tip)": f"SELECT count(*), avg(tip_amount) FROM {glob} WHERE {pu} >= TIMESTAMP '2025-07-04 18:00' AND {pu} < TIMESTAMP '2025-07-04 19:00'",
 "whole year (count, sum total)": f"SELECT count(*), sum(total_amount) FROM {glob} WHERE {pu} >= TIMESTAMP '2025-01-01' AND {pu} < TIMESTAMP '2026-01-01'",
}
con = duckdb.connect(); con.execute("SET memory_limit='2GB'; SET threads=4")
for name, q in Q.items():
    best = 1e9; res = None
    for _ in range(3):
        t = time.perf_counter(); res = con.execute(q).fetchone(); best = min(best, time.perf_counter() - t)
    print(f"{name:32s} {best*1000:8.0f} ms   {res}")
