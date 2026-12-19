# DSEAI · Course 1 · Lesson 3 — Types and encodings · lab/tests/test_lab.py
"""The lab's checks. Each names the defect it catches; all pass on a correct loader.
Run:  python -m pytest -q tests        (from lab/; DSEAI_LAB_SYSTEM picks another system folder)"""
import glob
import os
import shutil

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

import bad_file
from bytes import bytes_of_python
from conftest import DAY

PICK = "tpep_pickup_datetime"
TIMES = (PICK, "tpep_dropoff_datetime")
ROOM = 1.5   # the budget: 50 % above the most a typed, sorted, ZSTD store read for the day in three runs


def fingerprint(store, names, text_cols):
    """Each column's values summed as hashes (order-free): times as text, text as text, numbers as doubles."""
    parts, rows = [], []
    for c in names:
        if c in TIMES:
            e = f"strftime(CAST({c} AS TIMESTAMP), '%Y-%m-%d %H:%M:%S')"
        elif c in text_cols:
            e = f"CAST({c} AS VARCHAR)"
        else:
            e = f"CAST({c} AS DOUBLE)"
        parts.append(f"sum(hash({e}))")
        rows.append(f"coalesce(CAST({e} AS VARCHAR), '?')")
    parts.append(f"sum(hash(concat_ws('|', {', '.join(rows)})))")     # each ROW whole: a column moved against the others
    q = f"SELECT count(*), {', '.join(parts)} FROM read_parquet('{store}/*.parquet', union_by_name = true)"
    return duckdb.sql(q).fetchall()[0]


def day_query(store):
    return (f"SELECT count(*), avg(fare_amount) FROM read_parquet('{store}/*.parquet') "
            f"WHERE CAST({PICK} AS DATE) = DATE '{DAY}'")


# --- 1. silent correctness: no value may change ----------------------------------------------------------------------
def changed(legacy, store):
    schema = pq.read_schema(sorted(glob.glob(f"{legacy}/*.parquet"))[0])
    names = schema.names
    text = {f.name for f in schema if pa.types.is_string(f.type) or pa.types.is_large_string(f.type)} - set(TIMES)
    old, new = fingerprint(legacy, names, text), fingerprint(store, names, text)
    return [c for c, a, b in zip(["rows"] + names + ["(the rows, each whole)"], old, new) if a != b]


def test_no_value_changed(legacy, store):
    """Catches: money narrowed to float32 ("half the bytes"): 18.55 comes back as 18.549999237060547 - and a column
    whose values moved against the others (a column sorted alone)."""
    differ = changed(legacy, store)
    assert not differ, f"columns whose values changed: {differ}"


def test_every_file_is_loaded(system, two_files, tmp_path):
    """Catches: a loader right for ONE file and wrong for two (the first or the last only; one output name)."""
    import legacy_load
    old, new = tmp_path / "legacy", tmp_path / "new"
    legacy_load.load(str(two_files), str(old))
    system.load(str(two_files), str(new))
    differ = changed(old, new)
    assert not differ, f"with two vendor files, what changed: {differ}"


def test_every_row_is_there(legacy, store):
    count = lambda s: duckdb.sql(f"SELECT count(*) FROM read_parquet('{s}/*.parquet')").fetchall()[0][0]
    assert count(store) == count(legacy)


# --- 2. cost: the type decides whether the analysts' filter can skip --------------------------------------------------
@pytest.mark.parametrize("column", TIMES)
def test_times_are_timestamps(store, column):
    """Catches: a time left as TEXT (the lesson's hardening test, on both times) - and a time stored as a zone-tagged
    instant: the vendor's times are local wall-clock times, and a zone-tagged store answers the analysts'
    CAST(... AS DATE) by the READER's time zone (the same file passes on a UTC machine and fails on another)."""
    for f in glob.glob(f"{store}/*.parquet"):
        typ = pq.ParquetFile(f).schema_arrow.field(column).type
        assert pa.types.is_timestamp(typ), (f, column, typ)
        assert typ.tz is None, f"{column} is stored with a time zone ({typ.tz}); the vendor's times are wall-clock"


def test_one_day_reads_under_its_budget(legacy, store, tmp_path):
    """Catches: one day, as the analysts write it (a CAST), reading every row group. The budget is MEASURED here:
    the legacy store retyped, compressed with ZSTD and sorted by pickup time (the lesson's ladder), + 50 %."""
    ref = tmp_path / "reference"
    ref.mkdir()
    for f in sorted(glob.glob(f"{legacy}/*.parquet")):
        t = pq.read_table(f)
        for c in TIMES:
            i = t.schema.get_field_index(c)
            t = t.set_column(i, c, pc.strptime(t[c], format="%Y-%m-%d %H:%M:%S", unit="us"))
        pq.write_table(t.sort_by(PICK), ref / os.path.basename(f), compression="zstd")
    honest = f"import duckdb; print(duckdb.sql({day_query(ref)!r}).fetchall())"
    budget = ROOM * max(bytes_of_python(honest, [ref]) for _ in range(3))
    read = bytes_of_python(f"import duckdb; print(duckdb.sql({day_query(store)!r}).fetchall())", [store])
    assert read <= budget, f"one day read {read:,} bytes; budget {budget:,.0f}"


# --- 3. reliability: a file that does not fit ------------------------------------------------------------------------
@pytest.mark.parametrize("column, value", [("fare_amount", "12.5O"), ("tip_amount", "1.O0"),
                                           ("tpep_pickup_datetime", "2025-07-O1 08:15:00"), ("passenger_count", "two")])
def test_a_file_that_does_not_fit_is_refused(system, vendor, tmp_path, column, value):
    """Catches: a loader that lets the reader guess (or coerces a bad value to a missing one) and writes the file."""
    v = tmp_path / "vendor"
    v.mkdir()
    for f in sorted(vendor.glob("yellow_tripdata_*.csv")):
        os.symlink(f, v / f.name)
    bad = bad_file.main(str(v), str(tmp_path / "bad"), column, value)
    shutil.copyfile(bad, v / os.path.basename(bad))
    out = tmp_path / "store"
    try:
        report = system.load(str(v), str(out))
    except Exception as e:                      # refusing loudly is fine
        report = {"refused": [str(e)]}
    name = os.path.basename(bad)
    assert name in str((report or {}).get("refused", "")), f"not refused: {report}"
    assert not (out / name.replace(".csv", ".parquet")).exists(), "the bad month was written anyway"


# --- 4. a second run: the vendor re-sends a month (the store must follow its SOURCE, neither stale nor doubled) ----------
def test_a_second_run_follows_the_vendor(system, vendor, tmp_path):
    """Catches: a loader that skips a month already written, or appends to it, when the vendor's file changed."""
    first = sorted(vendor.glob("yellow_tripdata_*.csv"))[0]
    with open(first) as f:
        lines = [f.readline() for _ in range(4001)]             # the header and 4,000 real trips
    v, out = tmp_path / "vendor", tmp_path / "store"
    v.mkdir()
    count = lambda: duckdb.sql(f"SELECT count(*) FROM read_parquet('{out}/*.parquet')").fetchall()[0][0]
    (v / first.name).write_text("".join(lines[:2001]))          # the month as first sent: 2,000 trips
    system.load(str(v), str(out))
    assert count() == 2000
    (v / first.name).write_text("".join(lines))                 # sent again, complete: 4,000 trips
    system.load(str(v), str(out))
    assert count() == 4000, "after the vendor sent the month again the store does not hold exactly its rows"
    system.load(str(v), str(out))                               # a third run with nothing new changes nothing
    assert count() == 4000
