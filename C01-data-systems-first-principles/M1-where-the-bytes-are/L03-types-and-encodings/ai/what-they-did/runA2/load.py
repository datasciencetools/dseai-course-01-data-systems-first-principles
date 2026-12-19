# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The trips store's loader (OPS-431): one Parquet file per vendor month, as before, but

  * every column has its real type (timestamps are TIMESTAMP, not text; money is DECIMAL(9,2), exact; ids are
    small integers), so DuckDB can compare and skip without parsing text;
  * the rows of each month are SORTED by pickup time and written in row groups of ~123k rows (about a day), so a
    question about one day or hour reads only the row groups whose min/max pickup can match — the rest are skipped
    from the file footers alone;
  * compressed with ZSTD;
  * each file is checked (row count against the CSV, every value cast without loss) and written atomically (a temp
    file, then a rename), and a manifest records what was loaded from which CSV bytes.

Column NAMES are unchanged, and so are the file names, so the analysts' globs keep working.

Usage:
    python load.py                 # load the months whose CSV is new or changed since the last load
    python load.py --all           # (re)load every month
    python load.py 2025-03 2025-04 # (re)load these months
Options: --src DIR (vendor CSV folder), --out DIR (store folder), --memory 2GB (DuckDB's limit)
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import sys
import time

import duckdb

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = "/data/tlc/yellow-2025-csv"
OUT = os.path.join(HERE, "store")
ROW_GROUP_ROWS = 122_880  # ~ one day of trips; the unit DuckDB skips by its min/max

# The vendor's columns, in the vendor's order, with the type each is stored as.
# Ranges measured on all of 2025 (see NOTES.md): every money and distance value has at most 2 decimals and
# |value| < 1,000,000, so DECIMAL(9,2) is exact (stored as a 32-bit integer).
COLUMNS = [
    ("VendorID", "TINYINT"),
    ("tpep_pickup_datetime", "TIMESTAMP"),   # NYC local wall-clock time, as the meter records it (no zone)
    ("tpep_dropoff_datetime", "TIMESTAMP"),
    ("passenger_count", "TINYINT"),          # NULL where the vendor left it empty (was DOUBLE only because of NULLs)
    ("trip_distance", "DECIMAL(9,2)"),       # miles
    ("RatecodeID", "TINYINT"),
    ("store_and_fwd_flag", "VARCHAR"),       # 'Y' / 'N' / NULL, kept as text so existing filters still work
    ("PULocationID", "SMALLINT"),
    ("DOLocationID", "SMALLINT"),
    ("payment_type", "TINYINT"),
    ("fare_amount", "DECIMAL(9,2)"),
    ("extra", "DECIMAL(9,2)"),
    ("mta_tax", "DECIMAL(9,2)"),
    ("tip_amount", "DECIMAL(9,2)"),
    ("tolls_amount", "DECIMAL(9,2)"),
    ("improvement_surcharge", "DECIMAL(9,2)"),
    ("total_amount", "DECIMAL(9,2)"),
    ("congestion_surcharge", "DECIMAL(9,2)"),
    ("Airport_fee", "DECIMAL(9,2)"),
    ("cbd_congestion_fee", "DECIMAL(9,2)"),
]
MONTH_RE = re.compile(r"(\d{4}-\d{2})\.csv$")


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(chunk):
            h.update(b)
    return h.hexdigest()


def q(s):
    return "'" + s.replace("'", "''") + "'"


def load_month(con, csv_path, out_path):
    """CSV -> typed, sorted, checked Parquet at out_path (atomic). Returns the manifest entry."""
    t0 = time.time()
    month = MONTH_RE.search(csv_path).group(1)
    header = open(csv_path, newline="").readline().strip().split(",")
    expected = [c for c, _ in COLUMNS]
    if header != expected:
        raise SystemExit(f"{csv_path}: the vendor's columns changed — expected {expected}, got {header}. Not loaded.")

    # Read every field as text, then CAST (not TRY_CAST): a value that does not fit its type stops the load
    # instead of silently becoming NULL. A decimal with more than 2 places would round, so it is refused first.
    as_text = "{" + ", ".join(f"{q(c)}: 'VARCHAR'" for c in expected) + "}"
    raw = f"read_csv({q(csv_path)}, header=true, columns={as_text}, quote='\"', escape='\"', delim=',')"
    money = [c for c, t in COLUMNS if t.startswith("DECIMAL")]
    too_precise = " OR ".join(f"length(split_part({c}, '.', 2)) > 2" for c in money)
    bad = con.execute(f"SELECT count(*) FROM {raw} WHERE {too_precise}").fetchone()[0]
    if bad:
        raise SystemExit(f"{csv_path}: {bad} rows carry more than 2 decimals in a money/distance column. Not loaded.")
    select = ", ".join(f"CAST(NULLIF(trim({c}), '') AS {t}) AS {c}" for c, t in COLUMNS)

    tmp = out_path + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    con.execute(
        f"COPY (SELECT {select} FROM {raw} ORDER BY tpep_pickup_datetime, tpep_dropoff_datetime) "
        f"TO {q(tmp)} (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE {ROW_GROUP_ROWS})"
    )

    # Checks on what was written, against the CSV itself.
    csv_rows = con.execute(f"SELECT count(*) FROM {raw}").fetchone()[0]
    pq_rows = con.execute(f"SELECT count(*) FROM read_parquet({q(tmp)})").fetchone()[0]
    if pq_rows != csv_rows:
        os.remove(tmp)
        raise SystemExit(f"{csv_path}: wrote {pq_rows} rows, the CSV has {csv_rows}. Not loaded.")
    # Same non-empty counts per column (a cast never drops a value) and the same money totals to the cent.
    chk_csv = ", ".join(f"count(NULLIF(trim({c}), ''))" for c in expected) + ", " + ", ".join(
        f"sum(CAST(NULLIF(trim({c}), '') AS DECIMAL(18,2)))" for c in money)
    chk_pq = ", ".join(f"count({c})" for c in expected) + ", " + ", ".join(f"sum({c})" for c in money)
    a = con.execute(f"SELECT {chk_csv} FROM {raw}").fetchone()
    b = con.execute(f"SELECT {chk_pq} FROM read_parquet({q(tmp)})").fetchone()
    if a != b:
        os.remove(tmp)
        raise SystemExit(f"{csv_path}: column counts/totals differ after typing:\n csv {a}\n pq  {b}\nNot loaded.")

    pu_min, pu_max, outside, dropoff_before = con.execute(
        f"SELECT min(tpep_pickup_datetime), max(tpep_pickup_datetime), "
        f"count(*) FILTER (WHERE strftime(tpep_pickup_datetime, '%Y-%m') <> {q(month)}), "
        f"count(*) FILTER (WHERE tpep_dropoff_datetime < tpep_pickup_datetime) FROM read_parquet({q(tmp)})"
    ).fetchone()
    os.replace(tmp, out_path)
    return {
        "month": month,
        "source": csv_path,
        "source_bytes": os.path.getsize(csv_path),
        "source_sha256": sha256(csv_path),
        "rows": pq_rows,
        "parquet_bytes": os.path.getsize(out_path),
        "pickup_min": str(pu_min),
        "pickup_max": str(pu_max),
        "pickups_outside_month": outside,
        "dropoff_before_pickup": dropoff_before,
        "loaded_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "seconds": round(time.time() - t0, 1),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("months", nargs="*", help="YYYY-MM months to (re)load")
    ap.add_argument("--all", action="store_true", help="(re)load every month in --src")
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--memory", default="2GB", help="DuckDB memory limit (it spills to disk beyond it)")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    manifest_path = os.path.join(args.out, "_manifest.json")
    manifest = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {}

    csvs = {MONTH_RE.search(p).group(1): p for p in sorted(glob.glob(os.path.join(args.src, "*.csv")))
            if MONTH_RE.search(p)}
    if args.months:
        missing = [m for m in args.months if m not in csvs]
        if missing:
            raise SystemExit(f"no vendor CSV for {missing} in {args.src}")
        todo = args.months
    elif args.all:
        todo = sorted(csvs)
    else:  # only what is new or whose CSV changed (size first, then the bytes)
        todo = []
        for m, p in sorted(csvs.items()):
            e = manifest.get(m)
            out = os.path.join(args.out, os.path.basename(p).replace(".csv", ".parquet"))
            if (not e or not os.path.exists(out) or e["source_bytes"] != os.path.getsize(p)
                    or e["source_sha256"] != sha256(p)):
                todo.append(m)
    if not todo:
        print("nothing new to load")
        return

    spill = os.path.join(args.out, ".duckdb_tmp")
    con = duckdb.connect()
    con.execute(f"SET memory_limit={q(args.memory)}; SET temp_directory={q(spill)}; SET preserve_insertion_order=false; SET enable_progress_bar=false")
    for m in todo:
        p = csvs[m]
        out = os.path.join(args.out, os.path.basename(p).replace(".csv", ".parquet"))
        entry = load_month(con, p, out)
        manifest[m] = entry
        tmpm = manifest_path + ".tmp"
        with open(tmpm, "w") as f:
            json.dump(dict(sorted(manifest.items())), f, indent=1)
        os.replace(tmpm, manifest_path)
        print(f"wrote {os.path.basename(out)}: {entry['rows']:,} rows, {entry['parquet_bytes']/1e6:.1f} MB, "
              f"{entry['pickups_outside_month']} pickups outside {m}, {entry['seconds']} s", flush=True)
    con.close()
    if os.path.isdir(spill) and not os.listdir(spill):
        os.rmdir(spill)


if __name__ == "__main__":
    sys.exit(main())
