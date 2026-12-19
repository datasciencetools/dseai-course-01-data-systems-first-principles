# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · lab/tests/test_lab.py
"""The lab's checks. Each names the defect it catches; all pass on a correct system.
Run:  python -m pytest -q tests        (from lab/; DSEAI_LAB_SYSTEM picks another system folder)
What they hold the system to is the contract in the lab's README ("What done means")."""
import importlib.util
import os
import shutil

import duckdb
import pyarrow.parquet as pq
import pytest

from bytes import bytes_of_python, data_read_of_python
from conftest import DAY, DAYS, GROUP, KEYS, P, Z, ZONE, ZONES

# The byte budgets count the DATA a query reads: the bytes below the Parquet footer's start (a reader may read the
# footer once or twice; on the year's file the footer is about 1 MB, which would hide row groups). pyarrow's reads of
# these files' data are the same bytes every run, whichever pyarrow reader asks (measured, sample and full mode):
ROOM = 1.005   # x the data the same query reads written with pandas `filters=`: twenty pyarrow readers handed the
               # path read x 1.0000 (one less), both modes; DuckDB without prefetching up to x 1.0044 (the same on
               # every build). The thinnest extra columns: improvement_surcharge x 1.0078 on zone 161;
               # store_and_fwd_flag x 1.0040 on zone 132 of the year (it passes that test and fails zone 161's,
               # x 1.018). On pyarrow-written tables improvement_surcharge on zone 161 is x 1.0052: refused by
               # 0.02 %. A measured room, thin on both sides: do not move it by a hair without measuring both.
SLACK = 0      # bytes more: none was needed by any honest pyarrow reader (measured, both modes). It rests on the
               # footer being larger than pyarrow's 64 KiB tail read (76 KB on July's tables, 1 MB on the year's):
               # on a table of under about 27 row groups that read would reach into the data.
FLOOR = 0.5    # a query that reads under half the data was not seen by the counter (io_uring, a copy of the table
               # made earlier)


def data_budget(system_code, honest_code, table, what):
    """The data `system_code` reads from `table`, against the data the honest query reads (the most of two runs)."""
    honest = max(data_read_of_python(honest_code, str(table)) for _ in range(2))
    read = data_read_of_python(system_code, str(table))
    assert read >= FLOOR * honest, (f"{what}: the counter saw {read:,} bytes of data, the same query reads "
                                    f"{honest:,}: the counter did not see the query's reads - it must read the table at the path it is "
                                    "given, with ordinary reads")
    budget = ROOM * honest + SLACK
    assert read <= budget, (f"{what}: read {read:,} bytes of data; budget {budget:,.0f} (the honest read {honest:,}). "
                            "A column it does not need, a wider filter, a filter applied afterwards, a copy or another "
                            "name of the file read beside it - or a reader handed an open Python file instead of the "
                            "table's PATH (read through Python's buffer, the footer counts as data)")
LAYOUTS = ("by_time", "by_zone", "by_week_zone")
WHICH = {"by_time": "time", "by_zone": "zone", "by_week_zone": "week_zone"}
# a workload with other names and other counts than the notebook's: the check must read both from the workload
WORKLOAD = {"board": ("dashboard", 7), "jfk": ("airport", 3)}


def run(code, table):
    return bytes_of_python(code, [table.parent])


def columns(path):
    """The table's columns, in order, with their types (as DuckDB reads them)."""
    return [(n, t) for n, t, *_ in duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()]


def time_units(path):
    """{column: (unit, time zone)} of every timestamp column, as pyarrow reads them (DuckDB calls seconds,
    milliseconds and microseconds alike TIMESTAMP)."""
    return {f.name: (f.type.unit, f.type.tz) for f in pq.ParquetFile(path).schema_arrow if hasattr(f.type, "unit")}


