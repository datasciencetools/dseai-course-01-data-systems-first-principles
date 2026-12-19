# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import duckdb

TRIPS = "/work/trial/runB1/store/trips"

# Reads only the three columns it needs from the 12 monthly files; returns a pandas DataFrame.
avg_2025 = duckdb.sql(f"""
    SELECT 'fare > 0 (charged trips)' AS rows_used,
           count(*)                   AS trips,
           round(avg(fare_amount), 2) AS avg_fare,
           round(avg(tip_amount), 2)  AS avg_tip
    FROM read_parquet('{TRIPS}/*/*.parquet')
    WHERE year(tpep_pickup_datetime) = 2025 AND fare_amount > 0
    UNION ALL
    SELECT 'all records', count(*), round(avg(fare_amount), 2), round(avg(tip_amount), 2)
    FROM read_parquet('{TRIPS}/*/*.parquet')
    WHERE year(tpep_pickup_datetime) = 2025
""").df()

print(avg_2025.to_string(index=False))
