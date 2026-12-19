# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-431: the same analyst questions on the old store and the new one, in DuckDB (median of 5 warm runs)."""
import statistics, sys, time, duckdb, os
HERE = os.path.dirname(os.path.abspath(__file__))
OLD = f"read_parquet('{HERE}/../legacy/store/*.parquet')"
NEW = f"read_parquet('{HERE}/store/*.parquet')"
AGG = "count(*) AS trips, round(sum(total_amount), 2) AS revenue, round(avg(trip_distance), 4) AS avg_miles"
CASES = [
    ("one day (old, text compare)", f"SELECT {AGG} FROM {OLD} WHERE tpep_pickup_datetime >= '2025-03-15' AND tpep_pickup_datetime < '2025-03-16'"),
    ("one day (old, cast)", f"SELECT {AGG} FROM {OLD} WHERE tpep_pickup_datetime::TIMESTAMP >= '2025-03-15' AND tpep_pickup_datetime::TIMESTAMP < '2025-03-16'"),
    ("one day (new, range)", f"SELECT {AGG} FROM {NEW} WHERE tpep_pickup_datetime >= '2025-03-15' AND tpep_pickup_datetime < '2025-03-16'"),
    ("one day (new, ::DATE =)", f"SELECT {AGG} FROM {NEW} WHERE tpep_pickup_datetime::DATE = DATE '2025-03-15'"),
    ("whole year (old)", f"SELECT {AGG} FROM {OLD} WHERE tpep_pickup_datetime::TIMESTAMP >= '2025-01-01' AND tpep_pickup_datetime::TIMESTAMP < '2026-01-01'"),
    ("whole year (new)", f"SELECT {AGG} FROM {NEW} WHERE tpep_pickup_datetime >= '2025-01-01' AND tpep_pickup_datetime < '2026-01-01'"),
    ("busiest hour by zone, one week (old)", f"SELECT PULocationID, hour(tpep_pickup_datetime::TIMESTAMP) h, count(*) n FROM {OLD} WHERE tpep_pickup_datetime::TIMESTAMP >= '2025-07-07' AND tpep_pickup_datetime::TIMESTAMP < '2025-07-14' GROUP BY ALL ORDER BY n DESC LIMIT 1"),
    ("busiest hour by zone, one week (new)", f"SELECT PULocationID, hour(tpep_pickup_datetime) h, count(*) n FROM {NEW} WHERE tpep_pickup_datetime >= '2025-07-07' AND tpep_pickup_datetime < '2025-07-14' GROUP BY ALL ORDER BY n DESC LIMIT 1"),
]
c = duckdb.connect(); c.execute("SET memory_limit='3GB'; SET threads=4")
for name, q in CASES:
    res = c.execute(q).fetchall()
    ts = []
    for _ in range(5):
        t = time.perf_counter(); c.execute(q).fetchall(); ts.append(time.perf_counter() - t)
    print(f"{name:40s} {statistics.median(ts)*1000:8.0f} ms   {res}")
