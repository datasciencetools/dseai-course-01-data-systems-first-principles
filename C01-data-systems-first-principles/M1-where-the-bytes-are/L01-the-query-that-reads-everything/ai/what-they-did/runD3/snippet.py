# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import duckdb

TRIPS = "/work/trial/runB1/store/trips/*/*.parquet"

# DuckDB reads only the four columns it needs from the 12 monthly files and
# hands back an ordinary pandas DataFrame.
summary = duckdb.sql(f"""
    WITH t AS (
        SELECT fare_amount, tip_amount, payment_type
        FROM read_parquet('{TRIPS}')
        WHERE year(tpep_pickup_datetime) = 2025   -- drops 29 stray rows dated 2007-2009 / 2024
    )
    SELECT 'all 2025 rows' AS rows_used, count(*) AS trips,
           round(avg(fare_amount), 2) AS avg_fare, round(avg(tip_amount), 2) AS avg_tip
    FROM t
    UNION ALL
    SELECT 'fare > 0', count(*), round(avg(fare_amount), 2), round(avg(tip_amount), 2)
    FROM t WHERE fare_amount > 0                  -- without refunds / voids / zero fares
    UNION ALL
    SELECT 'fare > 0, paid by card', count(*), round(avg(fare_amount), 2), round(avg(tip_amount), 2)
    FROM t WHERE fare_amount > 0 AND payment_type = 1
    ORDER BY trips DESC
""").df()

print(summary.to_string(index=False))