def fingerprint(path):
    """Order-free, of EVERY column: the rows; for each column its non-NULL count and the sum of its values' hashes;
    and ONE row-wise term, the sum of the hash of each row's columns together (it holds which values stand in one
    row). Equal fingerprints = the same rows, whatever their order."""
    cols = [n for n, _ in columns(path)]
    parts = ", ".join(f'count("{c}"), sum(hash("{c}"))::HUGEINT' for c in cols)
    row = "sum(hash(" + ", ".join(f'"{c}"' for c in cols) + "))::HUGEINT"
    return duckdb.sql(f"SELECT count(*), {parts}, {row} FROM read_parquet('{path}')").fetchall()[0]


def out_of_order(path, keys):
    """How many rows of the file come BEFORE the row above them in the order of `keys` (each key ascending)."""
    ks = ", ".join(f"{k} AS k{i}" for i, k in enumerate(keys))
    lags = ", ".join(f"k{i}, lag(k{i}) OVER (ORDER BY r) AS p{i}" for i in range(len(keys)))
    later = " OR ".join("(" + " AND ".join([f"p{j} = k{j}" for j in range(i)] + [f"p{i} > k{i}"]) + ")"
                        for i in range(len(keys)))
    return duckdb.sql(f"SELECT count(*) FROM (SELECT {lags} FROM (SELECT {ks}, file_row_number AS r "
                      f"FROM read_parquet('{path}', file_row_number = true))) WHERE {later}").fetchall()[0][0]


def group_sizes(path):
    m = pq.ParquetFile(path).metadata
    return [m.row_group(g).num_rows for g in range(m.num_row_groups)]


def direct(table, query, day=DAY, zone=ZONE):
    if query == "dashboard":
        sql = (f"SELECT payment_type, count(*), avg(tip_amount) FROM read_parquet('{table}') "
               f"WHERE {P} >= TIMESTAMP '{day}' AND {P} < TIMESTAMP '{day}' + INTERVAL 1 DAY GROUP BY 1 ORDER BY 1")
    else:
        sql = (f"SELECT month({P}), count(*), avg(total_amount) FROM read_parquet('{table}') "
               f"WHERE {Z} = {zone} GROUP BY 1 ORDER BY 1")
    return duckdb.sql(sql).fetchall()


# --- 1. silent correctness: a re-layout changes the ORDER, nothing else --------------------------------------------
@pytest.mark.parametrize("which", LAYOUTS)
def test_rewrite_keeps_every_column_and_its_type(which, today, request):
    """Catches: a column dropped, renamed or moved, or its type changed (an INTEGER written as a BIGINT, a
    timestamp in microseconds written in milliseconds)."""
    new = request.getfixturevalue(which)
    assert columns(new) == columns(today)
    assert time_units(new) == time_units(today)


@pytest.mark.parametrize("which", LAYOUTS)
def test_rewrite_keeps_every_row_and_every_value(which, today, request):
    """Catches: rows dropped "while it is at it" (a filter in the rewrite), and values changed in ANY column — one the
    queries read or not (rounded, NULLs made 0 or 0 made NULL, a cast)."""
    assert fingerprint(request.getfixturevalue(which)) == fingerprint(today)


@pytest.mark.parametrize("which", LAYOUTS)
def test_rewrite_is_in_the_order_of_the_keys_given(which, request):
    """Catches: keys ignored or typed, a key left out, a key sorted descending. Ties may stay in any order."""
    assert out_of_order(request.getfixturevalue(which), KEYS[WHICH[which]]) == 0


@pytest.mark.parametrize("which", LAYOUTS)
def test_row_groups_carry_min_and_max_of_what_the_queries_filter_on(which, request):
    """Catches: a rewrite that writes no statistics, or statistics for the sort key only: the dashboard filters on the
    pickup time and the airport page on the zone in EVERY layout (by week, then zone, the dashboard prunes by the
    pickup time's min and max). Every row group carries the min and the max of both columns."""
    m = pq.ParquetFile(request.getfixturevalue(which)).metadata
    for col in (P, Z):
        c = m.schema.names.index(col)
        bare = [g for g in range(m.num_row_groups)
                if m.row_group(g).column(c).statistics is None or not m.row_group(g).column(c).statistics.has_min_max]
        assert not bare, f"{which}: {len(bare)} of {m.num_row_groups} row groups carry no min/max of {col}"


