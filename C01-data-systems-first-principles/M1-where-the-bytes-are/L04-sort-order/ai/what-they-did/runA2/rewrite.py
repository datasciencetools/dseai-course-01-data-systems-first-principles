# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Rewrite Sam's trips table so the dashboard and the airport page read less.

Same rows, same 20 columns, same types - only the ORDER of the rows and the row-group size change.

Sort key:
  1. a "zone block": each airport pickup zone is a block of its own (1 Newark, 132 JFK, 138 LaGuardia),
     and the zones BETWEEN them form blocks too (2-131, 133-137, 139-265);
  2. inside each block, by tpep_pickup_datetime.

Why: a Parquet reader skips a row group only when its min/max statistics rule the filter out.
  - "PULocationID = 132" then matches only JFK's own block: every other row group's PULocationID
    range (e.g. 2-131 or 139-265) does not contain 132. (Lumping all non-airport zones into one block
    does NOT work: its row groups span 2-265, which contains 132, so they are all read.)
  - "pickup on day D" matches about one row group per block (7 blocks), because each block is in
    time order - a little more than the original's 3, still about 2% of the file.
A single plain sort cannot serve both: sorted by time, JFK trips sit in every row group; sorted by
zone, every row group holds every day.

Run: python rewrite.py            (about a minute or two; DuckDB spills to ./tmp under a 3 GB limit)
"""
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "table" / "trips.parquet"          # read-only, never written
OUT_DIR = HERE / "table"
OUT = OUT_DIR / "trips.parquet"
AIRPORT_ZONES = (1, 132, 138)                            # Newark, JFK, LaGuardia
ROW_GROUP_SIZE = 122_880                                 # same size as the original's row groups


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".parquet.part")
    con = duckdb.connect()
    con.execute("SET memory_limit='3GB'")
    con.execute(f"SET temp_directory='{HERE / 'tmp'}'")
    # CASE: an airport zone is its own block; any other zone goes to the block after the
    # nearest airport zone below it (zones below the first airport, if any, to block 0).
    whens = [f"WHEN PULocationID = {z} THEN {2 * i + 1}" for i, z in enumerate(sorted(AIRPORT_ZONES))]
    whens += [f"WHEN PULocationID > {z} THEN {2 * i + 2}"
              for i, z in reversed(list(enumerate(sorted(AIRPORT_ZONES))))]
    block = "CASE " + " ".join(whens) + " ELSE 0 END"
    src_schema = pq.read_schema(SRC)
    # Step 1: DuckDB sorts out of core (spilling to ./tmp) into a scratch file.
    sorted_tmp = OUT_DIR / "sorted.scratch.parquet"
    con.execute(f"""
        COPY (
            SELECT *
            FROM read_parquet('{SRC}')
            ORDER BY {block},
                     tpep_pickup_datetime
        ) TO '{sorted_tmp}' (FORMAT parquet, COMPRESSION zstd)
    """)
    # Step 2: pyarrow streams it back out with the source's exact schema (DuckDB marks columns
    # that had no nulls as NOT NULL) and in row groups of exactly ROW_GROUP_SIZE rows.
    reader = pq.ParquetFile(sorted_tmp).iter_batches(batch_size=ROW_GROUP_SIZE)
    with pq.ParquetWriter(tmp, src_schema, compression="zstd", write_statistics=True) as w:
        pending, n = [], 0
        for batch in reader:
            pending.append(batch.cast(src_schema))
            n += batch.num_rows
            while n >= ROW_GROUP_SIZE:
                t = pa.Table.from_batches(pending, schema=src_schema)
                w.write_table(t.slice(0, ROW_GROUP_SIZE), row_group_size=ROW_GROUP_SIZE)
                rest = t.slice(ROW_GROUP_SIZE)
                pending, n = rest.to_batches(), rest.num_rows
        if n:
            w.write_table(pa.Table.from_batches(pending, schema=src_schema), row_group_size=ROW_GROUP_SIZE)
    sorted_tmp.unlink()

    # Proof that nothing was lost or changed: row count, schema, and an order-independent
    # fingerprint of every value of every row must match the source.
    def fingerprint(path) -> tuple:
        return con.execute(f"""
            SELECT count(*), sum(hash(COLUMNS(*))::HUGEINT)
            FROM read_parquet('{path}')
        """).fetchone()

    src_fp, out_fp = fingerprint(SRC), fingerprint(tmp)
    assert src_fp == out_fp, (src_fp, out_fp)
    assert src_schema.equals(pq.read_schema(tmp), check_metadata=False), "schema changed"
    tmp.replace(OUT)

    meta = pq.ParquetFile(OUT).metadata
    print(f"wrote {OUT}: {meta.num_rows:,} rows, {meta.num_row_groups} row groups, "
          f"{OUT.stat().st_size / 1e6:,.0f} MB (source {SRC.stat().st_size / 1e6:,.0f} MB); "
          f"row count and per-column fingerprints match the source")


if __name__ == "__main__":
    main()
