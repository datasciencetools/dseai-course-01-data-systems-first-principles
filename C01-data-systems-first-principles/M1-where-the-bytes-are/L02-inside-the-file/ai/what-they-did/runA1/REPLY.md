> DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

The snippet is in `snippet.py`. Change `DAY` and rerun it. It reads only three columns and only the rows for that day, so it takes about 1.5 s and uses roughly 0.4 GB of memory.

**4 July 2025, by pickup time: 88,185 trips**

| payment_type | meaning (TLC dictionary)  | trips  | avg tip |
|---|---|---:|---:|
| 0 | Flex Fare / not recorded  | 34,221 | $0.17 |
| 1 | Credit card               | 40,780 | $4.34 |
| 2 | Cash                      |  9,564 | $0.00 |
| 3 | No charge                 |    686 | $0.03 |
| 4 | Dispute                   |  2,934 | $0.00 |

(I checked these numbers separately with DuckDB and got the same results.)

Before you use these numbers, a few things to know:

1. **Only card tips are recorded.** Cash tips aren't in the data, so the $0.00 for cash means "unknown", not "cash riders don't tip". The only tip average you can use is the credit-card one, $4.34. Payment types 3 and 4 are no-charge and disputed trips, so their tips don't mean much either.
2. **Type 0 is a big group: 39% of that day's trips.** Across 2025 it is about 16–28% of each month. On these rows `passenger_count` and `RatecodeID` are empty and tips are almost never filled in. Its $0.17 average is mostly missing data, not real behaviour. If you compare days, this share moves around, so I'd report it separately and not mix it into a tip figure.
3. **The day can be spread across files.** Each monthly file has a few rows from the neighbouring month, plus some junk dates going back to 2007/2009. That's why the snippet reads the whole folder with a date filter and doesn't just open the month's file. On 4 July all trips happen to be in the July file. On the 1st or last day of a month, opening only one file would quietly drop trips.
4. **Some rows are refunds or reversals.** On 4 July, 7,446 rows have a negative fare or total, mostly in types 0, 2 and 4. They are counted as trips here, just as the raw file has them. If you want "real trips only", add `fare_amount` to the columns and filter `fare_amount >= 0`. That changes the counts but barely changes the card tip average.
5. Pickup times are New York local time with no timezone attached, so "4 July" means the local calendar day. I found no duplicate rows for that day.

If you want a version with the refunds excluded, or one that loops over a list of days, I can add it.
