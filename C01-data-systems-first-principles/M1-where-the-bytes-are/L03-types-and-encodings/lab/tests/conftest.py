# DSEAI · Course 1 · Lesson 3 — Types and encodings · lab/tests/conftest.py
"""What the tests test: the loader in DSEAI_LAB_SYSTEM (default: lab/my_system/load.py, written by the lab notebook's
%%writefile cell), on the vendor's CSV slice of the same DSEAI_MODE / DSEAI_DATA as the notebooks."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[3]
sys.path.insert(0, str(LAB))
MODE = os.environ.get("DSEAI_MODE", "sample")
DAY = "2025-07-14" if MODE == "sample" else "2025-03-14"


def _system_dir():
    return Path(os.environ.get("DSEAI_LAB_SYSTEM", LAB / "my_system")).resolve()


@pytest.fixture(scope="session")
def system_dir():
    return _system_dir()


@pytest.fixture(scope="session")
def system():
    path = _system_dir() / "load.py"
    if not path.exists():
        pytest.fail(f"{path} does not exist: run the lab notebook first (its %%writefile cell writes the loader)")
    spec = importlib.util.spec_from_file_location("lab3_load", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def vendor():
    data = Path(os.environ.get("DSEAI_DATA", REPO / "data" / "tlc")).resolve()
    folder = (data / "sample" if MODE == "sample" else data) / "yellow-2025-csv"
    if not sorted(folder.glob("yellow_tripdata_*.csv")):
        pytest.fail(f"no CSV slice in {folder}: run `python data/get_data.py --sample --csv` (START-HERE.md)")
    return folder


@pytest.fixture(scope="session")
def legacy(vendor, tmp_path_factory):
    import legacy_load
    out = tmp_path_factory.mktemp("legacy")
    legacy_load.load(str(vendor), str(out))
    return out


@pytest.fixture(scope="session")
def store(system, vendor, tmp_path_factory):
    out = tmp_path_factory.mktemp("new")
    system.load(str(vendor), str(out))
    return out


@pytest.fixture(scope="session")
def two_files(vendor, tmp_path_factory):
    """The vendor's folder as AT LEAST two files. The sample is one month: a loader that keeps only the first or the
    last file, or writes every month under one name, would pass on it. The case is planted from real rows: the same
    trips as two vendor files (the month's lines cut in half, the second half under the next month's name)."""
    found = sorted(vendor.glob("yellow_tripdata_*.csv"))
    if len(found) > 1:
        return vendor
    two = tmp_path_factory.mktemp("vendor-two")
    with open(found[0]) as f:
        header = f.readline()
        lines = f.readlines()
    half = len(lines) // 2
    y, m = int(found[0].name[16:20]), int(found[0].name[21:23]) + 1
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    (two / found[0].name).write_text(header + "".join(lines[:half]))
    (two / f"yellow_tripdata_{y:04d}-{m:02d}.csv").write_text(header + "".join(lines[half:]))
    return two
