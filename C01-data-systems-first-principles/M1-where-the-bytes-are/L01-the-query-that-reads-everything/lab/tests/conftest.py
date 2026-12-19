# DSEAI · Course 1 · Lesson 1 — The query that reads everything · lab/tests/conftest.py
"""What the tests test: the system in DSEAI_LAB_SYSTEM (default: lab/my_system, written by the lab notebook's
%%writefile cells). The data: the same DSEAI_MODE / DSEAI_DATA as the notebooks (sample = July 2025), and the vendor's
next files written by next_month.py from the slice's last month (the same bytes for everyone)."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[3]
sys.path.insert(0, str(LAB))                      # bytes.py, next_month.py
import next_month                                 # noqa: E402


def _system_dir():
    return Path(os.environ.get("DSEAI_LAB_SYSTEM", LAB / "my_system")).resolve()


def _load(name):
    path = _system_dir() / f"{name}.py"
    if not path.exists():
        pytest.fail(f"{path} does not exist: run the lab notebook first (its %%writefile cells write the system)")
    spec = importlib.util.spec_from_file_location(f"lab_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def system_dir():
    return _system_dir()


@pytest.fixture(scope="session")
def system():
    return {n: _load(n) for n in ("ingest", "tile", "averages")}


@pytest.fixture(scope="session")
def slice_files():
    """The city's slice as the vendor's CSV files: July 2025 (sample mode) or the twelve months of 2025 (full)."""
    mode = os.environ.get("DSEAI_MODE", "sample")
    data = Path(os.environ.get("DSEAI_DATA", REPO / "data" / "tlc")).resolve()
    folder = (data / "sample" if mode == "sample" else data) / "yellow-2025-csv"
    files = sorted(folder.glob("yellow_tripdata_*.csv"))
    if not files:
        pytest.fail(f"no CSV slice in {folder}: run `python data/get_data.py --sample --csv` (START-HERE.md)")
    return files


@pytest.fixture(scope="session")
def made(slice_files, tmp_path_factory):
    """The vendor's next files (next_month.py): whole, drifted (a 21st column), broken (a line that does not parse),
    arriving (cut off mid-line)."""
    out = tmp_path_factory.mktemp("next")
    return dict(zip(("whole", "drifted", "broken", "arriving"),
                    (Path(p) for p in next_month.main(str(slice_files[0].parent), str(out)))))


@pytest.fixture(scope="session")
def vendor(slice_files, made):
    """The vendor's files every store under test is built from: the slice AND the next month's whole file - so a
    store always holds at least two monthly files, in sample mode too."""
    return list(slice_files) + [made["whole"]]


def copy_vendor(files, where):
    """A vendor folder of our own: symbolic links to the files, so a test can add or replace files beside them. Nothing
    makes the links read-only: a test never writes through one (it removes the link first), and a system must not
    change a vendor file at all (the bad-input tests check every file's size and time of change)."""
    where.mkdir(parents=True)
    for f in files:
        os.symlink(f, where / f.name)
    return where


@pytest.fixture(scope="session")
def store(system, vendor, tmp_path_factory):
    base = tmp_path_factory.mktemp("built")
    v = copy_vendor(vendor, base / "vendor")
    system["ingest"].ingest(str(v), str(base / "store"))
    return base / "store"
