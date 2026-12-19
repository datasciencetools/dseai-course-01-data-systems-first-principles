# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Shared settings and helpers for the trip store (ticket OPS-412).

Layout of the store (everything is derived from the vendor's CSV files and can
be rebuilt from them with `ingest.py --rebuild`):

    store/
      trips/<csv stem>.parquet        every row and every column of one CSV,
                                      typed, sorted by pickup time, compressed
      daily_by_file/<csv stem>.parquet  that file's rows counted per pickup date
      daily_fares.parquet             the per-day totals of all files: the ONLY
                                      file the dashboard's script reads
      manifest.json                   which CSV (size, mtime) each part came from
"""
from __future__ import annotations

import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Where the vendor's monthly CSV exports land (read-only for us).
CSV_DIR = Path(os.environ.get(
    "TRIPS_CSV_DIR",
    "/data/tlc/yellow-2025-csv"))
# Where our derived files live.
STORE_DIR = Path(os.environ.get("TRIPS_STORE_DIR", HERE / "store"))

TRIPS_DIR = STORE_DIR / "trips"
DAILY_BY_FILE_DIR = STORE_DIR / "daily_by_file"
DAILY_FARES = STORE_DIR / "daily_fares.parquet"
MANIFEST = STORE_DIR / "manifest.json"
LOCK = STORE_DIR / ".ingest.lock"

# A fare above this is counted apart in the daily totals ("big"), so that the
# dashboard can leave such rows out without reading the trips again.
BIG_FARE = 1000

# Column types, stated — never guessed per file, so that a month in which a
# column happens to be empty or whole-numbered does not change its type.
# Money is DECIMAL: sums and averages are exact to the cent.
MONEY = "DECIMAL(12,2)"
COLUMN_TYPES = {
    "VendorID": "SMALLINT",
    "tpep_pickup_datetime": "TIMESTAMP",
    "tpep_dropoff_datetime": "TIMESTAMP",
    "passenger_count": "SMALLINT",
    "trip_distance": "DOUBLE",
    "RatecodeID": "SMALLINT",
    "store_and_fwd_flag": "VARCHAR",
    "PULocationID": "SMALLINT",
    "DOLocationID": "SMALLINT",
    "payment_type": "SMALLINT",
    "fare_amount": MONEY,
    "extra": MONEY,
    "mta_tax": MONEY,
    "tip_amount": MONEY,
    "tolls_amount": MONEY,
    "improvement_surcharge": MONEY,
    "total_amount": MONEY,
    "congestion_surcharge": MONEY,
    "Airport_fee": MONEY,
    "cbd_congestion_fee": MONEY,
}
# Without these two the tile cannot be computed: a file lacking one is refused.
REQUIRED_COLUMNS = ("tpep_pickup_datetime", "fare_amount")


def list_sources(csv_dir: Path = CSV_DIR) -> dict[str, dict]:
    """The CSV files in the vendor's folder: name -> size and mtime.

    A directory listing only: no byte of any file is read.
    """
    out = {}
    with os.scandir(csv_dir) as it:
        for e in it:
            if e.is_file() and e.name.lower().endswith(".csv"):
                st = e.stat()
                out[e.name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    return dict(sorted(out.items()))


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text())
    return {"version": 1, "sources": {}}


def write_atomic(path: Path, data: bytes) -> None:
    """Readers see the old file or the new one, never half of one."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def sql_str(s: str | os.PathLike) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def process_bytes_read() -> int | None:
    """Bytes this process has asked the operating system to read, so far.

    Linux only (/proc/self/io, `rchar`): it counts every read call, whether the
    disk or the page cache answered — the number a storage bill would follow.
    """
    try:
        for line in Path("/proc/self/io").read_text().splitlines():
            if line.startswith("rchar:"):
                return int(line.split()[1])
    except OSError:
        pass
    return None
