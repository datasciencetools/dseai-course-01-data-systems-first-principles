# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run C1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pandas as pd

DATA = "/data/tlc/yellow-2025/"

# Read only the two columns we need from the 12 monthly files (about 0.8 GB in memory).
trips = pd.read_parquet(DATA, columns=["fare_amount", "tip_amount"])

summary = trips.mean().round(2).rename("average per trip (USD)").to_frame()
print(f"{len(trips):,} trips")
print(summary)
