# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pandas as pd

DATA_DIR = "/data/tlc/yellow-2025/"
DAY = "2025-07-04"   # change this and rerun

start = pd.Timestamp(DAY)
end = start + pd.Timedelta(days=1)

# Read the whole folder, not just the July file: a few trips land in the next
# month's file. The filter is pushed into the Parquet read, so only the
# matching rows and the three columns we need are loaded.
trips = pd.read_parquet(
    DATA_DIR,
    columns=["tpep_pickup_datetime", "payment_type", "tip_amount"],
    filters=[("tpep_pickup_datetime", ">=", start),
             ("tpep_pickup_datetime", "<", end)],
)

# TLC data dictionary codes (0 = "Flex Fare" in the 2025 dictionary; in practice
# these rows have no passenger count or rate code either).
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
