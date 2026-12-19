# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Alternative for hundreds of days: read the three columns ONCE (264 MB), keep a local copy, then every day is free.
import duckdb
DATA = "/data/tlc/yellow-2025/"
duckdb.sql(f"""copy (select tpep_pickup_datetime, payment_type, tip_amount from read_parquet('{DATA}*.parquet')
               order by tpep_pickup_datetime) to 'trips_3cols.parquet' (format parquet, compression zstd)""")
day = "2025-07-04"
print(duckdb.sql(f"""select payment_type, count(*) trips, round(avg(tip_amount), 2) avg_tip from 'trips_3cols.parquet'
    where tpep_pickup_datetime >= timestamp '{day}' and tpep_pickup_datetime < timestamp '{day}' + interval 1 day
    group by 1 order by 1""").df())
