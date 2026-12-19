# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Second witness: the same two queries in DuckDB, bytes read counted by the kernel
(/proc/self/io rchar: every byte this process read through read()/pread()).
A fresh connection per query and DuckDB's file cache off, so nothing is served from memory.

    python duck_bytes.py [NEW_TABLE_DIR]
"""
import os
import sys

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
OLD = "/work/trial/table/trips.parquet"
NEW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "table")
NEWGLOB = f"read_parquet('{NEW}/*/*.parquet', hive_partitioning=true)"


def rchar():
    with open("/proc/self/io") as f:
        return int(next(l for l in f if l.startswith("rchar")).split()[1])


Q = {
    "dashboard current": f"""SELECT payment_type, count(*), avg(tip_amount) FROM read_parquet('{OLD}')
        WHERE tpep_pickup_datetime >= '2025-07-04' AND tpep_pickup_datetime < '2025-07-05'
        GROUP BY 1 ORDER BY 1""",
    "dashboard new": f"""SELECT payment_type, count(*), avg(tip_amount) FROM {NEWGLOB}
        WHERE pickup_date = '2025-07-04' GROUP BY 1 ORDER BY 1""",
    "airport current": f"""SELECT strftime(tpep_pickup_datetime, '%Y-%m') m, count(*), avg(total_amount)
        FROM read_parquet('{OLD}') WHERE PULocationID = 132
        AND tpep_pickup_datetime >= '2025-01-01' AND tpep_pickup_datetime < '2026-01-01' GROUP BY 1 ORDER BY 1""",
    "airport new": f"""SELECT substr(CAST(pickup_date AS VARCHAR), 1, 7) m, count(*), avg(total_amount)
        FROM {NEWGLOB} WHERE PULocationID = 132
        AND pickup_date BETWEEN '2025-01-01' AND '2025-12-31' GROUP BY 1 ORDER BY 1""",
}

for name, sql in Q.items():
    con = duckdb.connect()
    con.execute("SET memory_limit='5GB'")
    try:
        con.execute("SET enable_external_file_cache=false")
    except duckdb.Error:
        pass
    before = rchar()
    rows = con.execute(sql).fetchall()
    used = rchar() - before
    con.close()
    print(f"{name:18s} {used:14,d} bytes   ({len(rows)} result rows; first {rows[0]})")
