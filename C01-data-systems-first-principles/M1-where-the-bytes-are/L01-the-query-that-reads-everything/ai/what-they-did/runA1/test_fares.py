#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Tests for fares.py on small hand-countable files. Run: python test_fares.py

Everything is written under ./test-work/ (removed at the start of each run); the real data
folder is not touched.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fares  # noqa: E402

WORK = HERE / "test-work"
HEAD = "VendorID,tpep_pickup_datetime,tpep_dropoff_datetime,fare_amount,total_amount\n"
OLD = time.time() - 3600


def put(folder: Path, name: str, rows, age_ok=True, head=HEAD):
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    p.write_text(head + "".join(f"1,{d},{d},{f},0\n" for d, f in rows))
    if age_ok:
        os.utime(p, (OLD, OLD))
    return p


def run(data, cache, rule="valid"):
    entries, warnings = fares.gather(data, cache)
    return fares.combine(entries, 2025, rule), warnings


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    data, cache = WORK / "data", WORK / "cache"

    # 1. the counting rule, by hand
    put(data, "t_2025-01.csv", [
        ("2025-01-01 08:00:00", "10.00"), ("2025-01-01 09:00:00", "20.00"),
        ("2025-01-01 10:00:00", "-20.00"),          # a reversal: set aside
        ("2025-01-02 23:59:59", "0.10"), ("2025-01-02 00:00:00", "0.20"),
        ("2025-01-02 12:00:00", "863372.12"),       # a meter error: set aside
        ("2024-12-31 23:59:00", "50.00"),           # outside the year
        ("2025-01-03 12:00:00", ""),                # no fare
    ])
    res, warn = run(data, cache)
    assert warn == [], warn
    assert res["trips"] == 4 and res["avg_fare"] == 7.58, res          # 30.30 / 4 = 7.575
    assert res["days"][0] == {"date": "2025-01-01", "trips": 2, "avg_fare": 15.0}, res["days"]
    assert res["days"][1] == {"date": "2025-01-02", "trips": 2, "avg_fare": 0.15}, res["days"]
    assert res["days"][2] == {"date": "2025-01-03", "trips": 0, "avg_fare": None}, res["days"]
    s = res["set_aside"]
    assert (s["negative_fare_rows"], s["over_cap_rows"], s["no_fare_rows"], s["outside_year_rows"]) == (1, 1, 1, 1), s
    raw, _ = run(data, cache, "all")
    assert raw["trips"] == 6 and raw["avg_fare"] == round((10 + 20 - 20 + .1 + .2 + 863372.12) / 6, 2), raw
    print("ok 1  the rule, by hand")

    # 2. a second call reads no CSV
    scans = []
    real_scan = fares.scan_file
    fares.scan_file = lambda p, c: (scans.append(p.name), real_scan(p, c))[1]
    run(data, cache)
    assert scans == [], scans
    print("ok 2  an unchanged folder is answered from the cache")

    # 3. a new month's file: only it is read; a trip of the earlier month in it lands on its day
    put(data, "t_2025-02.csv", [("2025-02-01 08:00:00", "30.00"), ("2025-01-01 23:00:00", "30.00")])
    res, warn = run(data, cache)
    assert scans == ["t_2025-02.csv"] and warn == [], (scans, warn)
    assert res["trips"] == 6 and res["days"][0] == {"date": "2025-01-01", "trips": 3, "avg_fare": 20.0}, res
    print("ok 3  a new file is picked up alone")

    # 4. a file still arriving is left for the next call, and said
    scans.clear()
    put(data, "t_2025-03.csv", [("2025-03-01 08:00:00", "5.00")], age_ok=False)
    res, warn = run(data, cache)
    assert scans == [] and res["trips"] == 6 and len(warn) == 1 and "t_2025-03.csv" in warn[0], (scans, warn)
    os.utime(data / "t_2025-03.csv", (OLD, OLD))
    res, warn = run(data, cache)
    assert scans == ["t_2025-03.csv"] and res["trips"] == 7 and warn == [], (scans, warn)
    print("ok 4  a file still arriving waits, with a warning")

    # 5. the vendor re-sends a month: re-read, replaced (not added twice)
    scans.clear()
    put(data, "t_2025-03.csv", [("2025-03-01 08:00:00", "5.00"), ("2025-03-02 08:00:00", "7.00")])
    os.utime(data / "t_2025-03.csv", (OLD + 5, OLD + 5))
    res, warn = run(data, cache)
    assert scans == ["t_2025-03.csv"] and res["trips"] == 8 and warn == [], (scans, res["trips"], warn)
    print("ok 5  a re-sent file replaces its earlier version")

    # 6. a file that cannot be read never takes the tile down; the others still answer
    put(data, "t_2025-04.csv", [("2025-04-01 08:00:00", "5.00")], head="a,b,c,d,e\n")
    res, warn = run(data, cache)
    assert res["trips"] == 8 and len(warn) == 1 and "t_2025-04.csv" in warn[0], warn
    probs = fares.problems_for(res, warn)
    assert "WARNING: t_2025-04.csv" in fares.render_text(res, probs)
    (data / "t_2025-04.csv").unlink()
    print("ok 6  an unreadable file is a warning, not an outage")

    # 7. a missing month is said
    put(data, "t_2025-05.csv", [("2025-05-01 08:00:00", "5.00")])
    res, warn = run(data, cache)
    probs = fares.problems_for(res, warn)
    assert any("2025-04" in p for p in probs), probs
    print("ok 7  a month with no trips is flagged")

    # 8. a removed file leaves the numbers
    (data / "t_2025-05.csv").unlink()
    res, warn = run(data, cache)
    assert res["trips"] == 8 and warn == [] and len(res["files"]) == 3, res  # its stale summary is ignored
    print("ok 8  a removed file leaves the numbers")
    fares.scan_file = real_scan

    # 9. forty calls at once on an empty cache: all agree, nothing is torn
    shutil.rmtree(cache)
    cmd = [sys.executable, str(HERE / "fares.py"), "--format", "json",
           "--data-dir", str(data), "--cache-dir", str(cache)]
    procs = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(40)]
    outs = [p.communicate() for p in procs]
    assert all(p.returncode == 0 for p in procs), [o[1] for o in outs][:3]
    got = {(json.loads(o[0])["trips"], json.loads(o[0])["avg_fare"]) for o in outs}
    assert got == {(8, res["avg_fare"])}, got
    print("ok 9  forty calls at once agree")

    shutil.rmtree(WORK, ignore_errors=True)
    print("all passed")


if __name__ == "__main__":
    main()
