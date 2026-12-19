#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Check the tile's numbers against a direct query over every CSV (slow path, a few seconds).

    python verify_against_full_scan.py

Reads all the files in one DuckDB query, written separately from the tile's own
scan (decimal arithmetic, no cache), and compares every figure and every day.
"""
import json
import subprocess
import sys
from pathlib import Path

import duckdb

import fares_tile as ft

here = Path(__file__).resolve().parent
tile = json.loads(subprocess.run([sys.executable, str(here / "fares_tile.py"), "--format", "json"],
                                 check=True, capture_output=True, text=True).stdout)
con = duckdb.connect()
src = f"read_csv('{ft.DEFAULT_DATA}/yellow_tripdata_*.csv', types={{'fare_amount': 'DECIMAL(18,2)'}})"
good = f"year(tpep_pickup_datetime) = {ft.DEFAULT_YEAR} AND fare_amount > 0 AND fare_amount <= {ft.MAX_FARE}"
n, avg, raw_n, raw_avg = con.execute(
    f"SELECT count(*) FILTER (WHERE {good}), round(avg(fare_amount) FILTER (WHERE {good}), 2),"
    f" count(*) FILTER (WHERE year(tpep_pickup_datetime) = {ft.DEFAULT_YEAR}),"
    f" round(avg(fare_amount) FILTER (WHERE year(tpep_pickup_datetime) = {ft.DEFAULT_YEAR}), 2) FROM {src}").fetchone()
days = con.execute(
    f"SELECT strftime(CAST(tpep_pickup_datetime AS DATE), '%Y-%m-%d'), count(*), round(avg(fare_amount), 2)"
    f" FROM {src} WHERE {good} GROUP BY 1 ORDER BY 1").fetchall()

bad = []
for what, a, b in (("trips", tile["trips"], n), ("avg_fare", tile["avg_fare"], float(avg)),
                   ("all_rows", tile["all_rows"], raw_n), ("avg_fare_all_rows", tile["avg_fare_all_rows"], float(raw_avg)),
                   ("number of days", len(tile["days"]), len(days))):
    print(f"{what:20s} tile {a!s:>14}   full scan {b!s:>14}   {'ok' if a == b else 'DIFFERENT'}")
    if a != b:
        bad.append(what)
for t, (d, cnt, a) in zip(tile["days"], days):
    if (t["date"], t["trips"], t["avg_fare"]) != (d, cnt, float(a)):
        bad.append(d)
        print("DIFFERENT day:", t, (d, cnt, float(a)))
print("every day agrees" if not bad else f"{len(bad)} differences")
sys.exit(1 if bad else 0)
