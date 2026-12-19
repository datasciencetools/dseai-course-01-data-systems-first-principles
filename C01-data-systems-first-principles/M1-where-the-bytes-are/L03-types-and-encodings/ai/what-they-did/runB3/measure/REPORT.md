> DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

## Bytes STORED, per column (the whole year: column chunks' compressed bytes, summed over all row groups of all files; MB = 10^6 bytes)

Each change's column is the measured difference between two full-year builds that differ by that change alone, in this order: types → sort by pickup → one row group a day → zstd → per-column encodings → blank rows apart inside a day → small footer (negative = saved; the footer step moves column bytes too: a page header carries its page's statistics).

| column | old store MB | new store MB | change | types | sort | day groups | zstd | encodings | blank rows apart | small footer |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| VendorID | 10.35 | 6.77 | -35% | -0.04 | 1.12 | 0.03 | -4.53 | 0.00 | -0.10 | -0.07 |
| tpep_pickup_datetime | 257.81 | 26.98 | -90% | -40.93 | -60.34 | 28.45 | -81.71 | -83.14 | 6.84 | 0.00 |
| tpep_dropoff_datetime | 266.81 | 138.79 | -48% | -45.05 | -21.60 | 3.81 | -49.18 | -20.62 | 4.61 | 0.00 |
| passenger_count | 10.93 | 7.47 | -32% | -0.03 | 8.40 | -0.11 | -4.81 | 0.00 | -6.84 | -0.06 |
| trip_distance | 73.70 | 64.77 | -12% | -0.09 | 0.30 | 2.02 | -6.05 | -4.74 | -0.30 | -0.07 |
| RatecodeID | 5.96 | 4.36 | -27% | -0.03 | 8.68 | 0.04 | -3.74 | 0.00 | -6.49 | -0.06 |
| store_and_fwd_flag | 0.44 | 0.44 | -0% | 0.00 | 7.00 | 0.02 | -1.03 | 0.00 | -5.96 | -0.02 |
| PULocationID | 49.31 | 36.18 | -27% | -0.04 | 0.38 | -0.29 | -12.66 | 0.00 | -0.45 | -0.07 |
| DOLocationID | 53.33 | 38.83 | -27% | -0.04 | 0.25 | -4.06 | -10.42 | 0.00 | -0.15 | -0.07 |
| payment_type | 8.01 | 5.23 | -35% | -0.04 | 9.37 | 0.05 | -6.00 | 0.00 | -6.08 | -0.07 |
| fare_amount | 72.92 | 61.39 | -16% | -0.20 | 9.82 | 2.69 | -16.01 | 0.00 | -7.76 | -0.07 |
| extra | 16.30 | 12.46 | -24% | -0.04 | 5.82 | 0.12 | -6.74 | 0.00 | -2.93 | -0.07 |
| mta_tax | 3.69 | 2.56 | -30% | -0.04 | 0.55 | -0.12 | -1.24 | 0.00 | -0.20 | -0.07 |
| tip_amount | 58.43 | 45.93 | -21% | -0.09 | 5.95 | 1.47 | -13.13 | -2.59 | -4.04 | -0.07 |
| tolls_amount | 9.81 | 6.11 | -38% | -0.05 | 0.28 | -0.71 | -3.10 | 0.00 | -0.04 | -0.07 |
| improvement_surcharge | 3.59 | 2.68 | -25% | -0.04 | 0.69 | 0.03 | -1.31 | 0.00 | -0.20 | -0.07 |
| total_amount | 87.83 | 85.95 | -2% | -0.59 | 1.24 | 6.71 | -6.66 | 0.00 | -2.52 | -0.07 |
| congestion_surcharge | 6.33 | 4.31 | -32% | -0.03 | 8.23 | 0.01 | -3.54 | 0.00 | -6.63 | -0.06 |
| Airport_fee | 5.95 | 4.12 | -31% | -0.03 | 8.59 | 0.01 | -3.88 | 0.00 | -6.45 | -0.06 |
| cbd_congestion_fee | 11.93 | 6.94 | -42% | -0.04 | 0.19 | 0.01 | -5.04 | 0.00 | -0.03 | -0.07 |
| **all columns** | **1,013.43** | **562.27** | **-45%** | **-87.44** | **-5.08** | **40.18** | **-240.77** | **-111.09** | **-45.73** | **-1.23** |
| **files on disk** (with footers) | **1,013.67** | **562.92** | **-44%** | **-87.53** | **-5.08** | **40.93** | **-240.77** | **-111.11** | **-45.73** | **-1.46** |

