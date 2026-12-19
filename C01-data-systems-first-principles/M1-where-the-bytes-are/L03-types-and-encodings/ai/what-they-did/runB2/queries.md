> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# Bytes read and time per DuckDB query — measured (rchar of a fresh process; median of 3 runs)

Bytes are the median of 3 runs; where runs differed, their range is in brackets (DuckDB's reads of the legacy files vary from run to run; the new store's never did).

| query | legacy MB read | new MB read | ratio | legacy s | new s | same answer |
|---|---:|---:|---:|---:|---:|---|
| one day, 3 columns | 60.74 (60.74–64.22) | 2.31 | 0.038 | 0.178 | 0.053 | yes |
| one week, 3 columns | 64.22 (60.74–64.22) | 5.50 | 0.086 | 0.205 | 0.033 | yes |
| one month, 3 columns | 96.68 (96.68–100.16) | 18.59 | 0.192 | 0.268 | 0.101 | yes |
| whole year, 3 columns | 187.33 (178.03–194.69) | 158.04 | 0.844 | 0.151 | 0.238 | yes |
| one day, by hour | 50.64 (49.16–50.64) | 2.04 | 0.040 | 0.182 | 0.052 | yes |
| one day, all columns | 138.35 | 3.41 | 0.025 | 0.625 | 0.384 | yes |

Per column: `count(col), max(col)` for one day (2025-03-05) and for the whole year. A day query also reads the pickup column to filter: `count(*)` for that day alone reads 40.03 MB (legacy) / 1.86 MB (new).

| column | one day: legacy MB | one day: new MB | whole year: legacy MB | whole year: new MB | year ratio |
|---|---:|---:|---:|---:|---:|
| VendorID | 41.62 | 1.86 | 11.93 | 1.94 | 0.16 |
| tpep_pickup_datetime | 40.03 | 1.86 | 259.38 | 45.27 | 0.17 |
| tpep_dropoff_datetime | 79.85 | 2.29 | 268.38 | 143.51 | 0.53 |
| passenger_count | 41.59 | 1.88 | 12.51 | 9.08 | 0.73 |
| trip_distance | 51.08 | 2.05 | 75.27 | 69.91 | 0.93 |
| RatecodeID | 40.89 | 1.87 | 7.53 | 5.79 | 0.77 |
| store_and_fwd_flag | 40.08 | 1.86 | 2.01 | 2.13 | 1.06 |
| PULocationID | 47.40 | 1.97 | 50.89 | 37.95 | 0.75 |
| DOLocationID | 48.09 | 1.97 | 54.90 | 40.65 | 0.74 |
| payment_type | 41.18 | 1.86 | 9.58 | 1.95 | 0.20 |
| fare_amount | 49.16 | 2.04 | 74.50 | 63.78 | 0.86 |
| extra | 42.34 | 1.88 | 17.87 | 9.60 | 0.54 |
| mta_tax | 40.55 | 1.86 | 5.26 | 3.49 | 0.66 |
| tip_amount | 49.70 | 2.00 | 60.00 | 46.32 | 0.77 |
| tolls_amount | 41.55 | 1.87 | 11.39 | 7.94 | 0.70 |
| improvement_surcharge | 40.64 | 1.86 | 5.16 | 2.92 | 0.57 |
| total_amount | 53.16 | 2.12 | 89.40 | 89.83 | 1.00 |
| congestion_surcharge | 40.94 | 1.87 | 7.90 | 5.22 | 0.66 |
| Airport_fee | 40.91 | 1.87 | 7.52 | 5.30 | 0.70 |
| cbd_congestion_fee | 41.62 | 1.88 | 13.50 | 8.31 | 0.62 |
