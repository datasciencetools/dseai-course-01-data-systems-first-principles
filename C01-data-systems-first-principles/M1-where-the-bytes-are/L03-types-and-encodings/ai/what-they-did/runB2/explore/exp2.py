# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import pyarrow as pa, pyarrow.csv as pc, pyarrow.parquet as pq, pyarrow.compute as C, time, os
src="/data/tlc/yellow-2025-csv/yellow_tripdata_2025-03.csv"
t=pc.read_csv(src, convert_options=pc.ConvertOptions(strings_can_be_null=True))
day=C.floor_temporal(t["tpep_pickup_datetime"],unit="day")
hour=C.floor_temporal(t["tpep_pickup_datetime"],unit="hour")
nul=C.is_null(t["passenger_count"])
t2=t.append_column("_day",day).append_column("_hour",hour).append_column("_nul",nul)
def sorted_by(keys):
    return t.take(C.sort_indices(t2, sort_keys=[(k,"ascending") for k in keys]))
def sz(p):
    m=pq.ParquetFile(p).metadata; d={}
    for g in range(m.num_row_groups):
        for i in range(m.num_columns):
            c=m.row_group(g).column(i); d[c.path_in_schema]=d.get(c.path_in_schema,0)+c.total_compressed_size
    return os.path.getsize(p), m.num_row_groups, d
TS=["tpep_pickup_datetime","tpep_dropoff_datetime"]
def base(tab, rg=1<<20, extra_enc=None):
    enc={c:"DELTA_BINARY_PACKED" for c in TS}
    if extra_enc: enc.update(extra_enc)
    return dict(compression="zstd",compression_level=3,row_group_size=rg,use_dictionary=[c for c in tab.column_names if c not in enc],column_encoding=enc)
def w(k,tab,**kw):
    p=k+".parquet"; pq.write_table(tab,p,**kw); r=sz(p); os.remove(p)
    print(k, r[0], r[1], {c:v for c,v in r[2].items()}, flush=True)
s_ts=sorted_by(["tpep_pickup_datetime"])
for keys in (["_day","_nul","tpep_pickup_datetime"],["_day","_nul","VendorID","tpep_pickup_datetime"],["_hour","_nul","VendorID","tpep_pickup_datetime"]):
    st=sorted_by(keys); w("sort_"+"+".join(keys), st, **base(st))
for rg in (65536,131072,262144,524288):
    w(f"ts_rg{rg}", s_ts, **base(s_ts,rg))
# narrow ints
def narrow(tab):
    m={"VendorID":pa.int8(),"passenger_count":pa.int8(),"RatecodeID":pa.int8(),"PULocationID":pa.int16(),"DOLocationID":pa.int16(),"payment_type":pa.int8()}
    return tab.cast(pa.schema([pa.field(f.name, m.get(f.name,f.type)) for f in tab.schema]))
n=narrow(s_ts); w("ts_narrow", n, **base(n))
money=["trip_distance","fare_amount","extra","mta_tax","tip_amount","tolls_amount","improvement_surcharge","total_amount","congestion_surcharge","Airport_fee","cbd_congestion_fee"]
d=n.cast(pa.schema([pa.field(f.name, pa.decimal128(9,2) if f.name in money else f.type) for f in n.schema]))
w("ts_narrow_dec92", d, **base(d))
w("ts_narrow_bss", n, **base(n, extra_enc={c:"BYTE_STREAM_SPLIT" for c in money}))
