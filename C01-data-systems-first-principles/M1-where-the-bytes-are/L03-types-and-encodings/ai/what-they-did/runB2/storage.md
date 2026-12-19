> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# Bytes stored, whole year 2025 (12 files, 48,722,602 rows) — measured from the Parquet footers

MB = 10^6 bytes. Each step is applied on top of the previous one; a column's 'bought by' is the step that saved it the most.

| column | S0 legacy | S1 types | S2 layout | S3 zstd | S4 delta | after/before | bought by (MB saved) |
|---|---:|---:|---:|---:|---:|---:|---|
| VendorID | 10.4 | 10.3 | 0.2 | 0.2 | 0.2 | 0.02 | layout 10.1 |
| tpep_pickup_datetime | 257.8 | 216.9 | 206.4 | 133.2 | 43.5 | 0.17 | delta 89.7, zstd 73.2, types 40.9, layout 10.5 |
| tpep_dropoff_datetime | 266.8 | 221.8 | 207.7 | 159.2 | 141.8 | 0.53 | zstd 48.5, types 45.0, delta 17.4, layout 14.1 |
| passenger_count | 10.9 | 10.9 | 11.0 | 7.3 | 7.3 | 0.67 | zstd 3.7, layout -0.1 |
| trip_distance | 73.7 | 73.7 | 73.9 | 68.2 | 68.2 | 0.92 | zstd 5.7, layout -0.2 |
| RatecodeID | 6.0 | 5.9 | 6.0 | 4.0 | 4.0 | 0.68 | zstd 1.9, layout -0.1 |
| store_and_fwd_flag | 0.4 | 0.4 | 0.4 | 0.4 | 0.4 | 0.89 |  |
| PULocationID | 49.3 | 49.3 | 49.3 | 36.2 | 36.2 | 0.73 | zstd 13.1, layout -0.1 |
| DOLocationID | 53.3 | 53.3 | 49.5 | 38.9 | 38.9 | 0.73 | zstd 10.6, layout 3.8 |
| payment_type | 8.0 | 8.0 | 0.2 | 0.2 | 0.2 | 0.03 | layout 7.8 |
| fare_amount | 72.9 | 72.9 | 73.1 | 62.0 | 62.0 | 0.85 | zstd 11.0, layout -0.1 |
| extra | 16.3 | 16.3 | 10.6 | 7.9 | 7.9 | 0.48 | layout 5.7, zstd 2.7 |
| mta_tax | 3.7 | 3.7 | 2.4 | 1.7 | 1.7 | 0.47 | layout 1.3, zstd 0.7 |
| tip_amount | 58.4 | 58.4 | 50.1 | 44.6 | 44.6 | 0.76 | layout 8.3, zstd 5.5 |
| tolls_amount | 9.8 | 9.8 | 9.2 | 6.2 | 6.2 | 0.63 | zstd 3.0, layout 0.6 |
| improvement_surcharge | 3.6 | 3.6 | 1.5 | 1.2 | 1.2 | 0.33 | layout 2.1, zstd 0.3 |
| total_amount | 87.8 | 87.8 | 94.6 | 88.1 | 88.1 | 1.00 | zstd 6.5, layout -6.8 |
| congestion_surcharge | 6.3 | 6.3 | 5.0 | 3.5 | 3.5 | 0.55 | zstd 1.5, layout 1.4 |
| Airport_fee | 5.9 | 5.9 | 5.1 | 3.6 | 3.6 | 0.60 | zstd 1.5, layout 0.9 |
| cbd_congestion_fee | 11.9 | 11.9 | 9.6 | 6.6 | 6.6 | 0.55 | zstd 3.1, layout 2.3 |
| **all columns** | **1,013.4** | **927.2** | **865.8** | **673.2** | **566.2** | **0.56** | |
| files on disk | 1,013.7 | 927.4 | 866.8 | 674.2 | 567.1 | 0.56 | |
| row groups | 53 | 53 | 392 | 392 | 392 | | |

Option NOT applied (X1): the drop-off stored as `trip_seconds` (int32) and derived in a view: that column 141.8 -> 80.5 MB, files 567.1 -> 505.8 MB.
