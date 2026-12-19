> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# MB read by one-day queries (2025-03-05), store by store — measured (rchar, fresh process, one run)

| query | S0 legacy | S1 types | S2 layout | S3 zstd | S4 delta | same answer on all |
|---|---:|---:|---:|---:|---:|---|
| one day, 3 columns | 64.22 | 54.30 | 2.68 | 2.58 | 2.31 | yes |
| one week, 3 columns | 60.74 | 54.30 | 8.70 | 7.20 | 5.50 | yes |
| one day, all columns | 138.35 | 141.70 | 4.11 | 3.70 | 3.41 | yes |
| one day: VendorID | 41.38 | 34.93 | 2.18 | 2.12 | 1.86 | yes |
| one day: tpep_pickup_datetime | 40.03 | 33.58 | 2.18 | 2.12 | 1.86 | yes |
| one day: tpep_dropoff_datetime | 74.13 | 66.35 | 2.77 | 2.57 | 2.29 | yes |
| one day: passenger_count | 41.59 | 35.15 | 2.21 | 2.14 | 1.88 | yes |
| one day: trip_distance | 49.49 | 43.05 | 2.40 | 2.31 | 2.05 | yes |
| one day: RatecodeID | 40.89 | 34.63 | 2.20 | 2.13 | 1.87 | yes |
| one day: store_and_fwd_flag | 40.09 | 33.65 | 2.18 | 2.12 | 1.86 | yes |
| one day: PULocationID | 47.40 | 39.90 | 2.33 | 2.23 | 1.97 | yes |
| one day: DOLocationID | 46.92 | 41.64 | 2.33 | 2.23 | 1.97 | yes |
| one day: payment_type | 41.18 | 34.95 | 2.18 | 2.12 | 1.86 | yes |
| one day: fare_amount | 50.64 | 42.72 | 2.40 | 2.30 | 2.04 | yes |
| one day: extra | 42.34 | 36.33 | 2.21 | 2.14 | 1.88 | yes |
| one day: mta_tax | 40.65 | 34.11 | 2.19 | 2.12 | 1.86 | yes |
| one day: tip_amount | 48.16 | 43.26 | 2.34 | 2.26 | 2.00 | yes |
| one day: tolls_amount | 41.32 | 34.88 | 2.21 | 2.13 | 1.87 | yes |
| one day: improvement_surcharge | 40.53 | 34.20 | 2.19 | 2.12 | 1.86 | yes |
| one day: total_amount | 51.27 | 46.72 | 2.47 | 2.38 | 2.12 | yes |
| one day: congestion_surcharge | 40.94 | 34.69 | 2.20 | 2.13 | 1.87 | yes |
| one day: Airport_fee | 41.07 | 34.63 | 2.20 | 2.13 | 1.87 | yes |
| one day: cbd_congestion_fee | 41.88 | 35.44 | 2.21 | 2.14 | 1.88 | yes |
