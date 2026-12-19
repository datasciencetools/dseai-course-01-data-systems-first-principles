# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Optional one-time step (proposal B in REPLY.md): rewrite the 3 needed columns, one small file per pickup day.
import duckdb, sys
D='/data/tlc/yellow-2025/'
OUT=sys.argv[1] if len(sys.argv)>1 else 'compact'
con=duckdb.connect(); con.execute("set memory_limit='3GB'; set threads=4")
con.execute(f"""copy (select cast(tpep_pickup_datetime as date) as day, tpep_pickup_datetime, payment_type, tip_amount
  from read_parquet('{D}*.parquet') order by tpep_pickup_datetime)
  to '{OUT}' (format parquet, partition_by (day), compression zstd, overwrite_or_ignore)""")
