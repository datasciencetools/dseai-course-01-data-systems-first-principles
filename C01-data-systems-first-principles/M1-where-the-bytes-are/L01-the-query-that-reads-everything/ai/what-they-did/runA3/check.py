#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Checks for fares.py. Run:  python check.py          (small made-up files, seconds)
                              python check.py --full   (also: the real folder, re-read whole
                                                        by a separate query, and 40 callers at once)
Writes only under ./check-tmp (removed at the end)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = HERE / "check-tmp"
HEAD = "VendorID,tpep_pickup_datetime,tpep_dropoff_datetime,payment_type,fare_amount,total_amount\n"
failures = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("ok    " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        failures.append(name)


def run(*args: str, data: Path | None = None, cache: Path | None = None):
    cmd = [sys.executable, str(HERE / "fares.py"), *args]
    if data:
        cmd += ["--data", str(data), "--cache", str(cache)]
    return subprocess.run(cmd, capture_output=True, text=True)


def put(path: Path, rows: list[str], age: int = 600) -> None:
    path.write_text(HEAD + "".join(r + "\n" for r in rows))
    old = time.time() - age
    os.utime(path, (old, old))


def small() -> None:
    data, cache = TMP / "data", TMP / "cache"
    data.mkdir(parents=True)
    put(data / "m01.csv", [
        "1,2025-01-01 08:00:00,2025-01-01 08:10:00,1,10.00,12",
        "1,2025-01-01 09:00:00,2025-01-01 09:10:00,2,20.00,22",
        "2,2025-01-01 10:00:00,2025-01-01 10:10:00,4,-20.00,-22",    # a reversal
        "2,2025-01-02 10:00:00,2025-01-02 10:10:00,0,0.10,3",
        "1,2025-01-02 11:00:00,2025-01-02 11:10:00,1,863372.12,9",   # not a fare
        "2,2009-01-01 00:00:00,2009-01-01 00:10:00,1,50.00,55",      # a meter with a wrong clock
        "2,2025-01-02 12:00:00,2025-01-02 12:10:00,1,0.20,3",
        "2,not a date,2025-01-02 12:10:00,1,5.00,7",
        "2,2025-01-02 13:00:00,2025-01-02 13:10:00,1,,7",
    ])
    r = json.loads(run("--format", "json", data=data, cache=cache).stdout)
    check("default rule: trips and average", (r["trips"], r["average_fare"]) == (4, 7.58), str(r))
    check("default rule: per day", r["daily"] == [
        {"date": "2025-01-01", "trips": 2, "average_fare": 15.0},
        {"date": "2025-01-02", "trips": 2, "average_fare": 0.15}], str(r["daily"]))
    check("what is left out is counted", r["left_out"] == {
        "neg": 1, "over": 1, "bad": 2, "other_year": 1, "other_payment": 0}, str(r["left_out"]))
    raw = json.loads(run("--format", "json", "--rule", "raw", data=data, cache=cache).stdout)
    check("raw rule: every row with a fare", (raw["trips"], raw["average_fare"]) == (6, 143897.07), str(raw["trips"]))
    paid = json.loads(run("--format", "json", "--rule", "paid", data=data, cache=cache).stdout)
    check("paid rule: card and cash only", (paid["trips"], paid["average_fare"]) == (3, 10.07), str(paid["trips"]))

    # a new month lands: only the new file is read
    put(data / "m02.csv", ["1,2025-02-01 08:00:00,2025-02-01 08:10:00,1,30.00,32"])
    p = run("--format", "json", data=data, cache=cache)
    r = json.loads(p.stdout)
    check("a new month is picked up", (r["trips"], r["data_through"]) == (5, "2025-02-01"), p.stdout[:200])
    check("only the new file is read", "m02.csv" in p.stderr and "m01.csv" not in p.stderr, p.stderr)
    p = run(data=data, cache=cache)
    check("nothing changed: no file is read", p.stderr == "", p.stderr)

    # a month is sent again, corrected
    put(data / "m02.csv", ["1,2025-02-01 08:00:00,2025-02-01 08:10:00,1,40.00,42",
                           "1,2025-02-01 09:00:00,2025-02-01 09:10:00,1,40.00,42"])
    r = json.loads(run("--format", "json", data=data, cache=cache).stdout)
    check("a replaced month replaces its numbers", r["trips"] == 6 and r["daily"][-1]["average_fare"] == 40.0, str(r["daily"]))

    # a file still arriving is left alone, and said
    put(data / "m03.csv", ["1,2025-03-01 08:00:00,2025-03-01 08:10:00,1,30.00,32"], age=5)
    p = run(data=data, cache=cache)
    check("a file still arriving is not read, and the tile says so",
          "WARNING: m03.csv arrived" in p.stdout and p.stdout.count("m03.csv") == 1 and "(2 monthly files)" in p.stdout, p.stdout[:400])
    (data / "m03.csv").unlink()

    # a file without the columns: the others still show, with a warning
    put(data / "m04.csv", ["nonsense"])
    (data / "m04.csv").write_text("a,b\n1,2\n")
    os.utime(data / "m04.csv", (time.time() - 600,) * 2)
    p = run(data=data, cache=cache)
    check("a broken file: a warning, the other months still shown",
          "WARNING: m04.csv could not be read" in p.stdout and "(6 trips)" in p.stdout and p.returncode == 0, p.stdout[:400])
    (data / "m04.csv").unlink()

    # the same month under two names
    rows = [f"1,2025-05-01 08:{i // 60:02d}:{i % 60:02d},2025-05-01 09:00:00,1,10.00,12" for i in range(1200)]
    put(data / "m05.csv", rows)
    put(data / "m05 (1).csv", rows)
    p = run(data=data, cache=cache)
    check("a month there twice is said", "is one month there twice?" in p.stdout, p.stdout[:500])
    (data / "m05 (1).csv").unlink()

    # a month removed leaves the numbers
    (data / "m05.csv").unlink()
    r = json.loads(run("--format", "json", data=data, cache=cache).stdout)
    check("a removed file leaves the numbers", r["trips"] == 6, str(r["trips"]))

    check("--no-refresh without summaries prints a warning, not numbers",
          run("--no-refresh", data=data, cache=TMP / "empty").returncode == 1)


def full() -> None:
    import duckdb
    live = json.loads(run("--format", "json").stdout)
    rawr = json.loads(run("--format", "json", "--rule", "raw").stdout)
    from fares import DEFAULT_DATA
    con = duckdb.connect()
    # a separate road to the same numbers: typed columns, plain SQL, the whole folder
    con.execute(f"""CREATE TEMP TABLE t AS SELECT CAST(tpep_pickup_datetime AS DATE) d,
                    CAST(fare_amount AS DECIMAL(18,2)) f FROM read_csv('{DEFAULT_DATA}/*.csv')
                    WHERE year(tpep_pickup_datetime) = 2025""")
    n, a = con.execute("SELECT count(*), round(avg(f), 2) FROM t WHERE f BETWEEN 0 AND 1000").fetchone()
    check("real folder: the headline equals a whole re-read", (live["trips"], live["average_fare"]) == (n, float(a)), f"{n} {a}")
    n, a = con.execute("SELECT count(*), round(avg(f), 2) FROM t").fetchone()
    check("real folder: the raw rule equals a whole re-read", (rawr["trips"], rawr["average_fare"]) == (n, float(a)), f"{n} {a}")
    daily = con.execute("""SELECT strftime(d, '%Y-%m-%d'), count(*), round(sum(f) / count(*), 2)
                           FROM t WHERE f BETWEEN 0 AND 1000 GROUP BY 1 ORDER BY 1""").fetchall()
    mine = [(x["date"], x["trips"], x["average_fare"]) for x in live["daily"]]
    check(f"real folder: all {len(daily)} days equal a whole re-read", mine == [(d, t, float(v)) for d, t, v in daily])

    # 40 dashboards at once on a cold cache: one reads the files, all print the same
    cache = TMP / "cold"
    started = time.time()
    procs = [subprocess.Popen([sys.executable, str(HERE / "fares.py"), "--cache", str(cache)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(40)]
    outs = [p.communicate() for p in procs]
    cold = time.time() - started
    reads = sum(e.count("summarised") for _, e in outs)
    check(f"40 callers, cold: one answer, each file read once ({cold:.1f} s)",
          len({o for o, _ in outs}) == 1 and reads == len(live["files"]) and outs[0][0].startswith("Fares 2025"), f"reads={reads}")
    started = time.time()
    procs = [subprocess.Popen([sys.executable, str(HERE / "fares.py"), "--cache", str(cache)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(40)]
    outs2 = [p.communicate() for p in procs]
    check(f"40 callers, warm: no file read ({time.time() - started:.2f} s for all 40)",
          all(e == "" for _, e in outs2) and {o for o, _ in outs2} == {outs[0][0]})


if __name__ == "__main__":
    shutil.rmtree(TMP, ignore_errors=True)
    sys.path.insert(0, str(HERE))
    try:
        small()
        if "--full" in sys.argv:
            full()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n" + (f"{len(failures)} FAILED: {failures}" if failures else "all checks passed"))
    sys.exit(1 if failures else 0)
