# DSEAI · Course 1 · Lesson 1 — The query that reads everything · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""The trial runs, AUDITED by one instrument, each alone on the machine.
Bytes are DATA bytes: the sum of what read/pread64 returned on files under the vendor's
CSV folder, the TLC Parquet folder or a run's own folder that are not code (strace -f -y);
the interpreter's and the libraries' own files are not counted.
  python course/c01-…/trial/audit.py > course/c01-…/trial/AUDIT.txt"""
import os, re, subprocess, sys, tempfile, time

ROOT = "<course-project>"
T = f"{ROOT}/course/course-01-data-systems-first-principles/module-01/c01-m1-l1-the-query-that-reads-everything/trial"
CSV = f"{ROOT}/notebooks/data/tlc/yellow-2025-csv"; TLC = f"{ROOT}/notebooks/data/tlc/yellow-2025"
PY = f"{ROOT}/.venv/bin/python"
LINE = re.compile(r"^(\d+)\s+(?:read|pread64)\(\d+<([^>]*)>.*\)\s+=\s+(\d+)\s*$")
OPEN = re.compile(r"^(\d+)\s+(?:read|pread64)\(\d+<([^>]*)>.*<unfinished \.\.\.>\s*$")
DONE = re.compile(r"^(\d+)\s+<\.\.\. (?:read|pread64) resumed>.*\)\s+=\s+(\d+)\s*$")

def data_bytes(cmd, cwd):
    """A call cut in two by another thread's line ("unfinished" … "resumed") is put together by its thread id."""
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        t0 = time.perf_counter()
        p = subprocess.run(["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64", "-o", f.name] + cmd,
                           cwd=cwd, capture_output=True, text=True)
        t = time.perf_counter() - t0
        per = {}; waiting = {}
        for line in open(f.name, errors="replace"):
            m = LINE.match(line)
            if m:
                path, n = m.group(2), int(m.group(3))
            else:
                o = OPEN.match(line)
                if o:
                    waiting[o.group(1)] = o.group(2); continue
                d = DONE.match(line)
                if not d or d.group(1) not in waiting:
                    continue
                path, n = waiting.pop(d.group(1)), int(d.group(2))
            if not (path.startswith(CSV) or path.startswith(TLC) or path.startswith(T)):
                continue
            if path.endswith((".py", ".pyc", ".md", ".sh")):
                continue
            per[path] = per.get(path, 0) + n
    return p, sum(per.values()), len(per), t

def timed(cmd, cwd):
    best = 9e9
    for _ in range(3):
        t0 = time.perf_counter(); subprocess.run(cmd, cwd=cwd, capture_output=True); best = min(best, time.perf_counter() - t0)
    return best

def duck(sql):
    return [PY, "-c", f"import duckdb; duckdb.sql(\"SET enable_progress_bar = false\"); print(duckdb.sql({sql!r}).fetchall())"]

TILES = {"runA1": "fares.py", "runA2": "fares_tile.py", "runA3": "fares.py",
         "runB1": "fares_tile.py", "runB2": "fares_tile.py", "runB3": "fares_tile.py"}
print("[instrument] data bytes = read/pread64 on data files (strace); seconds = best of 3 without strace, warm cache")
for run, script in TILES.items():
    cwd = f"{T}/{run}"
    p, b, n, _ = data_bytes([PY, script], cwd)
    head = [l for l in p.stdout.splitlines() if "verage fare" in l][:1]
    print(f"[tile] {run} rc={p.returncode} data bytes {b:>10,} in {n} file(s) · {timed([PY, script], cwd):.3f} s · {head[0].strip() if head else '?'}")

# the NEXT question an analyst asks (the ticket did not name it): tips by payment type on one day
NEXT = ("SELECT payment_type, count(*) n, round(avg(tip_amount), 2) tip FROM {t} "
        "WHERE tpep_pickup_datetime >= TIMESTAMP '2025-07-04' AND tpep_pickup_datetime < TIMESTAMP '2025-07-05' "
        "GROUP BY 1 ORDER BY 1")
YEAR = "SELECT avg(fare_amount) FROM {t}"
STORES = {
    "the vendor's CSV files (all an A run leaves to ask)": f"read_csv('{CSV}/*.csv')",
    "the TLC's own Parquet files": f"read_parquet('{TLC}/*.parquet')",
    "runB1's Parquet store": f"read_parquet('{T}/runB1/store/trips/**/*.parquet')",
    "runB2's Parquet store": f"read_parquet('{T}/runB2/store/trips/**/*.parquet')",
    "runB3's Parquet store": f"read_parquet('{T}/runB3/store/trips/**/*.parquet')",
}
for label, q in (("next question: tips by payment type, 4 July", NEXT), ("average fare, whole year", YEAR)):
    for name, t in STORES.items():
        cmd = duck(q.format(t=t))
        p, b, n, _ = data_bytes(cmd, ROOT)
        ans = p.stdout.strip()[:110] if p.returncode == 0 else "FAILED " + p.stderr.strip()[-200:]
        print(f"[{label}] {name}: data bytes {b:>13,} in {n} file(s) · {timed(cmd, ROOT):.3f} s · {ans}")

