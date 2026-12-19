> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-431 — measurements

Produced by `measure.py` (see its docstring for the method). MB = 10^6 bytes. Every figure is read from the files or from the running process, none is estimated.

## The whole store

| | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding |
|---|---:|---:|---:|---:|---:|
| bytes stored (MB) | 1,013.7 | 927.4 | 881.2 | 685.0 | 575.8 |
| row groups | 53 | 53 | 392 | 392 | 392 |

## Bytes stored, per column (MB, the year)

Cumulative: each column shows the store after each change; the last two columns say what changed it.

| column | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding | saved | bought by (MB saved per change) |
|---|---:|---:|---:|---:|---:|---:|---|
| VendorID | 10.4 | 10.3 | 0.2 | 0.2 | 0.2 | 98% | sort + a row group per pickup day +10.1 |
| tpep_pickup_datetime | 257.8 | 216.9 | 206.6 | 130.2 | 39.8 | 85% | stated types +40.9; sort + a row group per pickup day +10.3; zstd(9) instead of snappy +76.5; delta encoding of the timestamps +90.4 |
| tpep_dropoff_datetime | 266.8 | 221.8 | 207.6 | 160.2 | 141.4 | 47% | stated types +45.0; sort + a row group per pickup day +14.2; zstd(9) instead of snappy +47.3; delta encoding of the timestamps +18.8 |
| passenger_count | 10.9 | 10.9 | 11.1 | 7.3 | 7.3 | 33% | sort + a row group per pickup day −0.2; zstd(9) instead of snappy +3.8 |
| trip_distance | 73.7 | 73.7 | 72.8 | 67.6 | 67.6 | 8% | sort + a row group per pickup day +0.9; zstd(9) instead of snappy +5.2 |
| RatecodeID | 6.0 | 5.9 | 6.1 | 4.0 | 4.0 | 33% | sort + a row group per pickup day −0.1; zstd(9) instead of snappy +2.1 |
| store_and_fwd_flag | 0.4 | 0.4 | 0.5 | 0.4 | 0.4 | 9% | zstd(9) instead of snappy +0.1 |
| PULocationID | 49.3 | 49.3 | 49.3 | 36.3 | 36.3 | 26% | sort + a row group per pickup day −0.1; zstd(9) instead of snappy +13.0 |
| DOLocationID | 53.3 | 53.3 | 49.5 | 38.9 | 38.9 | 27% | sort + a row group per pickup day +3.8; zstd(9) instead of snappy +10.5 |
| payment_type | 8.0 | 8.0 | 0.2 | 0.2 | 0.2 | 97% | sort + a row group per pickup day +7.8 |
| fare_amount | 72.9 | 72.9 | 86.6 | 75.5 | 75.5 | -4% | sort + a row group per pickup day −13.7; zstd(9) instead of snappy +11.1 |
| extra | 16.3 | 16.3 | 10.6 | 7.5 | 7.5 | 54% | sort + a row group per pickup day +5.7; zstd(9) instead of snappy +3.1 |
| mta_tax | 3.7 | 3.7 | 2.5 | 1.8 | 1.8 | 52% | sort + a row group per pickup day +1.1; zstd(9) instead of snappy +0.8 |
| tip_amount | 58.4 | 58.4 | 50.5 | 44.2 | 44.2 | 24% | sort + a row group per pickup day +8.0; zstd(9) instead of snappy +6.3 |
| tolls_amount | 9.8 | 9.8 | 9.2 | 5.6 | 5.6 | 43% | sort + a row group per pickup day +0.6; zstd(9) instead of snappy +3.6 |
| improvement_surcharge | 3.6 | 3.6 | 1.6 | 1.2 | 1.2 | 66% | sort + a row group per pickup day +2.0; zstd(9) instead of snappy +0.4 |
| total_amount | 87.8 | 87.8 | 96.0 | 89.2 | 89.2 | -2% | sort + a row group per pickup day −8.1; zstd(9) instead of snappy +6.7 |
| congestion_surcharge | 6.3 | 6.3 | 5.0 | 3.5 | 3.5 | 45% | sort + a row group per pickup day +1.3; zstd(9) instead of snappy +1.5 |
| Airport_fee | 5.9 | 5.9 | 5.2 | 3.6 | 3.6 | 40% | sort + a row group per pickup day +0.8; zstd(9) instead of snappy +1.6 |
| cbd_congestion_fee | 11.9 | 11.9 | 9.3 | 6.6 | 6.6 | 45% | sort + a row group per pickup day +2.6; zstd(9) instead of snappy +2.7 |
| (footers and headers) | 0.2 | 0.2 | 1.0 | 1.0 | 1.0 | -294% | stated types +0.1; sort + a row group per pickup day −0.8 |

(+ = saved by that change, − = that change cost bytes in that column.)

## Bytes read per question (DuckDB, the whole year's store)

Median of three runs, each a fresh DuckDB process; 4 threads. The query text is the same on both stores.

