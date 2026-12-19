# DSEAI · Course 1 · Lesson 2 — Inside the file · lab/tests/test_lab_edges.py
"""The lab's checks at the edges: days where a row group begins or ends, exact midnights, every column and value of
the rewrite, its row order and row-group size, each file's OWN month, a second run. Each refuses a wrong solution
that test_lab.py alone lets pass. The cases July's file does not hold are PLANTED from its own real rows (a small
file written into the test's temporary folder); nothing here is made up.
Run:  python -m pytest -q tests        (from lab/; DSEAI_LAB_SYSTEM picks another system folder)"""
import datetime as dt
import glob
import os

import duckdb
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import pytest

from test_lab import P, truth_groups

JULY = "yellow_tripdata_2025-07.parquet"
AUGUST = "yellow_tripdata_2025-08.parquet"


def month_bounds(name):
    """The stray rule of the lab's ticket: [the file's month − 1 day, the next month + 1 day)."""
    ym = name[-15:-8]
    y, m = int(ym[:4]), int(ym[5:])
    return (dt.datetime(y, m, 1) - dt.timedelta(days=1),
            dt.datetime(y + (m == 12), m % 12 + 1, 1) + dt.timedelta(days=1))


# --- 1. a day at a boundary, and a day of another month that lies in July's file ----------------------------------
@pytest.mark.parametrize("day", ["2025-06-30", "2025-07-11", "2025-07-13", "2025-07-31"])
def test_day_summary_at_a_boundary(system, tlc, day):
    """Catches: a month typed where the day is meant; one file read where the folder is meant (30 June's last trips
    are in July's file); a day that ends AT the next midnight."""
    rows = duckdb.sql(f"SELECT payment_type, count(*), avg(tip_amount) FROM read_parquet('{tlc}/*.parquet') "
                      f"WHERE {P} >= TIMESTAMP '{day}' AND {P} < TIMESTAMP '{day}' + INTERVAL 1 DAY "
                      "GROUP BY 1 ORDER BY 1").fetchall()
    assert rows, f"the test's own day {day} holds no trip in these files"
    got = system["day"].day_summary(str(tlc), day)
    assert sorted(got) == [r[0] for r in rows]
    for k, n, tip in rows:
        assert got[k][0] == n, (day, k, got[k], n)
        assert got[k][1] == pytest.approx(tip, rel=1e-9)


# --- 3. the footer, where a group begins or ends ---------------------------------------------------------------------
@pytest.mark.parametrize("day", ["2025-06-30", "2025-07-11", "2025-07-13", "2025-07-24", "2025-07-31"])
def test_groups_for_day_where_a_group_begins_or_ends(system, tlc, day):
    """Catches: 'the group must CONTAIN the day' (min <= a and max >= b): on these days a group only reaches INTO it."""
    got = system["footers"].groups_for_day(str(tlc), day)
    assert sorted(tuple(x) for x in got) == truth_groups(tlc, day)


@pytest.fixture(scope="session")
def edges(tlc, tmp_path_factory):
    """Planted from real rows of July's file: three row groups whose ranges END exactly at 4 July 00:00:00, lie
    inside 4 July, and BEGIN exactly at 5 July 00:00:00."""
    t = pq.read_table(os.path.join(tlc, JULY))
    ts = lambda s: pa.scalar(dt.datetime.fromisoformat(s), t[P].type)
    cut = lambda lo, hi: t.filter(pc.and_(pc.greater_equal(t[P], ts(lo)), pc.less_equal(t[P], ts(hi)))).slice(0, 5000)
    parts = [cut("2025-07-03 23:00:00", "2025-07-04 00:00:00"), cut("2025-07-04 10:00:00", "2025-07-04 11:00:00"),
             cut("2025-07-05 00:00:00", "2025-07-05 01:00:00")]
    assert pc.max(parts[0][P]).as_py() == dt.datetime(2025, 7, 4), "no trip at 4 July 00:00:00 to plant"
    assert pc.min(parts[2][P]).as_py() == dt.datetime(2025, 7, 5), "no trip at 5 July 00:00:00 to plant"
    out = tmp_path_factory.mktemp("edges")
    with pq.ParquetWriter(out / JULY, t.schema) as w:
        for p in parts:
            w.write_table(p, row_group_size=len(p))
    return out


def test_groups_for_day_at_exact_midnights(system, edges):
    """Catches: min <= next midnight (opens a group that begins AT the next day) and max > midnight (skips a group
    whose last trip is AT the day's first second)."""
    got = system["footers"].groups_for_day(str(edges), "2025-07-04")
    assert sorted(tuple(x) for x in got) == [(JULY, 1), (JULY, 2)] == truth_groups(edges, "2025-07-04")