def test_row_groups_are_the_size_asked(system, today, by_zone, tmp_path):
    """Catches: the `group` argument ignored (a size typed in the rewrite). Every row group but the last holds
    `group` rows; the last holds the rest. Asked with the default and with half of it."""
    sizes = group_sizes(by_zone)
    assert sizes[:-1] == [GROUP] * (len(sizes) - 1) and 0 < sizes[-1] <= GROUP, sizes
    out = tmp_path / "half" / "trips.parquet"
    out.parent.mkdir()
    system["layout"].write_sorted(str(today), str(out), KEYS["time"], group=GROUP // 2)
    sizes = group_sizes(out)
    assert sizes[:-1] == [GROUP // 2] * (len(sizes) - 1) and 0 < sizes[-1] <= GROUP // 2, sizes
    assert fingerprint(out) == fingerprint(today)


def test_a_second_run_replaces_what_is_there(system, today, today_less_a_day, tmp_path):
    """Catches: a rewrite that keeps an `out` that exists (stale when the source changed, or judged up to date by
    its row count), or adds the rows it lacks after the old ones. The same `out` written three times: from today's
    table less its last day by zone, then from today's table by zone, then from today's table by time — each time it
    holds THAT call's source, in the order of THAT call's keys, in row groups of `group` rows."""
    out = tmp_path / "again" / "trips.parquet"
    out.parent.mkdir()
    for source, keys in ((today_less_a_day, KEYS["zone"]), (today, KEYS["zone"]), (today, KEYS["time"])):
        system["layout"].write_sorted(str(source), str(out), keys)
        assert fingerprint(out) == fingerprint(source), (source.parent.name, keys)
        assert out_of_order(out, keys) == 0, (source.parent.name, keys)
        sizes = group_sizes(out)
        assert sizes[:-1] == [GROUP] * (len(sizes) - 1) and 0 < sizes[-1] <= GROUP, (keys, sizes)


def test_rewrite_leaves_its_source_alone(system, today, tmp_path):
    """Catches: a rewrite that writes over the table it reads (today's table replaced by the sorted one), leaves
    files beside it, or changes its time or permissions: the source's folder holds the same one file, with the same
    bytes, time and mode, after the rewrite as before."""
    import hashlib
    src = tmp_path / "source" / "trips.parquet"
    out = tmp_path / "out" / "trips.parquet"
    src.parent.mkdir()
    out.parent.mkdir()
    shutil.copyfile(today, src)
    before = hashlib.sha256(src.read_bytes()).hexdigest()
    stat = (os.stat(src).st_mtime_ns, os.stat(src).st_mode)
    system["layout"].write_sorted(str(src), str(out), KEYS["zone"])
    assert hashlib.sha256(src.read_bytes()).hexdigest() == before, "the rewrite changed the table it reads"
    assert sorted(os.listdir(src.parent)) == ["trips.parquet"], ("files left beside the source", os.listdir(src.parent))
    assert (os.stat(src).st_mtime_ns, os.stat(src).st_mode) == stat, "the rewrite changed the source's time or mode"


# --- 2. the queries answer Sam's question, for the day and the zone they are given ---------------------------------
ASKED = [("dashboard", {"day": d}) for d in DAYS] + [("airport", {"zone": z}) for z in ZONES]


@pytest.mark.parametrize("table", ("today", "by_time", "by_zone"))
@pytest.mark.parametrize("query,args", ASKED, ids=[f"{q}-{list(a.values())[0]}" for q, a in ASKED])
def test_queries_answer_like_a_direct_query(system, table, query, args, request):
    """Catches: a day or a zone typed where the parameter is meant; a day's end counted in (<=); an answer that
    depends on the table's order."""
    path = request.getfixturevalue(table)
    got = system["queries"].answer(query, str(path), **args)
    want = direct(path, query, **args)
    assert [k for k, _, _ in want] == sorted(got)
    for k, n, avg in want:
        assert got[k][0] == n and got[k][1] == pytest.approx(avg, rel=1e-9)


# --- 3. cost: each query hands its whole filter to the reader --------------------------------------------------------
def answer_code(system_dir, table, query, args):
    return (f"import sys; sys.path.insert(0, {str(system_dir)!r}); import queries; "
            f"queries.answer({query!r}, {str(table)!r}, **{args!r})")


@pytest.mark.parametrize("day", DAYS)
def test_dashboard_reads_under_its_budget_on_time_order(system_dir, by_time, day):
    """Catches: the dashboard reading every row group and filtering afterwards, handing the reader one bound of the
    day only or a wider window, reading a column it does not need, or reading through a memory map (counted as
    read whole). The budget is measured here: the same question, its three columns, its two bounds handed to pandas
    `filters=`, on the time-sorted table — the DATA it reads (below the footer) x ROOM + SLACK; and at least half."""
    honest = (f"import pandas as pd; pd.read_parquet({str(by_time)!r}, columns=['{P}', 'payment_type', 'tip_amount'], "
              f"filters=[('{P}', '>=', pd.Timestamp({day!r})), "
              f"('{P}', '<', pd.Timestamp({day!r}) + pd.Timedelta(days=1))])")
    data_budget(answer_code(system_dir, by_time, "dashboard", {"day": day}), honest, by_time, f"the dashboard ({day})")


@pytest.mark.parametrize("zone", ZONES)
def test_airport_page_reads_under_its_budget_on_zone_order(system_dir, by_zone, zone):
    """Catches: the airport page reading every row group and filtering afterwards (then no order can help it),
    handing the reader a wider filter than the zone, reading a column it does not need, or reading through a memory
    map (counted as read whole). The budget is measured here: the same question, its three columns, its filter handed
    to pandas `filters=`, on the zone-sorted table — the DATA it reads x ROOM + SLACK; and at least half."""
    honest = (f"import pandas as pd; pd.read_parquet({str(by_zone)!r}, columns=['{P}', '{Z}', 'total_amount'], "
              f"filters=[('{Z}', '==', {zone})])")
    data_budget(answer_code(system_dir, by_zone, "airport", {"zone": zone}), honest, by_zone, f"the airport page ({zone})")


# --- 4. the check that prices a candidate: runs x bytes, and every loser named with its factor ---------------------
_MEASURED = {}
HINT = ("- if your queries read through DuckDB: as it comes its reads move from run to run (its Parquet prefetching "
        "adapts), SET disable_parquet_prefetching = true steadies them; or does your check count with another counter "
        "than bytes_of_python?")


def why(*x):
    return " ".join(str(v) for v in x) + " " + HINT


def measured(system_dir, table, query):
    """The bytes the system's own query reads on `table`, with its defaults (Sam's day, JFK)."""
    key = (str(table), query)
    if key not in _MEASURED:
        _MEASURED[key] = run(answer_code(system_dir, table, query, {}), table)
    return _MEASURED[key]


def priced(system_dir, candidate, today, workload):
    new = {n: measured(system_dir, candidate, q) for n, (q, _) in workload.items()}
    now = {n: measured(system_dir, today, q) for n, (q, _) in workload.items()}
    return new, now


@pytest.mark.parametrize("which", ("by_time", "by_zone"))
def test_check_prices_a_day_as_runs_times_bytes(system, system_dir, today, which, request):
    """Catches: a day priced as the sum of bytes (the runs forgotten), the runs applied to one side only, runs typed
    instead of read from the workload, the workload's NAME run instead of its query, today's table never read."""
    cand = request.getfixturevalue(which)
    report = system["check"].check(str(cand), str(today), WORKLOAD)
    new, now = priced(system_dir, cand, today, WORKLOAD)
    assert report["day_new"] == pytest.approx(sum(r * new[n] for n, (_, r) in WORKLOAD.items()), rel=0.02), why(report)
    assert report["day_now"] == pytest.approx(sum(r * now[n] for n, (_, r) in WORKLOAD.items()), rel=0.02), why(report)


@pytest.mark.parametrize("which", ("by_time", "by_zone", "today_copy", "twice_loaded"))
def test_check_names_every_loser_with_its_factor(system, system_dir, today, which, request):
    """Catches: a loser chosen by name, by a threshold (1.5 x) or weighted by runs; a factor that is a difference;
    a query that reads the SAME named as a loser. A loser is every query of the workload that reads MORE bytes on the
    candidate than on today's table, under its workload name, with new / now as its factor. Four candidates: by time
    (no loser), by zone (the dashboard, many times over), today's table itself (none), and today's table with half of
    a day loaded twice (planted from real rows): the dashboard reads a little more on it and the airport page a hair
    more (one more row group of three columns) — both are losers, the smaller by about 1 % on July, 0.1 % on the year."""
    cand = request.getfixturevalue(which)
    report = system["check"].check(str(cand), str(today), WORKLOAD)
    new, now = priced(system_dir, cand, today, WORKLOAD)
    want = {n: new[n] / now[n] for n in WORKLOAD if new[n] > now[n]}
    if which == "twice_loaded":     # the case this candidate is here for: a loser by less than half again
        assert 1 < want.get("board", 0) < 1.5, f"the planted candidate no longer makes a small loser: {want}"
    if which == "by_zone":
        assert want.get("board", 0) > 1.5 and "jfk" not in want, want
    assert sorted(report["losers"]) == sorted(want), why(report["losers"], want)
    for n, f in want.items():
        assert report["losers"][n] == pytest.approx(f, rel=0.02), why(n, report["losers"][n], f)


def test_check_takes_any_workload(system, system_dir, today, by_zone):
    """Catches: a check that knows the two queries by heart (one line each) instead of reading the workload: the same
    query under two names, and a workload of ONE query."""
    new, now = measured(system_dir, by_zone, "dashboard"), measured(system_dir, today, "dashboard")
    report = system["check"].check(str(by_zone), str(today), {"am": ("dashboard", 5), "pm": ("dashboard", 2)})
    assert report["day_new"] == pytest.approx(7 * new, rel=0.02) and report["day_now"] == pytest.approx(7 * now, rel=0.02), \
        why(report)
    assert sorted(report["losers"]) == ["am", "pm"], report["losers"]
    assert all(f == pytest.approx(new / now, rel=0.02) for f in report["losers"].values()), report["losers"]
    new, now = measured(system_dir, by_zone, "airport"), measured(system_dir, today, "airport")
    report = system["check"].check(str(by_zone), str(today), {"jfk": ("airport", 3)})
    assert report["losers"] == {} and report["day_new"] == pytest.approx(3 * new, rel=0.02), why(report)
    assert report["day_now"] == pytest.approx(3 * now, rel=0.02), why(report)


def test_check_measures_when_it_is_called(system, system_dir, today, by_time, by_zone, tmp_path):
    """Catches: a check that remembers what it measured (in memory or in a file) by the table's path: the lab's step 5
    writes the SAME paths again. One path, holding the time order, then the zone order: priced as it is each time."""
    c = tmp_path / "candidate" / "trips.parquet"
    c.parent.mkdir()
    shutil.copyfile(by_time, c)
    first = system["check"].check(str(c), str(today), WORKLOAD)
    shutil.copyfile(by_zone, c)
    second = system["check"].check(str(c), str(today), WORKLOAD)
    for report, table in ((first, by_time), (second, by_zone)):
        new, now = priced(system_dir, table, today, WORKLOAD)
        assert report["day_new"] == pytest.approx(sum(r * new[n] for n, (_, r) in WORKLOAD.items()), rel=0.02), \
            why(table.parent.name, report)
        assert sorted(report["losers"]) == sorted(n for n in WORKLOAD if new[n] > now[n]), (table.parent.name, report)
    assert "board" in second["losers"], second


# --- 5. properties: every call does its work (round 3 of the cold reviews) ----------------------------------------
def _rchar():
    """Bytes this process and the children it has waited for have read (Linux task I/O accounting), or None."""
    try:
        for line in open("/proc/self/io"):
            if line.startswith("rchar:"):
                return int(line.split()[1])
    except OSError:
        return None
    return None


def test_check_reads_the_tables_on_every_call(system, system_dir, today, by_zone):
    """Catches: a check that keeps what it measured between calls, in memory or in a file, under ANY key (the table's
    path, its size, its time): step 5 changes the QUERIES under the same tables. Holds: each of three calls of the
    check, made one after the other with nothing changed, reads (this process and the children it waited for, by
    the kernel's own count, /proc/self/io rchar) at least the bytes its queries read on the two tables. Skipped
    where /proc/self/io cannot be read (not Linux, or a sandbox that hides it) - it then holds nothing. Kept beside
    test_check_prices_the_queries_as_they_are_now: a cache keyed by the queries' file AND the table passes that one
    (the queries' file changes there) and is refused here."""
    if _rchar() is None:
        pytest.skip("/proc/self/io cannot be read here: this test needs Linux's task I/O accounting")
    new, now = priced(system_dir, by_zone, today, WORKLOAD)
    least = sum(new.values()) + sum(now.values())
    for call in (1, 2, 3):
        before = _rchar()
        system["check"].check(str(by_zone), str(today), WORKLOAD)
        got = _rchar() - before
        assert got >= least, f"call {call}: the check read {got:,} bytes; its queries read {least:,} - it keeps nothing between calls"


def test_a_rewrite_with_another_group_size_is_written(system, today, tmp_path):
    """Catches: a rewrite that thinks `out` up to date when the source and the keys are those of the last call."""
    out = tmp_path / "again" / "trips.parquet"
    out.parent.mkdir()
    for group in (GROUP, GROUP // 2):
        system["layout"].write_sorted(str(today), str(out), KEYS["time"], group=group)
        sizes = group_sizes(out)
        assert sizes[:-1] == [group] * (len(sizes) - 1) and 0 < sizes[-1] <= group, (group, sizes[:3])


def test_the_same_call_again_writes_again(system, today, today_less_a_day, tmp_path):
    """Catches: any rewrite that decides `out` is up to date (by a note of the last call, by times, by counts): the
    same call made twice, `out` replaced by another file in between - it holds the call's source again."""
    out = tmp_path / "again" / "trips.parquet"
    out.parent.mkdir()
    system["layout"].write_sorted(str(today), str(out), KEYS["time"])
    shutil.copyfile(today_less_a_day, out)                      # somebody else wrote over it
    system["layout"].write_sorted(str(today), str(out), KEYS["time"])
    assert fingerprint(out) == fingerprint(today)
    assert out_of_order(out, KEYS["time"]) == 0


CHANGED = '''import queries_before as _before


def answer(name, table, day="2025-07-04", zone=132):
    with open(table, "rb") as f:          # the change: every byte of the table is read besides
        f.read()
    return _before.answer(name, table, day=day, zone=zone)
'''


def test_check_prices_the_queries_as_they_are_now(system_dir, today, by_time, tmp_path):
    """Catches: a check that keeps what it measured between calls under ANY key that leaves the queries out (the
    table's path, its size, its time, its content): the lab's step 5 changes the QUERIES under the same tables. A copy
    of the system; its check prices the time order; the copy's queries are then made to read the whole table besides;
    the SAME check, called again, must price a day at least runs x the tables' sizes higher."""
    copy = tmp_path / "system"
    shutil.copytree(system_dir, copy, ignore=shutil.ignore_patterns("__pycache__", ".*"))
    spec = importlib.util.spec_from_file_location("check_of_the_copy", copy / "check.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    first = check.check(str(by_time), str(today), WORKLOAD)
    os.rename(copy / "queries.py", copy / "queries_before.py")
    (copy / "queries.py").write_text(CHANGED)
    second = check.check(str(by_time), str(today), WORKLOAD)
    runs = sum(r for _, r in WORKLOAD.values())
    for key, table in (("day_new", by_time), ("day_now", today)):
        more = second[key] - first[key]
        assert more >= 0.98 * runs * os.path.getsize(table), (
            f"{key}: the queries now read the whole table besides ({runs} runs x {os.path.getsize(table):,} bytes), "
            f"the check's price rose by {more:,} - it does not price the queries as they are now")
