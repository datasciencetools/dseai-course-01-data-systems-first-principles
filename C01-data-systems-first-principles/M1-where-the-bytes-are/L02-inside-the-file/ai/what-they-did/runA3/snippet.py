# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pandas as pd

DATA = "/data/tlc/yellow-2025/"
DAY = "2025-07-04"  # change this and rerun

start = pd.Timestamp(DAY)
end = start + pd.Timedelta(days=1)

# Read the whole folder, not just the month's file: a monthly file also holds a few
# trips picked up on neighbouring days, so a day near a month's edge is split across
# two files. The filter is applied while reading, so only that day's rows load.
df = pd.read_parquet(
    DATA,
    columns=["tpep_pickup_datetime", "payment_type", "tip_amount", "total_amount"],
    filters=[("tpep_pickup_datetime", ">=", start), ("tpep_pickup_datetime", "<", end)],
)

# Rows with a negative total are reversal records (a refund/void of a trip that is
# also in the file as a positive row), not extra trips: leave them out of the counts.
reversals = df["total_amount"] < 0
trips = df[~reversals]

# Codes from the TLC yellow-taxi data dictionary (2025 edition).
labels = {0: "Flex fare / not recorded", 1: "Credit card", 2: "Cash", 3: "No charge",
          4: "Dispute", 5: "Unknown", 6: "Voided trip"}

out = (
    trips.groupby("payment_type")
    .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
    .assign(reversal_rows_dropped=df[reversals].groupby("payment_type").size())
    .fillna({"reversal_rows_dropped": 0})
    .astype({"reversal_rows_dropped": int})
)
out.insert(0, "payment", out.index.map(labels))
out["avg_tip"] = out["avg_tip"].round(2)

print(f"{DAY}: {len(trips):,} trips ({reversals.sum():,} reversal rows dropped)")
print(out.to_string())
