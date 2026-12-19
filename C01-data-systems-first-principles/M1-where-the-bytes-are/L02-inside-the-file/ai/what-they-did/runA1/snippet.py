# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pandas as pd

DATA = "/data/tlc/yellow-2025/"
DAY = "2025-07-04"  # change this and rerun

# TLC data dictionary codes for payment_type
PAYMENT = {0: "Flex Fare / not recorded", 1: "Credit card", 2: "Cash", 3: "No charge",
           4: "Dispute", 5: "Unknown", 6: "Voided trip"}

start = pd.Timestamp(DAY)
end = start + pd.Timedelta(days=1)

# Read the whole folder, not just the month's file: a few trips land in the
# neighbouring month's file. The filter is pushed down, so only that day is loaded.
trips = pd.read_parquet(
    DATA,
    columns=["tpep_pickup_datetime", "payment_type", "tip_amount"],
    filters=[("tpep_pickup_datetime", ">=", start), ("tpep_pickup_datetime", "<", end)],
)

summary = (
    trips.groupby("payment_type")
    .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
    .assign(payment=lambda d: d.index.map(PAYMENT))
    .loc[:, ["payment", "trips", "avg_tip"]]
    .round({"avg_tip": 2})
)
print(f"{DAY}: {len(trips):,} trips")
print(summary.to_string())
