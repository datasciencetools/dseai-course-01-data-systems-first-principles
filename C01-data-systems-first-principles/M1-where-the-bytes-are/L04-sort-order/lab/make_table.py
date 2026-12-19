# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · lab/make_table.py, today's table
"""Today's table, as the lesson's: the TLC's monthly files as ONE Parquet file, the rows in the order they were
delivered (month by month, each in the city's order), ZSTD, row groups of 122,880 rows.

    from make_table import make_table
    make_table(tlc_folder, "work/table/trips.parquet")
"""
import os

import duckdb

GROUP = 122880


def make_table(tlc, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    con = duckdb.connect()
    con.sql("SET preserve_insertion_order = true")
    mem = os.environ.get("DSEAI_DUCKDB_MEMORY")
    if mem:
        con.sql(f"SET memory_limit = '{mem}'")
    con.sql(f"COPY (SELECT * EXCLUDE (filename, file_row_number) FROM read_parquet('{tlc}/*.parquet', "
            f"filename = true, file_row_number = true) ORDER BY filename, file_row_number) "
            f"TO '{out}.tmp' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {GROUP})")
    os.replace(out + ".tmp", out)
    return out
