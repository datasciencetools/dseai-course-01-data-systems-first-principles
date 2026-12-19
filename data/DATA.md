# DSEAI · data · the NYC TLC trip records

**Source:** the New York City Taxi and Limousine Commission (TLC), *TLC Trip Record Data* —
https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page (the files are served from
`https://d37ci6vzurychx.cloudfront.net/trip-data/`, the location that page links). Data dictionary (yellow taxis):
https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf

**Nothing of it is stored in this repository.** `get_data.py` downloads it from the city and checks every file's size
and SHA-256 against the files the videos were made from (2025: downloaded 2026-11-28; 2021 to 2024: 2026-11-29; all
60 fetched again from the city and matched on 2026-11-30). A file that differs is refused: the
TLC states that it may republish ("there may be minor changes in the near future to standardize the parquet schema
across all years and datasets"), and the lessons' numbers were measured on the recorded bytes.

## The terms (read on the TLC's page, 2026-11-29)

The TLC's page states no licence or terms of use for the trip records. What it says of them, verbatim:
- "The trip data was not created by the TLC, and TLC makes no representations as to the accuracy of these data."
- the records "were collected and provided to the NYC Taxi and Limousine Commission (TLC) by technology providers";
- "Trip data is published monthly on this website, typically with a two-month delay to allow time for full vendor
  submissions."

The site's general terms are NYC.gov's: https://www.nyc.gov/main/terms-of-use (they disclaim warranties "with respect
to the quality, content, accuracy, completeness"). The records are also published on NYC Open Data, whose principle is
that the city's data is "open by default". `[VERIFY: the course owner confirms the terms before publication.]`
This course downloads the data from the city at run time and does not redistribute it.

## What the lessons use

| Files | Lessons | `get_data.py` |
| --- | --- | --- |
| `yellow_tripdata_2025-01 … 12.parquet` (12 files, 829,973,299 bytes, 48,722,602 trips, 20 columns) | full mode of lessons 1 to 4, 6, 7, 9, 10, 11, 13 and 16; lessons 5, 8, 12 and 15 read them among the five years, below; lesson 14 reads 2021 alone, below | `python data/get_data.py` |
| `yellow_tripdata_2025-07.parquet` (66,943,728 bytes, 3,898,963 trips) | sample mode of lessons 1 to 4, 6, 7, 9, 11, 13 and 16; lessons 5, 8, 10, 12, 14 and 15 have a sample of their own, below | `--sample` |
| the CSV export of those files — one CSV a month, every column, written by DuckDB 2.0.1 (`COPY … (FORMAT csv, HEADER)`): 5,090,707,349 bytes for the year, 406,565,644 for July | 1 and 3 ("the vendor's export") | `--csv` (with the plain run or plain `--sample` only) |
| `taxi_zone_lookup.csv` (the zones' names) | 7 and 10 | always |
| `yellow_tripdata_2021-01 … 2025-12.parquet` — FIVE years, 60 files, 3,253,399,022 bytes, 198,762,954 trips (2021 to 2024 alone: 48 files, 2,423,425,723 bytes, 150,040,352 trips), into `yellow-2021/ … yellow-2025/` | full mode of 5, 8, 12 and 15 | `python data/get_data.py --years 2021-2025` |
| `yellow_tripdata_2021-01 … 12.parquet` — the year 2021 alone, 12 files, 479,580,729 bytes, 30,904,308 trips, into `yellow-2021/` | full mode of 14 | `python data/get_data.py --years 2021` |
| the sample **five-years**: six of those files, whole — 2021-09, 2022-01, 2023-02, 2024-07, 2025-07, 2025-12 (324,958,331 bytes, 19,622,551 trips), into `sample-five-years/yellow-<year>/` | sample mode of 5, 12 and 15; and of 10, which reads only its two files of 2025 (July and December, 140.6 MB) | `--sample five-years` |
| the sample **summer-2021**: three of those files, whole — 2021-06, 2021-07, 2021-08 (131,195,189 bytes, 8,444,767 trips): the file before July 2021's, July's, the one after, into `sample-summer-2021/yellow-2021/` | sample mode of 8 (and its lab's tests) and of 14 | `--sample summer-2021` |

**`--years`** takes any years recorded in `get_data.py` (`2021-2025`, `2023,2025`, `2024`); each goes to
`yellow-<year>/`. **`--sample NAME`** fetches a named sample — a short list of the city's own monthly files, whole,
never a cut or a re-write of them — into its own folder, so that one lesson's sample never changes another's:
`july` (plain `--sample`: `sample/`), `five-years` (`sample-five-years/`) and `summer-2021` (`sample-summer-2021/`).
A file already fetched for another request is copied, not downloaded twice; a monthly file that is not in a
sample's list is removed from that sample's folder (a lesson reads its sample by the folder); a transfer cut short
is tried again, and is never reported as a republished file. A lesson with a sample of its own names
it on its page, and its notebook's CONFIG cell fetches it.

**Why these six files for `five-years`.** Lesson 5 asks for December 2025 over five years of monthly files and finds
four kinds of file. The sample holds each kind: 2022-01 and 2025-07 (their footers rule them out), 2023-02 and
2024-07 (written with no min/max on the pickup time), 2021-09 (one row group whose range a trip dated 2098
stretches past December 2025) and 2025-12 itself. One delivered file of each year, so the schema drift across
years is in it too. Its counts are the sample's (6 files, not 60), never the video's.

**Why these three files for `summer-2021`.** Lesson 8 asks which trips of July 2021 are in July's file. The sample
is that file with its two neighbours: July's trips that arrived a file late are in August's, and June's file shows
the same from the other side. Lesson 14 uses the same three files — the file before July's, July's, and the late one
(its page says what each is for). Its counts are the sample's (3 files, not 60 or 12), never the video's.

**The CSV is OUR export of the TLC's Parquet files** — the TLC publishes Parquet. "The vendor sends a CSV" is lesson 1's
story of a fleet, not a claim about the TLC.

## The oddities the lessons find (2025 yellow trips; each printed by a lesson notebook)

- **Stray dates:** 8 trips dated 2007 to 2009 (lesson 2, cell `strays`); they widen six row groups' min/max, so a
  one-day filter opens groups that hold nothing of that day. 29 pickups lie outside 2025 in all; 21 of them are New
  Year's Eve 2024 in January's file (a day early, not nonsense). 185 pickups of 2025 sit in another month's file
  (lesson 1, cell `mess`).
- **Negative fares:** 2,848,620 rows (5.8 %) have a negative fare (lesson 1, cell `mess`); the six AI agents' runs
  chose five different rules for negative and huge fares, which moves the average fare by $1.73. Why they exist is not claimed here.
- **Huge fares:** five fares from $46,263.88 to $863,372.12.
- **Codes with meaning:** `payment_type` 0 is a "Flex Fare trip" in the dictionary; such rows often have no passenger
  count. `RatecodeID` 99 = null/unknown.
- **Schema drift across years:** January 2022 and January 2025 differ (a re-cased column `Airport_fee`, six type
  changes, the new `cbd_congestion_fee` — "Per-trip charge for MTA's Congestion Relief Zone starting Jan. 5, 2025").
- **Writer:** "parquet-cpp-arrow version 16.1.0"; ZSTD; 4 or 5 row groups a file of up to 1,048,576 rows.

## The oddities of the five years, 2021 to 2025 (lesson 5; each printed by its notebook)

- **Footers that say nothing:** the 18 files of 2023-02 to 2024-07 carry no minimum or maximum on the pickup time
  (cell `why`; their writers, parquet-cpp-arrow 8.0.0 to 14.0.2, are listed in `why_no_range_writers`). No reader
  can rule them out from their footers.
- **Strays across decades:** 967 trips are dated outside 2021–2025 — 2001 to 2020, and 2026, 2028, 2029, 2070 and
  2098 (cell `table`). Four files of 2021 (06, 08, 09, 12) are ONE row group each, and such a trip stretches the
  group's range past December 2025.
- **One row group a file** from January 2021 through July 2023 (31 files; 3 to 5 a file later); 146 row groups in
  the 60 files.
- **Schema drift:** `airport_fee` (2021, 2022 and part of 2023) or `Airport_fee` (from 2023 on); `VendorID` is
  int64 and `passenger_count` a double through part of 2023, then int32 and int64; `cbd_congestion_fee` only in 2025.
  Read the folder with `union_by_name = true`.

## The dictionary's own words (selected)

- `tip_amount`: "This field is automatically populated for credit card tips. Cash tips are not included."
- `total_amount`: "The total amount charged to passengers. Does not include cash tips."
- `payment_type`: "0 = Flex Fare trip 1 = Credit card 2 = Cash 3 = No charge 4 = Dispute 5 = Unknown 6 = Voided trip"
