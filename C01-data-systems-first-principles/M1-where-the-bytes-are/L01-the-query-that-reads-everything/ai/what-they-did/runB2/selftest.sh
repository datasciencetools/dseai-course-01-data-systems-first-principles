#!/usr/bin/env bash
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# A small end-to-end check on 3 x 20,000 rows cut from the real exports:
# a new month is picked up alone, the tile warns while it waits, a file still
# being written is left alone, and the tile agrees with a direct read of the CSVs.
# Writes only under ./selftest-work (removed at the end). About 5 seconds.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PY:-python}
REAL=${TRIPS_CSV_DIR:-/data/tlc/yellow-2025-csv}
W=$PWD/selftest-work; rm -rf "$W"; mkdir -p "$W/csv"
export TRIPS_CSV_DIR=$W/csv TRIPS_STORE_DIR=$W/store
cut_month() { head -n 20001 "$REAL/yellow_tripdata_2025-$1.csv" > "$W/csv/yellow_tripdata_2025-$1.csv"; touch -d '10 minutes ago' "$W/csv/yellow_tripdata_2025-$1.csv"; }
fail() { echo "SELFTEST FAILED: $1"; exit 1; }

cut_month 01; cut_month 02
$PY ingest.py > "$W/run1.txt"
[ "$(grep -c '^converted' "$W/run1.txt")" = 2 ] || fail "first run should convert 2 files"
$PY ingest.py | grep -q 'nothing new' || fail "second run should open nothing"

cut_month 03
$PY fares_tile.py | grep -q 'WARNING: not yet included.*2025-03' || fail "tile should warn about the waiting month"
$PY ingest.py > "$W/run3.txt"
[ "$(grep -c '^converted' "$W/run3.txt")" = 1 ] || fail "third run should convert only the new month"
$PY fares_tile.py | grep -q 'WARNING' && fail "tile should not warn once ingested"

head -n 500 "$REAL/yellow_tripdata_2025-04.csv" > "$W/csv/yellow_tripdata_2025-04.csv"   # mtime = now
$PY ingest.py | grep -q 'left for the next run.*2025-04' || fail "a file just written should be left for the next run"
rm "$W/csv/yellow_tripdata_2025-04.csv"

$PY - <<'PYEOF' || fail "tile and CSVs disagree"
import duckdb, json, os, subprocess, sys
tile = json.loads(subprocess.check_output([sys.executable, "fares_tile.py", "--format", "json"]))
n, a = duckdb.sql(f"select count(*), round(avg(fare_amount), 2) from read_csv('{os.environ['TRIPS_CSV_DIR']}/*.csv') "
                  "where year(tpep_pickup_datetime) = 2025").fetchall()[0]
days = duckdb.sql(f"select count(distinct cast(tpep_pickup_datetime as date)) from read_csv('{os.environ['TRIPS_CSV_DIR']}/*.csv') "
                  "where year(tpep_pickup_datetime) = 2025").fetchall()[0][0]
assert (tile["trips"], tile["avg_fare"]) == (n, float(a)), (tile["trips"], tile["avg_fare"], n, a)
assert len(tile["daily"]) == days and sum(d["trips"] for d in tile["daily"]) == n
PYEOF
rm -rf "$W"
echo "SELFTEST OK"
