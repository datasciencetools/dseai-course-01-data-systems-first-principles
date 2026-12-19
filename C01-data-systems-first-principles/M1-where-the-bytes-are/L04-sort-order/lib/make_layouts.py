"""DSEAI · Course 1 · Lesson 4 — Sort order is a decision · make_layouts.py.
Write lesson 1.1.4's layouts of ONE table — the TLC's 2025 yellow-taxi trips, the eight strays of lesson 1.1.2
quarantined (a pickup more than one day outside its file's month) — each as ONE Parquet file, ZSTD, row groups of
122,880 rows (DuckDB's default), the same 20 columns and the same rows; only the ORDER differs:

  delivered/  the rows as they were delivered: month by month, each month's rows in the order the city's file holds them
  time/       sorted by pickup time
  zone/       sorted by pickup zone (PULocationID), then pickup time
  month_zone/ sorted by the pickup's month, then zone, then pickup time
  week_zone/  sorted by the pickup's ISO week start (date_trunc 'week'), then zone, then pickup time

DuckDB sorts (memory_limit 12GB, spilling to disk); pyarrow writes every row group at exactly 122,880 rows (the last one
less). The TLC files are read-only. Run by lesson_tools.prepare() (or: python make_layouts.py [name …], from this folder). DuckDB's memory: $DSEAI_DUCKDB_MEMORY (default 8GB; the film used 12GB — a smaller limit spills more to disk; the rows and their order are the same: the ORDER BY fixes them)"""
import os, shutil, sys, time
import duckdb, pyarrow as pa, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lesson_tools as lt  # the CONFIG cell's environment: mode and data
TLC = lt.TLC
OUT = lt.LAYOUTS
TMP = os.path.join(str(lt.WORK), "duckdb-spill")
GROUP = 122880
P = "tpep_pickup_datetime"
COLS = ['VendorID', 'tpep_pickup_datetime', 'tpep_dropoff_datetime', 'passenger_count', 'trip_distance', 'RatecodeID',
        'store_and_fwd_flag', 'PULocationID', 'DOLocationID', 'payment_type', 'fare_amount', 'extra', 'mta_tax',
        'tip_amount', 'tolls_amount', 'improvement_surcharge', 'total_amount', 'congestion_surcharge', 'Airport_fee',
        'cbd_congestion_fee']
ORDERS = {
    "delivered": "filename, file_row_number",
    "time": f"{P}, filename, file_row_number",
    "zone": f"PULocationID, {P}, filename, file_row_number",
    "month_zone": f"date_trunc('month', {P}), PULocationID, {P}, filename, file_row_number",
    "week_zone": f"date_trunc('week', {P}), PULocationID, {P}, filename, file_row_number",
}
# a file's month from its name (…_2025-07.parquet); a stray: more than one day outside it (lesson 1.1.2's rule)
CLEAN = f"""
WITH t AS (SELECT *, make_date(CAST(filename[-15:-12] AS INT), CAST(filename[-10:-9] AS INT), 1) AS m
           FROM read_parquet('{TLC}/*.parquet', filename = true, file_row_number = true))
SELECT {', '.join(COLS)}, filename, file_row_number FROM t
WHERE {P} >= m - INTERVAL 1 DAY AND {P} < m + INTERVAL 1 MONTH + INTERVAL 1 DAY"""


def write(name):
    os.makedirs(TMP, exist_ok=True)
    con = duckdb.connect()
    MEM = os.environ.get('DSEAI_DUCKDB_MEMORY', '8GB')
    con.sql(f"SET memory_limit = '{MEM}'; SET threads = 8; SET temp_directory = '{TMP}'; SET preserve_insertion_order = true")
    dest = os.path.join(OUT, name); shutil.rmtree(dest, ignore_errors=True); os.makedirs(dest)
    t0 = time.time()
    reader = con.sql(f"SELECT {', '.join(COLS)} FROM ({CLEAN}) ORDER BY {ORDERS[name]}").fetch_record_batch(GROUP)
    writer, buf, held, rows, groups = None, [], 0, 0, 0
    def flush(n):
        nonlocal writer, buf, held, rows, groups
        t = pa.Table.from_batches(buf).combine_chunks()
        part, rest = t.slice(0, n), t.slice(n)
        if writer is None:
            writer = pq.ParquetWriter(os.path.join(dest, "trips.parquet"), part.schema, compression="zstd")
        writer.write_table(part, row_group_size=GROUP)
        rows += part.num_rows; groups += 1
        buf = [b for b in rest.to_batches()] if rest.num_rows else []; held = rest.num_rows
    for batch in reader:
        buf.append(batch); held += batch.num_rows
        while held >= GROUP:
            flush(GROUP)
    if held:
        flush(held)
    writer.close()
    print(name, "rows", rows, "groups", groups, "bytes", os.path.getsize(os.path.join(dest, "trips.parquet")),
          f"{time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    for name in (sys.argv[1:] or list(ORDERS)):
        write(name)
