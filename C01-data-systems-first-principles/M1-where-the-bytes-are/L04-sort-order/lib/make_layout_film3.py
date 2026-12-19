"""DSEAI · Course 1 · Lesson 4 — Sort order is a decision · make_layout_film3.py.
FILM 3 (the correction) of lesson 1.1.4: ONE more layout of the same table, the counter-example to "every gain
has a loser" (the claims audit of 2026-12-01, finding 3) — built again here, independently of the auditor's file.

  layouts-film3/day_zone/trips.parquet   sorted by the pickup's DAY, then zone, then pickup time; ONE file; every
                                         day in TWO row groups (its rows cut in half; a day of fewer than 2,000 rows
                                         in one), so no row group holds rows of two days. ZSTD, pyarrow's defaults,
                                         the same 20 columns and the same rows as layouts/delivered.

It reads work/<mode>/layouts/delivered/trips.parquet (never written) month by month — DuckDB sorts, pyarrow
writes — and writes only under work/<mode>/layouts-film3/. Run by lesson_tools.prepare() (or: python
make_layout_film3.py, from this folder). DuckDB's memory: $DSEAI_DUCKDB_MEMORY (default 8GB, as the film's
run, which also set 8 threads; the ORDER BY fixes the rows' order either way)."""
import os, sys, time
import duckdb, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lesson_tools as lt  # the CONFIG cell's environment: mode and data
SRC = os.path.join(lt.LAYOUTS, "delivered", "trips.parquet")
DEST = os.path.join(str(lt.WORK), "layouts-film3", "day_zone")
TMP = os.path.join(str(lt.WORK), "duckdb-spill")
P, Z, GROUPS_A_DAY, SMALL = "tpep_pickup_datetime", "PULocationID", 2, 2000

os.makedirs(DEST, exist_ok=True); os.makedirs(TMP, exist_ok=True)
out = os.path.join(DEST, "trips.parquet")
if os.path.exists(out):
    print(out, "exists: written already")
    raise SystemExit(0)
con = duckdb.connect()
MEM = os.environ.get("DSEAI_DUCKDB_MEMORY", "8GB")
con.sql(f"SET memory_limit = '{MEM}'; SET temp_directory = '{TMP}'")
schema = pq.read_schema(SRC)
months = [r[0] for r in con.sql(f"SELECT DISTINCT date_trunc('month', {P})::DATE FROM read_parquet('{SRC}') ORDER BY 1").fetchall()]
writer, rows, groups, t0 = pq.ParquetWriter(out + ".tmp", schema, compression="zstd"), 0, 0, time.time()
for m in months:
    t = con.sql(f"""SELECT * EXCLUDE (file_row_number) FROM read_parquet('{SRC}', file_row_number = true)
                    WHERE {P} >= DATE '{m}' AND {P} < DATE '{m}' + INTERVAL 1 MONTH
                    ORDER BY date_trunc('day', {P}), {Z}, {P}, file_row_number""").to_arrow_table().cast(schema)
    days = con.sql(f"SELECT date_trunc('day', {P}) AS d, count(*) FROM t GROUP BY d ORDER BY d").fetchall()
    at = 0
    for _, n in days:
        k = GROUPS_A_DAY if n >= SMALL else 1
        cuts = [at + n * i // k for i in range(k + 1)]
        for a, b in zip(cuts, cuts[1:]):
            writer.write_table(t.slice(a, b - a), row_group_size=b - a); groups += 1
        at += n
    assert at == t.num_rows
    rows += t.num_rows
    print(m, rows, groups, f"{time.time() - t0:.0f} s", flush=True)
writer.close(); os.rename(out + ".tmp", out)
print("day_zone rows", rows, "groups", groups, "bytes", os.path.getsize(out), f"{time.time() - t0:.0f} s")
