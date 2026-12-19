> DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

Hi Sam,

Here's the snippet (`snippet.py`). Change `DAY` and rerun. It takes about a second and stays well under 0.5 GB of memory.

```python
import pandas as pd

DATA_DIR = "/data/tlc/yellow-2025/"
DAY = "2025-07-04"   # change this and rerun

start = pd.Timestamp(DAY)
end = start + pd.Timedelta(days=1)

trips = pd.read_parquet(
    DATA_DIR,
    columns=["tpep_pickup_datetime", "payment_type", "tip_amount"],
    filters=[("tpep_pickup_datetime", ">=", start),
             ("tpep_pickup_datetime", "<", end)],
)

PAYMENT = {0: "Flex fare / not recorded", 1: "Credit card", 2: "Cash",
           3: "No charge", 4: "Dispute", 5: "Unknown", 6: "Voided trip"}

summary = (
    trips.groupby("payment_type")
         .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
         .assign(payment=lambda d: d.index.map(PAYMENT))
         .loc[:, ["payment", "trips", "avg_tip"]]
         .round({"avg_tip": 2})
)
print(f"{DAY}: {len(trips):,} trips by pickup time")
print(summary.to_string())
```

For 4 July 2025:

| payment_type | payment | trips | avg_tip ($) |
|---|---|---:|---:|
| 0 | Flex fare / not recorded | 34,221 | 0.17 |
| 1 | Credit card | 40,780 | 4.34 |
| 2 | Cash | 9,564 | 0.00 |
| 3 | No charge | 686 | 0.03 |
| 4 | Dispute | 2,934 | 0.00 |
| | **Total** | **88,185** | |

I checked these numbers against an independent DuckDB query over all twelve files, and they match.

**Before you use these numbers, a few things to know:**

1. **The snippet reads the whole folder, not just the month's file.** Each monthly file is mostly that month's pickups, but not entirely. For example, the August file contains 15 pickups from 31 July, and every file has a few stray ones (some dated 2009). 4 July happens to be entirely in the July file. Days near a month boundary are not, and reading only one file would miss a few trips without any error. The filter is applied as the data is read, so reading the whole folder costs very little.
2. **Only the credit-card average is a real tip figure.** The TLC records card tips automatically, but cash tips are generally not recorded, so a cash average of $0.00 means "unknown", not "cash riders don't tip". Comparing tips across payment types will mostly reflect what gets recorded, not how people tip.
3. **Payment type 0 is large: 39% of the day's trips.** The 2025 data dictionary lists it as "Flex Fare". These rows also have no passenger count or rate code. Their $0.17 average is therefore not comparable to the others. Depending on your question, you may want to drop or flag them rather than read them as a payment method.
4. **The average includes zero tips.** $4.34 is the mean over all card trips, including the people who didn't tip. If you want "how much do tippers tip" or a tip *rate*, you'd use `tip_amount / fare_amount` or filter `tip_amount > 0`. I can adjust the snippet for either.
5. Small details: times are local NYC time with no timezone attached, so `DAY` means the local calendar day. There is one negative tip (−$1.00, no-charge) on that day. I left it in, and it doesn't change the rounded figure.

Shout if you'd like a version that takes a date range or returns the table for several days at once.
