> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run D3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Taken literally, the 2025 averages are **$18.42 fare and $2.84 tip per trip**, but I would not quote those without deciding what counts as a trip. The snippet (`snippet.py`, pasted below) prints three versions:

```
             rows_used    trips  avg_fare  avg_tip
         all 2025 rows 48722573     18.42     2.84
              fare > 0 45852339     20.19     3.02
fare > 0, paid by card 31052313     19.83     4.34
```

- **Negative fares:** about 2.85 million rows (5.8%) have a negative `fare_amount`, which look like refunds or voids rather than trips. Dropping them and the zero fares moves the average fare from $18.42 to $20.19.
- **Tips:** the tip average is the one most likely to mislead. Only card payments (`payment_type = 1`, 64% of rows) carry real tips, averaging $4.34. Cash trips show about $0.00 and the 11.6 million rows with `payment_type = 0` show $0.33, so $2.84 mostly reflects unrecorded tips.
- **Outliers:** 56 rows have fares of $1,000 or more, up to $863,372. They add about 4 cents to the average fare, so I left them in.
- **Stray dates:** 29 rows have pickup dates in 2007–2009 or 2024. The snippet filters to 2025 pickups, which changes nothing at two decimals.
- **December:** it has almost no negative fares (48 thousand against 150–400 thousand in other months) and a higher average fare ($22.22 against $17–19). Something changed in how that month was recorded, so be careful with month-to-month comparisons.

My suggestion: use "fare > 0" for the fare ($20.19) and "fare > 0, paid by card" for the tip ($4.34, stated as card trips only). Which do you want to report?

The snippet uses DuckDB rather than plain pandas: it gives you back a normal pandas DataFrame (`summary`) and runs in under a second on about 1.3 GB of memory. A `pd.read_parquet` version of the same thing peaked at about 7.8 GB here.

```python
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
```
