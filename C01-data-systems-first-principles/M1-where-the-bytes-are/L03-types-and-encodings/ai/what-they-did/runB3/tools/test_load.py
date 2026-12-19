# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The loader refuses what it cannot store exactly. Run: python tools/test_load.py (writes only under scratch/)."""
import os, sys, shutil, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import load
import pyarrow.parquet as pq
HDR = ",".join(load.SCHEMA.names)
GOOD = "1,2025-01-01 00:18:38,2025-01-01 00:26:59,1,1.6,1,N,229,237,1,10.0,3.5,0.5,3.0,0.0,1.0,18.0,2.5,0.0,0.0"
BLANKS = "2,2024-12-31 23:50:00,2025-01-01 00:20:00,,7.25,,,1,2,0,-12.3,0.0,0.5,0.0,0.0,1.0,9.99,,,0.75"
def case(lines, header=HDR):
    d = tempfile.mkdtemp(dir="scratch")
    with open(f"{d}/yellow_tripdata_2099-01.csv", "w") as f: f.write(header + "\n" + "\n".join(lines) + "\n")
    try:
        load.load(["2099-01"], f"{d}/out", src=d)
        return pq.read_table(f"{d}/out/yellow_tripdata_2099-01.parquet")
    except load.LoadError as e:
        return e
    finally:
        shutil.rmtree(d)
def refuses(name, lines, header=HDR):
    r = case(lines, header); ok = isinstance(r, load.LoadError)
    print(("PASS" if ok else "FAIL"), "refuses", name, "-", str(r).splitlines()[0][:110]); return ok
def bad(field, value):
    v = GOOD.split(","); v[load.SCHEMA.names.index(field)] = value; return [",".join(v)]
ok = True
t = case([GOOD, BLANKS])
exp = {"VendorID": [2, 1], "passenger_count": [None, 1], "fare_amount": ["-12.30", "10.00"], "store_and_fwd_flag": [None, "N"]}  # written [GOOD, BLANKS]: BLANKS picks up a day earlier
got = {k: [None if x is None else (str(x) if k == "fare_amount" else x) for x in t[k].to_pylist()] for k in exp}
p = got == exp; ok &= p; print("PASS" if p else "FAIL", "blanks are nulls, rows sorted by pickup, decimals exact:", got)
# Inside one day: rows with a rate code first, then the blank ones, each in time order; one row group per day.
def row(vendor, ts, rate, pay):
    v = GOOD.split(","); v[0], v[1], v[5], v[9] = vendor, ts, rate, pay; return ",".join(v)
d = tempfile.mkdtemp(dir="scratch")
with open(f"{d}/yellow_tripdata_2099-02.csv", "w") as f:
    f.write(HDR + "\n" + "\n".join([row("2", "2025-01-02 09:00:00", "1", "2"), row("1", "2025-01-02 08:00:00", "", "0"),
                                     row("1", "2025-01-02 10:00:00", "1", "1"), row("2", "2025-01-01 23:00:00", "2", "1"),
                                     row("1", "2025-01-02 07:00:00", "1", "2")]) + "\n")
load.load(["2099-02"], f"{d}/out", src=d)
pf = pq.ParquetFile(f"{d}/out/yellow_tripdata_2099-02.parquet"); t2 = pf.read()
got = [str(x) for x in t2["tpep_pickup_datetime"].to_pylist()]
exp2 = ["2025-01-01 23:00:00", "2025-01-02 07:00:00", "2025-01-02 09:00:00", "2025-01-02 10:00:00", "2025-01-02 08:00:00"]
p = got == exp2 and pf.metadata.num_row_groups == 2; ok &= p
print("PASS" if p else "FAIL", "by day, then blank rate codes apart, then time; a row group a day:", got, pf.metadata.num_row_groups)
shutil.rmtree(d)
ok &= refuses("a third decimal", bad("fare_amount", "10.005"))
ok &= refuses("a money value over 9,999,999.99", bad("total_amount", "12345678.00"))
ok &= refuses("an id over 127", bad("payment_type", "300"))
ok &= refuses("a location over 32767", bad("PULocationID", "40000"))
ok &= refuses("a fractional second", bad("tpep_pickup_datetime", "2025-01-01 00:18:38.5"))
ok &= refuses("a non-ISO timestamp", bad("tpep_pickup_datetime", "01/01/2025 00:18:38"))
ok &= refuses("'NA' text in a number", bad("passenger_count", "NA"))
ok &= refuses("a flag other than Y/N", bad("store_and_fwd_flag", "X"))
ok &= refuses("a missing pickup", bad("tpep_pickup_datetime", ""))
ok &= refuses("a new column", [GOOD + ",1"], HDR + ",new_fee")
ok &= refuses("a renamed column", [GOOD], HDR.replace("Airport_fee", "airport_fee"))
print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
