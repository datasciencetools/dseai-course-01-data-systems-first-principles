# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Check the new table holds exactly the old table's rows: same count, same multiset of rows
(an order-free fingerprint over all 20 columns), same column names and types."""
from pathlib import Path
import duckdb, pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
OLD = (HERE / "../table/trips.parquet").resolve()
NEW = HERE / "table"
c = duckdb.connect(); c.execute("SET memory_limit='5GB'")
cols = [f.name for f in pq.read_schema(OLD)]
row = "hash(" + ", ".join(f'"{x}"' for x in cols) + ")"
fp = lambda src: c.sql(f"select count(*), sum({row}::HUGEINT), bit_xor({row}) from {src}").fetchall()[0]
old = fp(f"read_parquet('{OLD}')")
new = fp(f"read_parquet('{NEW}/*/*.parquet', hive_partitioning = false)")
print("old", old); print("new", new)
schemas = {str(pq.read_schema(f)) for f in NEW.glob("*/*.parquet")}
assert old == new and schemas == {str(pq.read_schema(OLD))}, "MISMATCH"
print("same rows, same 20 columns and types in all", len(list(NEW.glob('*/*.parquet'))), "files")
