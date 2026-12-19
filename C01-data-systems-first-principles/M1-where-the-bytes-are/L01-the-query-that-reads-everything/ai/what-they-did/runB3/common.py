# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Shared paths and helpers for the fares tile (OPS-412). Standard library only."""
from __future__ import annotations

import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The vendor's monthly CSV exports (read-only for us). Override with FARES_SOURCE_DIR.
SOURCE_DIR = Path(os.environ.get(
    "FARES_SOURCE_DIR",
    "/data/tlc/yellow-2025-csv",
))

# Everything we build lives here. Override with FARES_STORE_DIR.
STORE_DIR = Path(os.environ.get("FARES_STORE_DIR", HERE / "store"))
TRIPS_DIR = STORE_DIR / "trips"                    # trips/source_month=YYYY-MM/trips.parquet
SUMMARY = STORE_DIR / "fares_daily.json.gz"        # the ONE file a dashboard refresh reads
LOCK = STORE_DIR / ".ingest.lock"

SOURCE_NAME = re.compile(r"^yellow_tripdata_(\d{4}-\d{2})\.csv$")

# A fare above this is treated as a meter/keying error, not a fare (see NOTES.md, "The average").
FARE_CAP = 5000.0


def list_sources(source_dir: Path = SOURCE_DIR) -> dict[str, dict]:
    """The monthly exports in the folder, by month: {'2025-01': {name, size, mtime_ns}}.

    A directory listing only: no file content is read.
    """
    found: dict[str, dict] = {}
    with os.scandir(source_dir) as it:
        for entry in it:
            m = SOURCE_NAME.match(entry.name)
            if not m or not entry.is_file():
                continue
            st = entry.stat()
            found[m.group(1)] = {"name": entry.name, "size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return dict(sorted(found.items()))


def io_bytes() -> int:
    """Bytes this process has asked the operating system to read so far (Linux: /proc/self/io rchar).

    It counts every read() the process made, whether the kernel served it from disk or from its
    cache -- which is what a cloud store bills: the bytes requested, not the bytes that missed a cache.
    """
    try:
        with open("/proc/self/io") as f:
            for line in f:
                if line.startswith("rchar:"):
                    return int(line.split()[1])
    except OSError:
        pass
    return -1


def human(n: int) -> str:
    x = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if x < 1024 or unit == "GB":
            return f"{x:,.0f} {unit}" if unit == "B" else f"{x:,.1f} {unit}"
        x /= 1024
    return f"{n} B"
