# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pyarrow as pa, pyarrow.csv as pc, pyarrow.parquet as pq, pyarrow.compute as C, os
src="/data/tlc/yellow-2025-csv/yellow_tripdata_2025-03.csv"
t=pc.read_csv(src, convert_options=pc.ConvertOptions(strings_can_be_null=True))
day=C.floor_temporal(t["tpep_pickup_datetime"],unit="day")
t2=t.append_column("_day",day).append_column("_nul",C.is_null(t["passenger_count"]))
TS=["tpep_pickup_datetime","tpep_dropoff_datetime"]
def run(name, keys, ts_enc=("DELTA_BINARY_PACKED","DELTA_BINARY_PACKED"), perday=True):
    idx=C.sort_indices(t2, sort_keys=[(k,"ascending") for k in keys])
    s=t2.take(idx)
    enc={c:e for c,e in zip(TS,ts_enc) if e}
    kw=dict(compression="zstd",compression_level=3,use_dictionary=[c for c in t.column_names if c not in enc],column_encoding=enc or None)
    p=name+".parquet"
    with pq.ParquetWriter(p, t.schema, **kw) as w:
        if perday:
            d=s["_day"]; vals=C.unique(d)
            # contiguous runs
            import numpy as np
            dd=d.to_numpy().astype("int64"); b=np.flatnonzero(np.diff(dd))+1; starts=np.r_[0,b]; ends=np.r_[b,len(dd)]
            for a,e in zip(starts,ends): w.write_table(s.slice(a,e-a).select(t.column_names), row_group_size=1<<30)
        else: w.write_table(s.select(t.column_names))
    m=pq.ParquetFile(p).metadata; dsz={}
    for g in range(m.num_row_groups):
        for i in range(m.num_columns):
            c=m.row_group(g).column(i); dsz[c.path_in_schema]=dsz.get(c.path_in_schema,0)+c.total_compressed_size
    print(name, os.path.getsize(p), m.num_row_groups, dsz, flush=True); os.remove(p)
run("day_nul_vid_ts", ["_day","_nul","VendorID","tpep_pickup_datetime"])
run("day_nul_vid_ts_dropdict", ["_day","_nul","VendorID","tpep_pickup_datetime"], ("DELTA_BINARY_PACKED",None))
run("day_nul_vid_pu_ts", ["_day","_nul","VendorID","PULocationID","tpep_pickup_datetime"])
run("day_nul_vid_pay_ts", ["_day","_nul","VendorID","payment_type","tpep_pickup_datetime"])