Row groups: old 53, new 392. Footer and other non-column bytes: old 241,313, new 647,071.

## Bytes READ by DuckDB, per column

One query per column, `SELECT min(col) FROM store [WHERE pickup in one day]`, bytes measured with the process's read counter (includes the files' footers and, for the one-day query, the pickup column the filter needs). Baseline with no column but the filter: one day `count(*)` old 40,010,452 B, new 864,192 B; whole year `count(*)` old 1,572,975 B, new 786,535 B.

| column | one day, old MB | one day, new MB | change | whole year, old MB | whole year, new MB | change |
|---|--:|--:|--:|--:|--:|--:|
| VendorID | 41.60 | 0.88 | -98% | 11.93 | 7.55 | -37% |
| tpep_pickup_datetime | 40.01 | 0.86 | -98% | 259.38 | 27.76 | -89% |
| tpep_dropoff_datetime | 79.83 | 1.27 | -98% | 268.38 | 139.57 | -48% |
| passenger_count | 41.90 | 0.89 | -98% | 12.51 | 8.26 | -34% |
| trip_distance | 51.07 | 1.05 | -98% | 75.27 | 65.55 | -13% |
| RatecodeID | 41.06 | 0.88 | -98% | 7.53 | 5.15 | -32% |
| store_and_fwd_flag | 40.07 | 0.87 | -98% | 2.01 | 1.22 | -39% |
| PULocationID | 47.38 | 0.97 | -98% | 50.89 | 36.97 | -27% |
| DOLocationID | 48.02 | 0.98 | -98% | 54.90 | 39.62 | -28% |
| payment_type | 41.38 | 0.88 | -98% | 9.58 | 6.02 | -37% |
| fare_amount | 50.62 | 1.04 | -98% | 74.50 | 62.17 | -17% |
| extra | 42.77 | 0.90 | -98% | 17.87 | 13.25 | -26% |
| mta_tax | 40.63 | 0.87 | -98% | 5.26 | 3.35 | -36% |
| tip_amount | 49.68 | 1.00 | -98% | 60.00 | 46.72 | -22% |
| tolls_amount | 41.54 | 0.88 | -98% | 11.39 | 6.89 | -39% |
| improvement_surcharge | 40.62 | 0.87 | -98% | 5.16 | 3.47 | -33% |
| total_amount | 53.15 | 1.12 | -98% | 89.40 | 86.74 | -3% |
| congestion_surcharge | 41.11 | 0.88 | -98% | 7.90 | 5.09 | -36% |
| Airport_fee | 41.07 | 0.88 | -98% | 7.52 | 4.91 | -35% |
| cbd_congestion_fee | 41.86 | 0.89 | -98% | 13.50 | 7.73 | -43% |

## The analysts' questions: bytes read and time, at every step

Bytes: the median of 3 runs is not needed — the count is the same every run (all three are in measure/store_*.json). Seconds: median of 3, warm page cache, 8 threads.

