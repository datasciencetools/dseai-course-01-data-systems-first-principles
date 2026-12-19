# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · lab/tests/conftest.py
"""What the tests test: the system in DSEAI_LAB_SYSTEM (default: lab/my_system, written by the lab notebook's
%%writefile cells), on today's table built from the TLC files of the same DSEAI_MODE / DSEAI_DATA as the notebooks.
The other tables they use are made HERE from today's real rows (none is invented): today's table less its last
day, a copy of today's table, and today's table with half of 4 July's trips loaded a second time."""
import importlib.util
import os
import shutil
import sys
from pathlib import Path

import duckdb
import pytest

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[3]
sys.path.insert(0, str(LAB))
P, Z = "tpep_pickup_datetime", "PULocationID"
DAY, ZONE = "2025-07-04", 132            # the queries' defaults (Sam's message)
DAYS = (DAY, "2025-07-31")               # the dashboard is asked twice: Sam's day, and the month's last day
ZONES = (ZONE, 161)                      # the airport page twice: JFK, and Midtown Center (its neighbours are big zones)
GROUP = 122880                           # write_sorted's default row group
KEYS = {"time": [P], "zone": [Z, P],
        "week_zone": [f"date_trunc('week', {P})", Z, P]}   # keys are DuckDB SQL expressions over the table's columns


def _system_dir():
    return Path(os.environ.get("DSEAI_LAB_SYSTEM", LAB / "my_system")).resolve()


def copy_of(rel, out, where=""):
    """Write the rows of `rel` (in their order) to one Parquet file, as today's table is written."""
    con = duckdb.connect()
    con.sql("SET preserve_insertion_order = true")
    con.sql(f"COPY (SELECT * FROM {rel} {where}) TO '{out}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {GROUP})")
    return out


@pytest.fixture(scope="session", autouse=True)
def one_timeout_is_enough():
    """A measured command that does not end (a reader handed an open Python file) is waited for ONCE: every later
    measurement of this run fails at once with the same message, instead of each waiting out the time limit."""
    import bytes as counter
    real, seen = counter._strace, []

    def guarded(cmd, cwd, env, timeout):
        if seen:
            raise RuntimeError(seen[0] + " (Not measured again in this run: one measured command already did not end.)")
        try:
            return real(cmd, cwd, env, timeout)
        except RuntimeError as e:
            if "did not end within" in str(e):
                seen.append(str(e))
            raise
    counter._strace = guarded
    yield
    counter._strace = real


@pytest.fixture(scope="session")
def system_dir():
    return _system_dir()


@pytest.fixture(scope="session")
def system():
    sys.path.insert(0, str(_system_dir()))
    mods = {}
    for name in ("layout", "queries", "check"):
        path = _system_dir() / f"{name}.py"
        if not path.exists():
            pytest.fail(f"{path} does not exist: run the lab notebook first (its %%writefile cells write the system)")
        spec = importlib.util.spec_from_file_location(name, path)
        mods[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mods[name])
    return mods


@pytest.fixture(scope="session")
def today(tmp_path_factory):
    from make_table import make_table
    mode = os.environ.get("DSEAI_MODE", "sample")
    data = Path(os.environ.get("DSEAI_DATA", REPO / "data" / "tlc")).resolve()
    tlc = (data / "sample" if mode == "sample" else data) / "yellow-2025"
    if not sorted(tlc.glob("yellow_tripdata_*.parquet")):
        pytest.fail(f"no TLC files in {tlc}: run `python data/get_data.py --sample` (START-HERE.md)")
    return Path(make_table(str(tlc), str(tmp_path_factory.mktemp("today") / "trips.parquet")))


def _written(system, today, tmp_path_factory, which):
    out = tmp_path_factory.mktemp(which) / "trips.parquet"
    system["layout"].write_sorted(str(today), str(out), KEYS[which])
    return out


@pytest.fixture(scope="session")
def by_time(system, today, tmp_path_factory):
    return _written(system, today, tmp_path_factory, "time")


@pytest.fixture(scope="session")
def by_zone(system, today, tmp_path_factory):
    return _written(system, today, tmp_path_factory, "zone")


@pytest.fixture(scope="session")
def by_week_zone(system, today, tmp_path_factory):
    return _written(system, today, tmp_path_factory, "week_zone")


@pytest.fixture(scope="session")
def today_less_a_day(today, tmp_path_factory):
    """Today's table without the trips picked up on the month's last day (31 July): another source, real rows."""
    out = tmp_path_factory.mktemp("today-less") / "trips.parquet"
    return Path(copy_of(f"read_parquet('{today}')", out, f"WHERE CAST({P} AS DATE) <> DATE '{DAYS[1]}' "
                                                         f"OR {P} IS NULL"))


@pytest.fixture(scope="session")
def today_copy(today, tmp_path_factory):
    """Today's table itself, in another folder: a candidate on which no query reads more."""
    out = tmp_path_factory.mktemp("today-copy") / "trips.parquet"
    shutil.copyfile(today, out)
    return out


@pytest.fixture(scope="session")
def twice_loaded(today, tmp_path_factory):
    """Today's table with the trips of 4 July picked up in the first half of an hour loaded a second time, at its
    end (a duplicate load, real rows): the dashboard reads somewhat more on it than on today's table."""
    out = tmp_path_factory.mktemp("twice-loaded") / "trips.parquet"
    rel = (f"(SELECT * FROM read_parquet('{today}') UNION ALL SELECT * FROM read_parquet('{today}') "
           f"WHERE {P} >= TIMESTAMP '{DAY}' AND {P} < TIMESTAMP '{DAY}' + INTERVAL 1 DAY AND minute({P}) < 30)")
    return Path(copy_of(rel, out))
