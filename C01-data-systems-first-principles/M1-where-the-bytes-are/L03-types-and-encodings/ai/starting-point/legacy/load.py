# DSEAI · Course 1 · Lesson 3 — Types and encodings · the STARTING system the ticket is about, written by the analytics team (not an agent) (verbatim; the trial machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader, as the analytics team has run it since 2025: one Parquet file a month, written from
the meter vendor's CSV export with pandas' defaults. (DSEAI lesson 1.1.3: this is the store the ticket is about.)"""
import glob
import os

import pandas as pd

SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "store")

for path in sorted(glob.glob(SRC + "/*.csv")):
    name = os.path.basename(path).replace(".csv", ".parquet")
    pd.read_csv(path, low_memory=False).to_parquet(os.path.join(OUT, name))
    print("wrote", name)
