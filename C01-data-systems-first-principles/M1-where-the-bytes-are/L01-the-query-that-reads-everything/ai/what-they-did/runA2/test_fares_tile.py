#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Behaviour tests on small made-up files (a temporary folder; the real data is not touched).

    python -m unittest test_fares_tile -v
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import fares_tile as ft

HEAD = "VendorID,tpep_pickup_datetime,tpep_dropoff_datetime,fare_amount,total_amount\n"
SCRIPT = str(Path(ft.__file__).resolve())


def write(folder, name, rows, old=True, head=HEAD):
    p = Path(folder) / name
    p.write_text(head + "".join(f"1,{ts},{ts},{fare},0\n" for ts, fare in rows))
    if old:                                   # as if it landed ten minutes ago
        t = time.time() - 600
        os.utime(p, (t, t))
    return p


class Tile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(SCRIPT).parent)
        self.data = Path(self.tmp.name) / "data"
        self.cache = Path(self.tmp.name) / "cache"
        self.data.mkdir()
        write(self.data, "yellow_tripdata_2025-01.csv", [
            ("2025-01-01 08:00:00", "10.00"), ("2025-01-01 09:00:00", "20.00"),
            ("2025-01-01 10:00:00", "-10.00"),          # a reversal: not a trip
            ("2025-01-01 11:00:00", "0"),               # no fare
            ("2025-01-02 08:00:00", "0.10"), ("2025-01-02 08:01:00", "0.20"),
            ("2025-01-02 09:00:00", "863372.12"),       # a meter error
            ("2025-01-02 10:00:00", "2500.00"),         # a very long trip: counted
            ("2009-01-01 00:00:00", "50.00"),           # a broken clock
            ("2025-02-01 00:00:10", "30.00"),           # just past midnight, in January's file
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def run_tile(self, *extra):
        out = subprocess.run([sys.executable, SCRIPT, "--data", str(self.data), "--cache", str(self.cache),
                              "--format", "json", *extra], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)
        return json.loads(out.stdout)

    def test_numbers(self):
        r = self.run_tile()
        self.assertEqual(r["trips"], 6)
        self.assertEqual(r["avg_fare"], round((10 + 20 + 0.10 + 0.20 + 2500 + 30) / 6, 2))
        self.assertEqual(r["days"], [
            {"date": "2025-01-01", "trips": 2, "avg_fare": 15.0},
            {"date": "2025-01-02", "trips": 3, "avg_fare": 833.43},
            {"date": "2025-02-01", "trips": 1, "avg_fare": 30.0}])
        self.assertEqual(r["not_counted"], {"negative_fare": 1, "zero_fare": 1, "fare_over_10000": 1,
                                            "pickup_in_another_year": 1, "unreadable_date_or_fare": 0})
        self.assertEqual(r["all_rows"], 9)

    def test_the_cap_moves_without_a_scan(self):
        self.run_tile()
        r = self.run_tile("--max-fare", "1000")
        self.assertEqual(r["trips"], 5)
        self.assertEqual(r["days"][1], {"date": "2025-01-02", "trips": 2, "avg_fare": 0.15})

    def test_second_call_opens_no_csv(self):
        self.run_tile()
        before = (self.cache / "daily.json").stat().st_mtime_ns
        os.chmod(self.data / "yellow_tripdata_2025-01.csv", 0)      # unreadable now
        try:
            r = self.run_tile()
        finally:
            os.chmod(self.data / "yellow_tripdata_2025-01.csv", 0o644)
        self.assertEqual(r["trips"], 6)
        self.assertEqual((self.cache / "daily.json").stat().st_mtime_ns, before)

    def test_a_new_month_is_picked_up_and_only_it_is_scanned(self):
        self.run_tile()
        stamp = json.loads((self.cache / "daily.json").read_text())["files"]["yellow_tripdata_2025-01.csv"]["scanned_at"]
        time.sleep(1.1)
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-01 07:00:00", "40.00")])
        r = self.run_tile()
        self.assertEqual(r["trips"], 7)
        self.assertEqual(r["days"][-1], {"date": "2025-02-01", "trips": 2, "avg_fare": 35.0})   # two files, one day
        files = json.loads((self.cache / "daily.json").read_text())["files"]
        self.assertEqual(files["yellow_tripdata_2025-01.csv"]["scanned_at"], stamp)

    def test_a_file_sent_again_replaces_its_numbers(self):
        self.run_tile()
        write(self.data, "yellow_tripdata_2025-01.csv", [("2025-01-01 08:00:00", "12.00")])
        r = self.run_tile()
        self.assertEqual((r["trips"], r["avg_fare"]), (1, 12.0))

    def test_a_removed_file_leaves_the_numbers(self):
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "40.00")])
        self.assertEqual(self.run_tile()["trips"], 7)
        (self.data / "yellow_tripdata_2025-02.csv").unlink()
        self.assertEqual(self.run_tile()["trips"], 6)

    def test_a_file_still_arriving_waits(self):
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "40.00")], old=False)
        r = self.run_tile()
        self.assertEqual(r["trips"], 6)
        self.assertTrue(any("still arriving" in w for w in r["warnings"]), r["warnings"])

    def test_a_broken_file_is_said_and_the_rest_stands(self):
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "40.00")],
              head="VendorID,pickup,dropoff,fare,total\n")          # the vendor renamed the columns
        r = self.run_tile()
        self.assertEqual(r["trips"], 6)
        self.assertTrue(any("could NOT be read" in w for w in r["warnings"]), r["warnings"])
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "40.00")])   # sent again, right
        r = self.run_tile()
        self.assertEqual(r["trips"], 7)
        self.assertFalse(any("could NOT" in w for w in r["warnings"]))

    def test_a_torn_last_line_is_refused(self):
        p = write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "40.00")] * 50)
        with open(p, "a") as fh:
            fh.write("1,2025-02-03 07:0")
        t = time.time() - 600
        os.utime(p, (t, t))
        r = self.run_tile()
        self.assertEqual(r["trips"], 6)
        self.assertTrue(any("could NOT be read" in w for w in r["warnings"]), r["warnings"])

    def test_unreadable_values_are_counted_not_averaged(self):
        write(self.data, "yellow_tripdata_2025-02.csv", [("2025-02-03 07:00:00", "abc"), ("not a date", "5.00"),
                                                          ("2025-02-03 07:00:00", "nan"), ("2025-02-03 07:00:00", "1e300"),
                                                          ("2025-02-03 07:00:00", ""),
                                                          ("2025-02-03 07:00:00", "40.00")])
        r = self.run_tile()
        self.assertEqual(r["trips"], 7)
        self.assertEqual(r["not_counted"]["unreadable_date_or_fare"], 5)

    def test_a_missing_month_is_said(self):
        write(self.data, "yellow_tripdata_2025-03.csv", [("2025-03-03 07:00:00", "40.00")])
        r = self.run_tile()
        self.assertTrue(any("no file for 2025-02" in w for w in r["warnings"]), r["warnings"])

    def test_forty_calls_at_once_on_a_cold_cache(self):
        cmd = [sys.executable, SCRIPT, "--data", str(self.data), "--cache", str(self.cache), "--format", "json"]
        procs = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(40)]
        outs = [p.communicate() for p in procs]
        self.assertTrue(all(p.returncode == 0 for p in procs), [e for _, e in outs if e][:1])
        self.assertEqual({json.loads(o)["trips"] for o, _ in outs}, {6})


if __name__ == "__main__":
    unittest.main()