| question | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding | legacy → new |
|---|---:|---:|---:|---:|---:|---:|
| day (MB) | 60.4 | 53.9 | 2.8 | 2.6 | 2.4 | ÷26 |
| day (s) | 0.251 | 0.100 | 0.054 | 0.024 | 0.025 | ÷10.2 |
| day, column cast (MB) | 311.3 | 53.9 | 2.8 | 2.6 | 2.4 | ÷132 |
| day, column cast (s) | 1.932 | 0.126 | 0.044 | 0.043 | 0.025 | ÷76.3 |
| day, cast to date (MB) | 311.3 | 53.9 | 2.8 | 2.6 | 2.4 | ÷132 |
| day, cast to date (s) | 2.034 | 0.109 | 0.047 | 0.031 | 0.050 | ÷40.5 |
| week (MB) | 59.1 | 52.6 | 8.7 | 7.0 | 5.1 | ÷12 |
| week (s) | 0.204 | 0.094 | 0.088 | 0.047 | 0.046 | ÷4.4 |
| month (MB) | 56.5 | 50.1 | 28.9 | 21.6 | 13.6 | ÷4 |
| month (s) | 0.245 | 0.113 | 0.117 | 0.077 | 0.057 | ÷4.3 |
| year (MB) | 97.5 | 97.5 | 97.9 | 91.4 | 91.3 | ÷1 |
| year (s) | 0.354 | 0.219 | 0.183 | 0.159 | 0.161 | ÷2.2 |
| year, exact sum (MB) | 97.5 | 97.5 | 97.9 | 91.4 | 91.3 | ÷1 |
| year, exact sum (s) | 0.513 | 0.501 | 0.370 | 0.312 | 0.303 | ÷1.7 |

### Per column, for the filtered questions

Compressed bytes of the column chunks in the row groups whose pickup min/max can match the filter.

**day** — `SELECT count(*), sum(fare_amount), sum(tip_amount) FROM S WHERE tpep_pickup_datetime >= '2025-03-14' AND tpep_pickup_datetime < '2025-03-15'`

| column | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding |
|---|---:|---:|---:|---:|---:|
| row groups that must be read | 7 of 53 | 7 of 53 | 1 of 392 | 1 of 392 | 1 of 392 |
| tpep_pickup_datetime (MB) | 38.4 | 31.9 | 0.6 | 0.4 | 0.1 |
| fare_amount (MB) | 10.6 | 10.6 | 0.3 | 0.2 | 0.2 |
| tip_amount (MB) | 9.7 | 9.7 | 0.2 | 0.1 | 0.1 |

**week** — `SELECT PULocationID, count(*), avg(trip_distance) FROM S WHERE tpep_pickup_datetime >= '2025-06-02' AND tpep_pickup_datetime < '2025-06-09' GROUP BY 1 ORDER BY 1`

| column | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding |
|---|---:|---:|---:|---:|---:|
| row groups that must be read | 7 of 53 | 7 of 53 | 7 of 392 | 7 of 392 | 7 of 392 |
| tpep_pickup_datetime (MB) | 38.9 | 32.4 | 4.3 | 2.7 | 0.8 |
| PULocationID (MB) | 7.4 | 7.4 | 1.1 | 0.8 | 0.8 |
| trip_distance (MB) | 11.1 | 11.1 | 1.6 | 1.5 | 1.5 |

**month** — `SELECT payment_type, count(*), sum(total_amount) FROM S WHERE tpep_pickup_datetime >= '2025-10-01' AND tpep_pickup_datetime < '2025-11-01' GROUP BY 1 ORDER BY 1`

| column | S0 legacy | S1 types | S2 layout | S3 codec | S4 encoding |
|---|---:|---:|---:|---:|---:|
| row groups that must be read | 8 of 53 | 8 of 53 | 33 of 392 | 33 of 392 | 33 of 392 |
| tpep_pickup_datetime (MB) | 40.0 | 33.6 | 18.4 | 11.6 | 3.5 |
| payment_type (MB) | 1.2 | 1.2 | 0.0 | 0.0 | 0.0 |
| total_amount (MB) | 13.7 | 13.7 | 8.7 | 8.1 | 8.1 |

## Same answers

Integers and exact (DECIMAL) sums must be equal; a float sum may differ in its last digits, because DuckDB adds floats in whatever order its threads finish (the legacy store alone does that from one run to the next), so floats are compared by their largest relative difference.

- day: integers and exact sums IDENTICAL on every step; floats within a relative 1.1e-14
- day, column cast: integers and exact sums IDENTICAL on every step; floats within a relative 1.1e-14
- day, cast to date: integers and exact sums IDENTICAL on every step; floats within a relative 1.1e-14
- week: integers and exact sums IDENTICAL on every step; floats within a relative 9.8e-15
- month: integers and exact sums IDENTICAL on every step; floats within a relative 4.1e-14
- year: integers and exact sums IDENTICAL on every step; floats within a relative 6.1e-13
- year, exact sum: integers and exact sums IDENTICAL on every step
