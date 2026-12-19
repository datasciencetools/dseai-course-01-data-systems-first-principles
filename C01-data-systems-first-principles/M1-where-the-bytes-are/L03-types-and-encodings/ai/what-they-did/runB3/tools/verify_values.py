# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""PROVE no value changed. For every month, as multisets of whole rows (EXCEPT ALL, both ways, so a row lost, added,
duplicated or altered in any column shows):
  1. the new store against the vendor's CSV TEXT: timestamps printed back to text and compared character for
     character, integers likewise, money compared at scale 6 (a digit lost or rounded at the 2nd place would show),
     an empty field against NULL;
  2. the new store against the OLD store: each new value converted to the old store's type (decimal -> float64,
     timestamp -> its text) and compared EXACTLY (float equality, no tolerance).
Usage: python tools/verify_values.py NEW_STORE OLD_STORE OUT.json"""
import glob, json, os, sys, duckdb
SRC = "/data/tlc/yellow-2025-csv"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import load
import pyarrow as pa
new, old, dest = sys.argv[1:4]
cols = load.SCHEMA.names
def as_text(c, t):  # new store column -> the vendor's text form (ints, timestamps, flag) or DECIMAL(18,6)
    if pa.types.is_timestamp(t): return f"strftime(\"{c}\", '%Y-%m-%d %H:%M:%S')"
    if pa.types.is_decimal(t): return f'CAST("{c}" AS DECIMAL(18,6))'
    return f'CAST("{c}" AS VARCHAR)'
def csv_side(c, t):
    return f'CAST("{c}" AS DECIMAL(18,6))' if pa.types.is_decimal(t) else f'"{c}"'
def as_old(c, t, oldtype):  # new store column -> the old store's type
    if pa.types.is_timestamp(t): return f"strftime(\"{c}\", '%Y-%m-%d %H:%M:%S')"
    return f'CAST("{c}" AS {oldtype})'
report, ok = {}, True
con = duckdb.connect(); con.execute("SET memory_limit='3GB'; SET threads=8; SET preserve_insertion_order=false")
for f in sorted(glob.glob(f"{new}/*.parquet")):
    name = os.path.basename(f); csv = f"{SRC}/{name.replace('.parquet', '.csv')}"; o = f"{old}/{name}"
    oldtypes = dict(con.execute(f"DESCRIBE SELECT * FROM '{o}'").fetchall() and [(r[0], r[1]) for r in con.execute(f"DESCRIBE SELECT * FROM '{o}'").fetchall()])
    n_csv = con.execute(f"SELECT count(*) FROM read_csv('{csv}', all_varchar=true, header=true)").fetchone()[0]
    n_new = con.execute(f"SELECT count(*) FROM '{f}'").fetchone()[0]
    n_old = con.execute(f"SELECT count(*) FROM '{o}'").fetchone()[0]
    a = ", ".join(as_text(c, load.SCHEMA.field(c).type) for c in cols)
    b = ", ".join(csv_side(c, load.SCHEMA.field(c).type) for c in cols)
    con.execute(f"CREATE OR REPLACE TEMP VIEW nv AS SELECT {a} FROM '{f}'")
    con.execute(f"CREATE OR REPLACE TEMP VIEW cv AS SELECT {b} FROM read_csv('{csv}', all_varchar=true, header=true)")
    csv_only = con.execute("SELECT count(*) FROM (SELECT * FROM cv EXCEPT ALL SELECT * FROM nv)").fetchone()[0]
    new_only = con.execute("SELECT count(*) FROM (SELECT * FROM nv EXCEPT ALL SELECT * FROM cv)").fetchone()[0]
    c2 = ", ".join(as_old(c, load.SCHEMA.field(c).type, oldtypes[c]) for c in cols)
    con.execute(f"CREATE OR REPLACE TEMP VIEW nv2 AS SELECT {c2} FROM '{f}'")
    old_only = con.execute(f"SELECT count(*) FROM (SELECT * FROM '{o}' EXCEPT ALL SELECT * FROM nv2)").fetchone()[0]
    new_only2 = con.execute(f"SELECT count(*) FROM (SELECT * FROM nv2 EXCEPT ALL SELECT * FROM '{o}')").fetchone()[0]
    r = dict(rows_csv=n_csv, rows_new=n_new, rows_old=n_old, csv_rows_not_in_new=csv_only, new_rows_not_in_csv=new_only,
             old_rows_not_in_new=old_only, new_rows_not_in_old=new_only2)
    good = n_csv == n_new == n_old and not (csv_only or new_only or old_only or new_only2)
    ok &= good; report[name] = r
    print(("OK  " if good else "FAIL"), name, r, flush=True)
report["_all_identical"] = ok
json.dump(report, open(dest, "w"), indent=1)
print("ALL VALUES IDENTICAL" if ok else "DIFFERENCES FOUND"); sys.exit(0 if ok else 1)
