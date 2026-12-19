# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Row order inside a day: bytes stored per column for one month under different orders, with one row group per
pickup day (the time pruning only needs each row group to hold one day). Usage: python tools/order_trials.py 2025-01"""
import io, sys, json, os
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import load
month = sys.argv[1]
t = load.read_month(f"{load.SRC}/yellow_tripdata_{month}.csv", load.SCHEMA)
day = pc.floor_temporal(t["tpep_pickup_datetime"], unit="day")
t = t.append_column("_day", day)
P = "tpep_pickup_datetime"
ORDERS = {
    "time": [P],
    "day,vendor,time": ["_day", "VendorID", P],
    "day,vendor,pay,time": ["_day", "VendorID", "payment_type", P],
    "day,vendor,ratecode,pay,time": ["_day", "VendorID", "RatecodeID", "payment_type", P],
    "day,pu,time": ["_day", "PULocationID", P],
    "day,vendor,pu,time": ["_day", "VendorID", "PULocationID", P],
    "day,vendor,pay,pu,time": ["_day", "VendorID", "payment_type", "PULocationID", P],
}
def write_by_day(tt, **kw):
    b = io.BytesIO()
    days = tt["_day"].to_numpy()
    import numpy as np
    cuts = np.flatnonzero(days[1:] != days[:-1]) + 1
    bounds = [0, *cuts.tolist(), tt.num_rows]
    body = tt.drop_columns(["_day"])
    with pq.ParquetWriter(b, body.schema, **kw) as w:
        for a, z in zip(bounds[:-1], bounds[1:]):
            w.write_table(body.slice(a, z - a), row_group_size=1 << 30)
    return b.getvalue()
res = {}
t = t.append_column("_nullblock", pc.is_null(t["passenger_count"]))
ORDERS["day,nullblock,time"] = ["_day", "_nullblock", P]
ORDERS["day,nullblock,vendor,time"] = ["_day", "_nullblock", "VendorID", P]
ORDERS["day,vendor,nullblock,time"] = ["_day", "VendorID", "_nullblock", P]
ORDERS["day,vendor,ratecode,pay,passengers,time"] = ["_day", "VendorID", "RatecodeID", "payment_type", "passenger_count", P]
ORDERS["day,ratecode,pay,vendor,time"] = ["_day", "RatecodeID", "payment_type", "VendorID", P]
ORDERS["day,vendor,ratecode,pay,airport,time"] = ["_day", "VendorID", "RatecodeID", "payment_type", "Airport_fee", P]
ORDERS["day,vendor,ratecode,pay,congestion,airport,time"] = ["_day", "VendorID", "RatecodeID", "payment_type", "congestion_surcharge", "Airport_fee", P]
ONLY = sys.argv[2:]
for name, keys in ORDERS.items():
    if ONLY and name not in ONLY: continue
    s_ = t.take(pc.sort_indices(t, sort_keys=[(k, "ascending") for k in keys])).drop_columns(["_nullblock"])
    # The loader's own encodings for every order (pickup: delta; it is sorted inside each run of the leading keys).
    data = write_by_day(s_, compression="zstd", compression_level=3, store_decimal_as_integer=True, coerce_timestamps="ms",
                        use_dictionary=[c for c in load.SCHEMA.names if c not in load.ENCODING],
                        column_encoding=dict(load.ENCODING), write_page_index=False,
                        write_statistics=["tpep_pickup_datetime", "tpep_dropoff_datetime"], store_schema=False)
    m = pq.ParquetFile(io.BytesIO(data)).metadata
    cols = {}
    for g in range(m.num_row_groups):
        for c in range(m.num_columns):
            cc = m.row_group(g).column(c); cols[cc.path_in_schema] = cols.get(cc.path_in_schema, 0) + cc.total_compressed_size
    res[name] = {"file": len(data), "row_groups": m.num_row_groups, "cols": cols}
    print(f"{name:32s} file {len(data):>12,}  pickup {cols[P]:>10,}  dropoff {cols['tpep_dropoff_datetime']:>10,}  flag {cols['store_and_fwd_flag']:>9,}  pass {cols['passenger_count']:>9,}", flush=True)
json.dump(res, open(f"measure/order_trials_{month}.json", "w"), indent=1)
