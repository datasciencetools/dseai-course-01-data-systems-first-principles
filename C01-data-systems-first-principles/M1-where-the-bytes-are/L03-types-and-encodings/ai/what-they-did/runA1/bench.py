# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Compare the legacy store and the new one on the same questions (answers and time). Run: python bench.py"""
import os, statistics, time
import duckdb
HERE = os.path.dirname(os.path.abspath(__file__))
OLD = os.path.join(HERE, "..", "legacy", "store", "*.parquet")
NEW = os.path.join(HERE, "store", "*.parquet")
QUESTIONS = {
    "one day (range)": "SELECT count(*), sum(total_amount) FROM '{s}' WHERE {ts} >= TIMESTAMP '2025-06-15' AND {ts} < TIMESTAMP '2025-06-16'",
    "one day (::DATE =)": "SELECT count(*), sum(total_amount) FROM '{s}' WHERE CAST({ts} AS DATE) = DATE '2025-06-15'",
    "one hour": "SELECT count(*), avg(trip_distance) FROM '{s}' WHERE {ts} BETWEEN TIMESTAMP '2025-03-03 08:00' AND TIMESTAMP '2025-03-03 08:59:59'",
    "whole year by month": "SELECT date_trunc('month', {ts}) m, count(*), sum(fare_amount) FROM '{s}' GROUP BY 1 ORDER BY 1",
    "whole year tips by payment": "SELECT payment_type, count(*), sum(tip_amount) FROM '{s}' GROUP BY 1 ORDER BY 1",
}
def run(store, sql, reps=5):
    # the legacy store keeps pickup times as text: an analyst must cast them to compare with a time
    ts = "CAST(tpep_pickup_datetime AS TIMESTAMP)" if store == OLD else "tpep_pickup_datetime"
    times = []
    for _ in range(reps):
        con = duckdb.connect(); con.execute("SET memory_limit='3GB'; SET threads=4")
        t = time.perf_counter(); r = con.execute(sql.format(s=store, ts=ts)).fetchall(); times.append(time.perf_counter() - t)
        con.close()
    return r, statistics.median(times)
print(f"{'question':28} {'legacy s':>9} {'new s':>9}  same answer")
for name, sql in QUESTIONS.items():
    ro, to = run(OLD, sql); rn, tn = run(NEW, sql)
    same = [tuple(round(float(x), 2) if isinstance(x, (int, float)) or hasattr(x, "as_tuple") else x for x in row) for row in ro] == \
           [tuple(round(float(x), 2) if isinstance(x, (int, float)) or hasattr(x, "as_tuple") else x for x in row) for row in rn]
    print(f"{name:28} {to:9.3f} {tn:9.3f}  {same}  {rn[:2]}")
for label, g in (("legacy", OLD), ("new", NEW)):
    tot = sum(os.path.getsize(os.path.join(os.path.dirname(g), f)) for f in os.listdir(os.path.dirname(g)) if f.endswith(".parquet"))
    print(f"{label} store: {tot/1e6:.1f} MB")