# --- 4. the rewrite: every column, every value, the same order; the rule is the FILE's month; a second run ---------
def fingerprint(source):
    """(the column names, the row count and an order-free sum of each column's hashes)."""
    cols = [r[0] for r in duckdb.sql(f"DESCRIBE SELECT * FROM {source}").fetchall()]
    sums = ", ".join(f'sum(hash("{c}")::HUGEINT)' for c in cols)
    return cols, duckdb.sql(f"SELECT count(*), {sums} FROM {source}").fetchall()[0]


def test_rewrite_keeps_every_column_and_value(tlc, rewritten):
    """Catches: a clean copy or a quarantine that drops columns, or changes a value in a column no query here reads."""
    out, _ = rewritten
    src = fingerprint(f"read_parquet('{tlc}/*.parquet')")
    for part in (f"read_parquet('{out}/clean/*.parquet')", f"read_parquet('{out}/quarantine/strays.parquet')"):
        assert fingerprint(part)[0] == src[0], f"the columns of {part} are not the source's"
    both = fingerprint(f"(SELECT * FROM read_parquet('{out}/clean/*.parquet') UNION ALL "
                       f"SELECT * FROM read_parquet('{out}/quarantine/strays.parquet'))")
    assert both == src, "clean + quarantine do not hold the source's rows and values"


def test_rewrite_keeps_the_row_order_and_the_group_size(tlc, rewritten):
    """Catches: a rewrite in another order or another row-group size (the ticket's rewrite keeps both)."""
    out, _ = rewritten
    for f in sorted(glob.glob(f"{tlc}/*.parquet")):
        name = os.path.basename(f)
        lo, hi = month_bounds(name)
        src = pq.read_table(f, columns=[P, "tip_amount"])
        keep = pc.and_(pc.greater_equal(src[P], pa.scalar(lo, src[P].type)), pc.less(src[P], pa.scalar(hi, src[P].type)))
        clean = pq.ParquetFile(out / "clean" / name)
        assert clean.read(columns=[P, "tip_amount"]).equals(src.filter(keep)), f"{name}: not the source's row order"
        sizes = [clean.metadata.row_group(g).num_rows for g in range(clean.metadata.num_row_groups)]
        assert all(n == 1048576 for n in sizes[:-1]), (name, sizes)


@pytest.fixture(scope="session")
def two_months(tlc, tmp_path_factory):
    """Planted from real rows of July's file: a small 'July' file (its pre-2024 strays among its rows) and a small
    'August' file holding real trips of 10 July (strays THERE: more than a day before August) and of 31 July (kept)."""
    t = pq.read_table(os.path.join(tlc, JULY))
    ts = lambda s: pa.scalar(dt.datetime.fromisoformat(s), t[P].type)
    day = lambda d, n: t.filter(pc.and_(pc.greater_equal(t[P], ts(d + " 00:00:00")),
                                        pc.less_equal(t[P], ts(d + " 23:59:59")))).slice(0, n)
    old = t.filter(pc.less(t[P], ts("2024-01-01 00:00:00")))
    assert old.num_rows >= 1, "July's file holds no stray to plant"
    early = day("2025-07-10", 7)
    assert early.num_rows == 7
    src = tmp_path_factory.mktemp("two-months")
    pq.write_table(pa.concat_tables([day("2025-07-04", 3000), old, day("2025-07-05", 3000)]), src / JULY)
    pq.write_table(pa.concat_tables([day("2025-07-31", 2000), early]), src / AUGUST)
    return src, old.num_rows, early.num_rows


def test_the_stray_rule_is_each_files_own_month(system, two_months, tmp_path_factory):
    """Catches: a month or a year typed in the rule; one rule for the whole year; the first file's strays only."""
    src, old, early = two_months
    out = tmp_path_factory.mktemp("two-months-out")
    report = system["rewrite"].write_clean(str(src), str(out))
    assert pq.ParquetFile(out / "quarantine" / "strays.parquet").metadata.num_rows == old + early
    assert pq.ParquetFile(out / "clean" / AUGUST).metadata.num_rows == 2000
    assert report == {JULY: old, AUGUST: early}


def test_a_second_run_changes_nothing(system, two_months, tmp_path_factory):
    """Catches: a quarantine that grows at every run."""
    src, old, early = two_months
    out = tmp_path_factory.mktemp("twice")
    for _ in range(2):
        system["rewrite"].write_clean(str(src), str(out))
    assert pq.ParquetFile(out / "quarantine" / "strays.parquet").metadata.num_rows == old + early
    assert sum(pq.ParquetFile(f).metadata.num_rows for f in glob.glob(f"{out}/clean/*.parquet")) == 6000 + 2000
