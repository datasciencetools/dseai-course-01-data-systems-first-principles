# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Checks of the new table beyond the one day:  python verify.py

1. the dashboard on the NEW table agrees with the OLD table for EVERY day (2024-12-31 .. 2025-12-31);
2. both queries agree with DuckDB computing them straight from the OLD file (another engine, no pandas);
3. what the airport page's bytes are made of (footers vs column data) on the new table.
"""
from __future__ import annotations

import glob
import os

import duckdb
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import queries as q

# 1 ---------------------------------------------------------------------------------------------
days = pd.date_range("2024-12-31", "2025-12-31", freq="D").strftime("%Y-%m-%d")
bad = [d for d in days if not q.agree(q.dashboard(d), q.dashboard_old(d))]
print(f"1. dashboard, new vs old table: {len(days) - len(bad)} of {len(days)} days agree" + (f"; DIFFER: {bad}" if bad else ""))

# 2 ---------------------------------------------------------------------------------------------
con = duckdb.connect()
con.execute("SET memory_limit='5GB'")
d = con.execute("""SELECT payment_type, count(*) trips, avg(tip_amount) avg_tip FROM read_parquet(?)
                   WHERE tpep_pickup_datetime >= TIMESTAMP '2025-07-04' AND tpep_pickup_datetime < TIMESTAMP '2025-07-05'
                   GROUP BY 1 ORDER BY 1""", [q.OLD]).df().set_index("payment_type")
a = con.execute("""SELECT month(tpep_pickup_datetime) AS month, count(*) trips, avg(total_amount) avg_total FROM read_parquet(?)
                   WHERE PULocationID = 132 AND year(tpep_pickup_datetime) = 2025 GROUP BY 1 ORDER BY 1""", [q.OLD]).df().set_index("month")
print("2. DuckDB on the old file vs pandas on the new table:  dashboard 4 Jul",
      q.agree(q.dashboard("2025-07-04"), d), "  airport", q.agree(q.airport(132, 2025), a))

# 3 ---------------------------------------------------------------------------------------------
files = sorted(glob.glob(os.path.join(q.NEW, "*", "*.parquet")))
footers = sum(pq.ParquetFile(f).metadata.serialized_size + 8 for f in files)
jfk_groups = data = 0
for f in files:
    m = pq.ParquetFile(f).metadata
    for i in range(m.num_row_groups):
        rg = m.row_group(i)
        cols = {rg.column(j).path_in_schema: rg.column(j) for j in range(rg.num_columns)}
        st = cols["PULocationID"].statistics
        if st.min <= 132 <= st.max:
            jfk_groups += 1
            data += cols["PULocationID"].total_compressed_size + cols["total_amount"].total_compressed_size
_, total = q.counted(q.airport, 132, 2025)
print(f"3. airport page on the new table reads {total:,} bytes: footers of the {len(files)} day files ~{footers:,}, "
      f"column data of the {jfk_groups} row groups whose PULocationID range holds 132 ~{data:,} "
      f"(the rest: the first file's schema, read when the folder is opened)")
