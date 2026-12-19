# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pyarrow as pa, pyarrow.csv as pc, pyarrow.parquet as pq, pyarrow.compute as C, time, os, sys
src="/data/tlc/yellow-2025-csv/yellow_tripdata_2025-03.csv"
t=pc.read_csv(src, convert_options=pc.ConvertOptions(strings_can_be_null=True))
idx=C.sort_indices(t, sort_keys=[("tpep_pickup_datetime","ascending")])
ts=t.take(idx)
def sz(path):
    m=pq.ParquetFile(path).metadata; d={}
    for g in range(m.num_row_groups):
        for i in range(m.num_columns):
            c=m.row_group(g).column(i); d[c.path_in_schema]=d.get(c.path_in_schema,0)+c.total_compressed_size
    return os.path.getsize(path), m.num_row_groups, d
def w(name, tab, **kw):
    p=name+".parquet"; t0=time.time(); pq.write_table(tab,p,**kw); dt=time.time()-t0
    tot,ng,d=sz(p); os.remove(p); return tot,ng,d,dt
res={}
cfgs={
 "snappy_unsorted": (t, dict()),
 "snappy_sorted": (ts, dict()),
 "zstd1_sorted": (ts, dict(compression="zstd")),
 "zstd3_sorted": (ts, dict(compression="zstd",compression_level=3)),
 "zstd9_sorted": (ts, dict(compression="zstd",compression_level=9)),
 "zstd3_sorted_rg128k": (ts, dict(compression="zstd",compression_level=3,row_group_size=131072)),
 "zstd3_sorted_ms_delta_ts": (ts, dict(compression="zstd",compression_level=3,use_dictionary=[c for c in t.column_names if not c.startswith('tpep')], column_encoding={"tpep_pickup_datetime":"DELTA_BINARY_PACKED","tpep_dropoff_datetime":"DELTA_BINARY_PACKED"})),
 "zstd3_sorted_us": (ts, dict(compression="zstd",compression_level=3,coerce_timestamps="us")),
}
for k,(tab,kw) in cfgs.items():
    res[k]=w(k,tab,**kw); print(k, res[k][0], res[k][1], round(res[k][3],1), {c:v for c,v in res[k][2].items()}, flush=True)