import duckdb
con = duckdb.connect(); con.sql(f"CREATE VIEW t AS SELECT * FROM read_parquet('{TLC}/*.parquet')")
def one(sql): return con.sql(sql).fetchall()
print("[data] rows", one("SELECT count(*) FROM t")[0][0])
print("[data] negative fare:", one("SELECT count(*), count(*) FILTER (VendorID = 2) FROM t WHERE fare_amount < 0")[0], "(all, of vendor 2)")
print("[data] zero fare:", one("SELECT count(*) FROM t WHERE fare_amount = 0")[0][0])
print("[data] fares above 1,000 / 5,000 / 10,000:", one("SELECT count(*) FILTER (fare_amount > 1000), count(*) FILTER (fare_amount > 5000), count(*) FILTER (fare_amount > 10000) FROM t")[0])
print("[data] the six largest fares:", [float(r[0]) for r in one("SELECT fare_amount FROM t ORDER BY 1 DESC LIMIT 6")])
print("[data] the largest fare's trip:", one("SELECT tpep_pickup_datetime, trip_distance, fare_amount FROM t ORDER BY fare_amount DESC LIMIT 1")[0])
print("[data] pickup outside 2025:", one("SELECT count(*) FROM t WHERE year(tpep_pickup_datetime) <> 2025")[0][0], one("SELECT year(tpep_pickup_datetime) y, count(*) FROM t WHERE year(tpep_pickup_datetime) <> 2025 GROUP BY 1 ORDER BY 1"))
print("[data] negative rows with an exact positive twin (same vendor, pickup, dropoff, zones, fare = -fare):",
      one("""SELECT count(*) FROM (SELECT DISTINCT VendorID v, tpep_pickup_datetime p, tpep_dropoff_datetime d, PULocationID a, DOLocationID b, fare_amount f FROM t WHERE fare_amount > 0) pos
             JOIN (SELECT VendorID v, tpep_pickup_datetime p, tpep_dropoff_datetime d, PULocationID a, DOLocationID b, fare_amount f FROM t WHERE fare_amount < 0) neg
             ON pos.v = neg.v AND pos.p = neg.p AND pos.d = neg.d AND pos.a = neg.a AND pos.b = neg.b AND pos.f = -neg.f""")[0][0])
print("[headline] every row:", one("SELECT round(avg(fare_amount), 4), count(*) FROM t WHERE year(tpep_pickup_datetime) = 2025")[0])
for lab, w in (("fare 0 to 5,000 (A1)", "fare_amount >= 0 AND fare_amount <= 5000"), ("fare above 0, to 10,000 (A2)", "fare_amount > 0 AND fare_amount <= 10000"),
               ("fare 0 to 1,000 (A3)", "fare_amount >= 0 AND fare_amount <= 1000"), ("fare above 0, to 1,000 (B1's second line)", "fare_amount > 0 AND fare_amount <= 1000"),
               ("fare above 0 (B2's second line)", "fare_amount > 0"), ("fare above 0, to 5,000 (B3)", "fare_amount > 0 AND fare_amount <= 5000")):
    print(f"[headline] {lab}:", one(f"SELECT round(avg(fare_amount), 4), count(*) FROM t WHERE year(tpep_pickup_datetime) = 2025 AND {w}")[0])
print("[1 January] trips, every row / fare above 0:", one("SELECT count(*), count(*) FILTER (fare_amount > 0), count(*) FILTER (fare_amount >= 0) FROM t WHERE CAST(tpep_pickup_datetime AS DATE) = DATE '2025-01-01'")[0])
print("[20 January] average fare, every row / without the largest:", one("SELECT round(avg(fare_amount), 2), round(avg(fare_amount) FILTER (fare_amount < 5000), 2) FROM t WHERE CAST(tpep_pickup_datetime AS DATE) = DATE '2025-01-20'")[0])
for r in one("""SELECT month(tpep_pickup_datetime) m, count(*) n, count(*) FILTER (fare_amount < 0) neg, round(avg(fare_amount), 2) every_row,
                round(avg(fare_amount) FILTER (fare_amount > 0 AND fare_amount <= 1000), 2) positive,
                round(avg(fare_amount) FILTER (payment_type IN (1, 2) AND fare_amount > 0 AND fare_amount <= 1000), 2) card_cash,
                count(*) FILTER (payment_type = 0) type0, round(median(fare_amount) FILTER (payment_type = 0), 2) type0_median
                FROM t WHERE year(tpep_pickup_datetime) = 2025 GROUP BY 1 ORDER BY 1"""):
    print("[month] m={} rows={:,} negative={:,} avg every row={} positive={} card+cash={} type0 rows={:,} type0 median fare={}".format(*r))
print("EXIT=0")
