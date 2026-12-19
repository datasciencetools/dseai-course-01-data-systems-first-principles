# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""MEASURE a store: bytes stored per column (from the Parquet footers: the column chunks' compressed sizes, summed over
every row group of every file) and bytes READ by DuckDB per query (the process's own read counter, /proc/self/io
`rchar`: every byte DuckDB read from the files through read()/pread(), page cache or not; measured around the query
alone, on a fresh connection with DuckDB's file caches off). Usage: python tools/measure_store.py STORE_DIR OUT.json"""
import glob, json, os, statistics, sys, time
import duckdb, pyarrow.parquet as pq

P = "tpep_pickup_datetime"
DAY = f"{P} >= '2025-03-14' AND {P} < '2025-03-15'"
WEEK = f"{P} >= '2025-07-07' AND {P} < '2025-07-14'"
MONTH = f"{P} >= '2025-06-01' AND {P} < '2025-07-01'"
# The analysts' kind of question: a time filter and a few columns. The SAME text runs on the old store (pickup is
# text: a string compare) and the new one (pickup is a timestamp: DuckDB casts the literal).
QUERIES = {
    "day: trips, fares, tips": f"SELECT count(*), sum(fare_amount), avg(tip_amount) FROM s WHERE {DAY}",
    "day: the trips themselves (5 columns)": f"SELECT {P}, tpep_dropoff_datetime, PULocationID, DOLocationID, fare_amount FROM s WHERE {DAY} ORDER BY ALL",
    "week: trips and takings a day": f"SELECT CAST(CAST({P} AS TIMESTAMP) AS DATE) d, count(*), sum(total_amount) FROM s WHERE {WEEK} GROUP BY 1 ORDER BY 1",
    "month: trips and distance by pickup zone": f"SELECT PULocationID, count(*), avg(trip_distance) FROM s WHERE {MONTH} GROUP BY 1 ORDER BY 1",
    "year: trips a month": f"SELECT month(CAST({P} AS TIMESTAMP)) m, count(*) FROM s WHERE {P} >= '2025-01-01' AND {P} < '2026-01-01' GROUP BY 1 ORDER BY 1",
}

def rchar():
    with open("/proc/self/io") as f:
        return int(next(l for l in f if l.startswith("rchar:")).split()[1])

def run(store, sql):
    con = duckdb.connect()
    con.execute("SET memory_limit='3GB'; SET threads=8; SET enable_external_file_cache=false; SET parquet_metadata_cache=false")
    con.execute(f"CREATE VIEW s AS SELECT * FROM read_parquet('{store}/*.parquet')")
    r0, t0 = rchar(), time.perf_counter()
    rows = con.execute(sql).fetchall()
    t1, r1 = time.perf_counter(), rchar()
    con.close()
    return r1 - r0, t1 - t0, rows

def stored(store):
    out, files = {}, sorted(glob.glob(f"{store}/*.parquet"))
    for f in files:
        m = pq.ParquetFile(f).metadata
        for g in range(m.num_row_groups):
            rg = m.row_group(g)
            for c in range(rg.num_columns):
                cc = rg.column(c)
                out[cc.path_in_schema] = out.get(cc.path_in_schema, 0) + cc.total_compressed_size
    total = sum(os.path.getsize(f) for f in files)
    return out, total, sum(pq.ParquetFile(f).metadata.num_row_groups for f in files)

def main(store, dest, columns=True):
    cols, total, nrg = stored(store)
    res = {"store": store, "file_bytes": total, "row_groups": nrg, "column_bytes": cols,
           "footer_and_other_bytes": total - sum(cols.values()), "queries": {}, "column_reads": {}}
    for name, sql in QUERIES.items():
        runs = [run(store, sql) for _ in range(3)]
        res["queries"][name] = {"sql": sql, "bytes_read": [r[0] for r in runs], "seconds": statistics.median(r[1] for r in runs),
                                "result_head": [list(map(str, x)) for x in runs[0][2][:3]], "result_rows": len(runs[0][2]),
                                "result_digest": hash(str(runs[0][2])) & 0xffffffff}
        print(f"{name:45s} {runs[0][0]:>14,} B  {res['queries'][name]['seconds']:.3f}s", flush=True)
    if columns:
        # What each column costs a reader: the bytes of one query that names only it (plus the filter's own column).
        base_day = run(store, f"SELECT count(*) FROM s WHERE {DAY}")[0]
        base_year = run(store, f"SELECT count(*) FROM s")[0]
        res["column_reads"]["_baseline"] = {"day_count_only": base_day, "year_count_only": base_year}
        for c in cols:
            d = run(store, f'SELECT min("{c}") FROM s WHERE {DAY}')[0]
            y = run(store, f'SELECT min("{c}") FROM s')[0]
            res["column_reads"][c] = {"one_day": d, "whole_year": y}
            print(f"  {c:24s} one day {d:>13,}  whole year {y:>13,}", flush=True)
    json.dump(res, open(dest, "w"), indent=1)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], columns="--no-columns" not in sys.argv)