| question | old | types | +sort | +day groups | +zstd | +encodings | +blank rows apart | new (+small footer) |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| day: trips, fares, tips (MB) | 60.29 | 53.75 | 34.14 | 2.55 | 2.31 | 2.07 | 2.06 | 1.18 |
| day: the trips themselves (5 columns) (MB) | 105.82 | 92.16 | 59.96 | 3.24 | 2.84 | 2.54 | 2.55 | 1.69 |
| week: trips and takings a day (MB) | 51.50 | 45.38 | 22.86 | 6.80 | 5.24 | 3.66 | 3.75 | 2.87 |
| month: trips and distance by pickup zone (MB) | 84.49 | 75.30 | 46.97 | 28.77 | 20.15 | 12.52 | 13.44 | 12.40 |
| year: trips a month (MB) | 259.38 | 218.45 | 158.11 | 186.56 | 104.95 | 21.81 | 28.64 | 27.76 |
| day: trips, fares, tips (s) | 0.267 | 0.063 | 0.027 | 0.034 | 0.041 | 0.027 | 0.008 | 0.007 |
| day: the trips themselves (5 columns) (s) | 0.549 | 0.435 | 0.399 | 0.400 | 0.533 | 0.469 | 0.198 | 0.199 |
| week: trips and takings a day (s) | 0.319 | 0.056 | 0.039 | 0.041 | 0.031 | 0.041 | 0.010 | 0.010 |
| month: trips and distance by pickup zone (s) | 0.290 | 0.064 | 0.069 | 0.056 | 0.062 | 0.098 | 0.017 | 0.019 |
| year: trips a month (s) | 2.076 | 0.291 | 0.263 | 0.273 | 0.374 | 0.280 | 0.087 | 0.088 |

## Row groups and footer: the alternatives measured (whole year, the new types, zstd and encodings; time order unless said)

| variant | row groups | store MB | day: trips, fares, tips MB | day: the trips themselves (5 columns) MB | week: trips and takings a day MB | month: trips and distance by pickup zone MB | year: trips a month MB |
|---|--:|--:|--:|--:|--:|--:|--:|
| 65,536 rows a group, all statistics, page index | 749 | 614.24 | 3.40 | 4.36 | 4.95 | 13.74 | 22.87 |
| 131,072 rows, all statistics, page index | 377 | 607.80 | 2.54 | 3.37 | 3.94 | 12.79 | 21.86 |
| 262,144 rows, all statistics, page index | 191 | 606.02 | 1.57 | 2.24 | 2.91 | 11.83 | 20.86 |
| 524,288 rows, all statistics, page index | 98 | 607.89 | 1.50 | 2.37 | 2.91 | 11.86 | 20.98 |
| one a day, all statistics, page index | 392 | 610.31 | 2.19 | 2.66 | 3.78 | 12.67 | 21.88 |
| one a day, all statistics, no page index | 392 | 610.10 | 2.07 | 2.54 | 3.66 | 12.56 | 21.81 |
| 65,536 rows, small footer | 749 | 611.98 | 3.44 | 5.10 | 4.63 | 14.74 | 22.28 |
| 131,072 rows, small footer | 377 | 606.10 | 3.05 | 6.47 | 3.74 | 13.21 | 20.94 |
| 262,144 rows, small footer | 191 | 604.52 | 5.20 | 10.44 | 4.26 | 14.15 | 20.92 |
| one a day, small footer, time order inside a day | 392 | 608.58 | 1.19 | 1.66 | 2.78 | 11.82 | 20.93 |
| one a day, small footer, rate code, payment type, vendor, then time inside a day | 392 | 541.67 | 1.20 | 1.72 | 3.26 | 14.07 | 49.62 |
| **one a day, small footer, blank rows apart, then time inside a day (chosen)** | 392 | 562.92 | 1.18 | 1.69 | 2.87 | 12.40 | 27.76 |

## Same answers on both stores

- day: trips, fares, tips: 1 rows; counts and keys identical; floating results differ by at most 4.2e-14 relative (the old store sums float64s, the new one sums exact decimals)
- day: the trips themselves (5 columns): 145063 rows; identical
- week: trips and takings a day: 7 rows; counts and keys identical; floating results differ by at most 2.2e-14 relative (the old store sums float64s, the new one sums exact decimals)
- month: trips and distance by pickup zone: 259 rows; counts and keys identical; floating results differ by at most 7.9e-15 relative (the old store sums float64s, the new one sums exact decimals)
- year: trips a month: 12 rows; identical
