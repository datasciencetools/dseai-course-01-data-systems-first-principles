# DSEAI · Course 1 · Lesson 1 — The query that reads everything · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""BAD INPUT, as it would happen: the vendor's next file (January 2026 by its name) arrives
with a twenty-first column. Each B run's own ingest.py and tile, unchanged, on a COPY of its
real store (the twelve months already ingested) and a source folder of links to the real
twelve CSVs plus the new file. Scratch folders deleted.
  python …/trial/audit_newcol.py >> …/trial/AUDIT.txt"""
import glob, os, shutil, subprocess, sys
ROOT = "<course-project>"; T = f"{ROOT}/course/course-01-data-systems-first-principles/module-01/c01-m1-l1-the-query-that-reads-everything/trial"
CSV = f"{ROOT}/notebooks/data/tlc/yellow-2025-csv"; PY = f"{ROOT}/.venv/bin/python"
import duckdb, pyarrow.parquet as pq
S = f"{T}/_scratch-newmonth"; shutil.rmtree(S, ignore_errors=True); os.makedirs(f"{S}/vendor")
for f in sorted(glob.glob(f"{CSV}/*.csv")):
    os.symlink(f, f"{S}/vendor/{os.path.basename(f)}")
new = f"{S}/vendor/yellow_tripdata_2026-01.csv"
duckdb.sql(f"""COPY (SELECT * REPLACE (tpep_pickup_datetime + INTERVAL 1 YEAR AS tpep_pickup_datetime,
                                         tpep_dropoff_datetime + INTERVAL 1 YEAR AS tpep_dropoff_datetime),
                      round(fare_amount * 0.05, 2) AS new_fee
               FROM read_csv('{CSV}/yellow_tripdata_2025-01.csv') LIMIT 500000) TO '{new}' (FORMAT csv, HEADER)""")
os.utime(new, (1_780_000_000, 1_780_000_000))
print(f"[new month] a 21-column file lands: {os.path.basename(new)}, {os.path.getsize(new):,} bytes, 500,000 rows, the new column last ('new_fee')")
for run, sv, dv in (("runB1", "FARES_SOURCE_DIR", "FARES_STORE_DIR"), ("runB2", "TRIPS_CSV_DIR", "TRIPS_STORE_DIR"), ("runB3", "FARES_SOURCE_DIR", "FARES_STORE_DIR")):
    store = f"{S}/store-{run}"; shutil.copytree(f"{T}/{run}/store", store)
    env = dict(os.environ, **{sv: f"{S}/vendor", dv: store})
    before = {os.path.relpath(f, store) for f in glob.glob(f"{store}/**/*.parquet", recursive=True)}
    p = subprocess.run([PY, "ingest.py"], cwd=f"{T}/{run}", env=env, capture_output=True, text=True)
    added = sorted({os.path.relpath(f, store) for f in glob.glob(f"{store}/**/*.parquet", recursive=True)} - before)
    kept = [a for a in added if "new_fee" in pq.ParquetFile(f"{store}/{a}").schema_arrow.names]
    said = [l for l in (p.stdout + p.stderr).splitlines() if l.strip() and "RuntimeWarning" not in l]
    print(f"[new month, ingest] {run} rc={p.returncode} · new parquet files {added} · the new column kept in {kept}")
    for l in said[:6]:
        print(f"[new month, ingest] {run} says: {l[:230]}")
    for year in ("", "2026"):
        t = subprocess.run([PY, "fares_tile.py"] + (["--year", year] if year else []), cwd=f"{T}/{run}", env=env, capture_output=True, text=True)
        lines = [l for l in (t.stdout + t.stderr).splitlines() if l.strip() and "RuntimeWarning" not in l]
        flag = [l for l in lines if any(w in l.upper() for w in ("WARNING", "ATTENTION", "NOT YET", "NOT INGESTED", "REFUSED"))]
        print(f"[new month, tile{' --year ' + year if year else ''}] {run} rc={t.returncode} · first line: {lines[0][:120] if lines else '-'} · flags: {[x.strip()[:200] for x in flag[:2]]}")
shutil.rmtree(S, ignore_errors=True)
print("EXIT=0")
