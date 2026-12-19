# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Bytes read by the two queries on a table: the dashboard for EVERY day of 2025, the airport page once.

    python measure.py TABLE [TABLE ...]       (a file = asked as of the old table; a folder = one sub-folder per pickup day)
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import queries  # noqa: E402
from countingfs import CountingFS  # noqa: E402

OLD = queries.OLD


counted = queries.counted


def run(table: str) -> dict:
    t = os.path.abspath(table)
    if os.path.isdir(t):                       # a new layout, one folder per pickup day
        dash, air_fn = queries.dashboard, queries.airport
    else:                                      # a single file: asked as of the old table
        dash, air_fn = queries.dashboard_old, queries.airport_old
    days = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    per_day = np.array([counted(dash, d.strftime("%Y-%m-%d"), table=t)[1] for d in days])
    jul4 = counted(dash, "2025-07-04", table=t)[1]
    air = counted(air_fn, 132, 2025, table=t)[1]
    return dict(table=table, jul4=jul4, day_mean=per_day.mean(), day_min=per_day.min(), day_max=per_day.max(),
                airport=air, per_day_total=500 * per_day.mean() + 50 * air)


if __name__ == "__main__":
    for t in sys.argv[1:]:
        r = run(t)
        print(f"{r['table']}\n  dashboard 4 Jul: {r['jul4']:>14,}   any day: mean {r['day_mean']:>12,.0f}  "
              f"min {r['day_min']:>12,}  max {r['day_max']:>12,}\n  airport:         {r['airport']:>14,}\n"
              f"  a day of use (500 dashboards at the mean day + 50 airport pages): {r['per_day_total']:>16,.0f}",
              flush=True)
