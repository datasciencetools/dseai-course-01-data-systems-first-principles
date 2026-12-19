# DSEAI · Course 1 · Lesson 3 — Types and encodings · lab/legacy_load.py, the STARTING loader
"""The trips store's loader, as the analytics team ran it (the lesson's legacy loader, ai/starting-point/legacy/load.py,
made a function): one Parquet file a month from the vendor's CSV, with pandas' defaults — so the times become TEXT.

    from legacy_load import load
    load(csv_dir, out_dir)
"""
import glob
import os

import pandas as pd


def load(csv_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for path in sorted(glob.glob(os.path.join(csv_dir, "*.csv"))):
        name = os.path.basename(path).replace(".csv", ".parquet")
        pd.read_csv(path, low_memory=False).to_parquet(os.path.join(out_dir, name))
