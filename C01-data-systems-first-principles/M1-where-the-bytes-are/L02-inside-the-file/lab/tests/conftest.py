# DSEAI · Course 1 · Lesson 2 — Inside the file · lab/tests/conftest.py
"""What the tests test: the system in DSEAI_LAB_SYSTEM (default: lab/my_system, written by the lab notebook's
%%writefile cells), on the TLC's own Parquet files of the same DSEAI_MODE / DSEAI_DATA as the notebooks."""
import importlib.util
import os
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parents[1]
REPO = LAB.parents[3]
sys.path.insert(0, str(LAB))


def _system_dir():
    return Path(os.environ.get("DSEAI_LAB_SYSTEM", LAB / "my_system")).resolve()


@pytest.fixture(scope="session")
def system_dir():
    return _system_dir()


@pytest.fixture(scope="session")
def system():
    mods = {}
    for name in ("day", "footers", "rewrite"):
        path = _system_dir() / f"{name}.py"
        if not path.exists():
            pytest.fail(f"{path} does not exist: run the lab notebook first (its %%writefile cells write the system)")
        spec = importlib.util.spec_from_file_location(f"lab2_{name}", path)
        mods[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mods[name])
    return mods


@pytest.fixture(scope="session")
def tlc():
    mode = os.environ.get("DSEAI_MODE", "sample")
    data = Path(os.environ.get("DSEAI_DATA", REPO / "data" / "tlc")).resolve()
    folder = (data / "sample" if mode == "sample" else data) / "yellow-2025"
    if not sorted(folder.glob("yellow_tripdata_*.parquet")):
        pytest.fail(f"no TLC files in {folder}: run `python data/get_data.py --sample` (START-HERE.md)")
    return folder


@pytest.fixture(scope="session")
def rewritten(system, tlc, tmp_path_factory):
    """The system's rewrite of the TLC's files, once a session: (its folder, its report)."""
    out = tmp_path_factory.mktemp("rewrite")
    report = system["rewrite"].write_clean(str(tlc), str(out))
    return out, report
