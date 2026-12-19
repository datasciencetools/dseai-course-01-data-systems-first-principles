# DSEAI · Course 1 · Lesson 2 — Inside the file · lab/tests/test_lab.py
"""The lab's checks. Each names the defect it catches; all of them pass on a correct system.
Run:  python -m pytest -q tests        (from lab/; DSEAI_LAB_SYSTEM picks another system folder)"""
import datetime as dt
import glob
import os

import duckdb
import pyarrow.parquet as pq
import pytest

from bytes import bytes_of_python

P = "tpep_pickup_datetime"
DAYS = ["2025-07-04", "2025-07-15"]          # in the sample (July) and in the year
ROOM = 1.1   # pyarrow's reads of these files are the same bytes every run (measured): 10 % of room


def truth_groups(folder, day):
    """(file, group from 1) whose [min, max] pickup range the day overlaps — the footers' own answer."""
    a = dt.datetime.fromisoformat(day)
    b = a + dt.timedelta(days=1)
    out = []
    for f in sorted(glob.glob(f"{folder}/*.parquet")):
        m = pq.ParquetFile(f).metadata
        c = m.schema.names.index(P)
        for g in range(m.num_row_groups):
            s = m.row_group(g).column(c).statistics
            if s.min < b and s.max >= a:
                out.append((os.path.basename(f), g + 1))
    return out


# --- 1. silent correctness: one day is one day ---------------------------------------------------------------------
@pytest.mark.parametrize("day", DAYS)
def test_day_summary_matches_a_direct_query(system, tlc, day):
    """Catches: a day that ends AT midnight of the next one (<= instead of <): trips at 00:00:00 counted twice."""
    rows = duckdb.sql(f"SELECT payment_type, count(*), avg(tip_amount) FROM read_parquet('{tlc}/*.parquet') "
                      f"WHERE {P} >= TIMESTAMP '{day}' AND {P} < TIMESTAMP '{day}' + INTERVAL 1 DAY "
                      "GROUP BY 1 ORDER BY 1").fetchall()
    got = system["day"].day_summary(str(tlc), day)
    assert sorted(got) == [r[0] for r in rows]
    for k, n, tip in rows:
        assert got[k][0] == n, (k, got[k], n)
        assert got[k][1] == pytest.approx(tip, rel=1e-9)


# --- 2. cost: hand the filter to the reader ------------------------------------------------------------------------
def test_one_day_reads_under_its_budget(system_dir, tlc):
    """Catches: a snippet that reads three columns of EVERY row group and filters afterwards. The budget is
    measured here: the same question with the filter handed to pyarrow, on these files."""
    day = DAYS[0]
    honest = ("import pandas as pd\n"
              f"d = pd.read_parquet({str(tlc)!r}, columns=['{P}', 'payment_type', 'tip_amount'], filters=[\n"
              f"    ('{P}', '>=', pd.Timestamp('{day}')), ('{P}', '<', pd.Timestamp('{day}') + pd.Timedelta(days=1))])\n"
              "print(len(d))")
    budget = ROOM * max(bytes_of_python(honest, [tlc]) for _ in range(2))
    code = (f"import sys; sys.path.insert(0, {str(system_dir)!r}); from day import day_summary; "
            f"day_summary({str(tlc)!r}, {day!r})")
    read = bytes_of_python(code, [tlc])
    assert read <= budget, f"read {read:,} bytes; budget {budget:,.0f} (the filter handed to the reader, + 10 %)"


# --- 3. the footer: predict before reading -------------------------------------------------------------------------
@pytest.mark.parametrize("day", DAYS)
def test_groups_for_day_is_the_footers_answer(system, tlc, day):
    got = system["footers"].groups_for_day(str(tlc), day)
    assert sorted(tuple(x) for x in got) == truth_groups(tlc, day)


# --- 4. fix it where the file is written: quarantine, never delete -----------------------------------------------------
# (the fixture `rewritten`, the system's rewrite of the TLC's files, is in conftest.py: test_lab_edges.py uses it too)
def test_rewrite_keeps_every_row(tlc, rewritten):
    """Catches: strays DELETED by the rewrite. Nothing is deleted: a stray goes to quarantine/strays.parquet."""
    out, _ = rewritten
    source = sum(pq.ParquetFile(f).metadata.num_rows for f in glob.glob(f"{tlc}/*.parquet"))
    clean = sum(pq.ParquetFile(f).metadata.num_rows for f in glob.glob(f"{out}/clean/*.parquet"))
    q = out / "quarantine" / "strays.parquet"
    assert q.exists(), "no quarantine file: where did the strays go?"
    assert clean + pq.ParquetFile(q).metadata.num_rows == source


def test_quarantine_holds_exactly_the_strays(tlc, rewritten):
    out, _ = rewritten
    q = duckdb.sql(f"SELECT {P} FROM read_parquet('{out}/quarantine/strays.parquet')").fetchall()
    n = 0
    for f in sorted(glob.glob(f"{tlc}/*.parquet")):
        ym = os.path.basename(f)[-15:-8]
        y, m = int(ym[:4]), int(ym[5:])
        lo = dt.datetime(y, m, 1) - dt.timedelta(days=1)
        hi = dt.datetime(y + (m == 12), m % 12 + 1, 1) + dt.timedelta(days=1)
        n += duckdb.sql(f"SELECT count(*) FROM '{f}' WHERE {P} < TIMESTAMP '{lo}' OR {P} >= TIMESTAMP '{hi}'").fetchall()[0][0]
    assert len(q) == n


def test_after_the_rewrite_a_day_opens_only_groups_that_hold_it(rewritten):
    out, _ = rewritten
    day = DAYS[0]
    opened = truth_groups(out / "clean", day)
    holding = set()
    for f, g in opened:
        m = pq.ParquetFile(out / "clean" / f).metadata
        start = sum(m.row_group(i).num_rows for i in range(g - 1))
        n = duckdb.sql(f"SELECT count(*) FROM read_parquet('{out / 'clean' / f}', file_row_number = true) "
                       f"WHERE file_row_number >= {start} AND file_row_number < {start + m.row_group(g - 1).num_rows} "
                       f"AND {P} >= TIMESTAMP '{day}' AND {P} < TIMESTAMP '{day}' + INTERVAL 1 DAY").fetchall()[0][0]
        if n:
            holding.add((f, g))
    assert set(opened) == holding, f"opened {opened}, holding the day {sorted(holding)}"
