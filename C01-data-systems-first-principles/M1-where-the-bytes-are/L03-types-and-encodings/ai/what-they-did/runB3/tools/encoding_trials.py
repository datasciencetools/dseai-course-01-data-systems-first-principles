# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Per-column trials on one month: bytes stored under each encoding/codec, sorted by pickup, row groups of RG rows."""
import io, sys, json, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
sys.path.insert(0, '.')
import load
month = sys.argv[1]; rg = int(sys.argv[2])
t = load.read_month(f"{load.SRC}/yellow_tripdata_{month}.csv", load.SCHEMA)
t = t.take(pc.sort_indices(t, sort_keys=[("tpep_pickup_datetime", "ascending")]))
def size(col, **kw):
    b = io.BytesIO(); pq.write_table(t.select([col]), b, row_group_size=rg, store_decimal_as_integer=True, coerce_timestamps="ms", **kw)
    m = pq.ParquetFile(io.BytesIO(b.getvalue())).metadata
    return sum(m.row_group(i).column(0).total_compressed_size for i in range(m.num_row_groups))
res = {}
for c in t.schema.names:
    r = {}
    for codec, lvl in [("zstd", 3), ("zstd", 9), ("snappy", None)]:
        tag = f"{codec}{lvl or ''}"
        kw = dict(compression=codec) | ({"compression_level": lvl} if lvl else {})
        r[f"dict/{tag}"] = size(c, use_dictionary=True, **kw)
        r[f"plain/{tag}"] = size(c, use_dictionary=False, **kw)
        pt = t.schema.field(c).type
        if not pa.types.is_string(pt):
            r[f"delta/{tag}"] = size(c, use_dictionary=False, column_encoding={c: "DELTA_BINARY_PACKED"}, **kw)
            r[f"bss/{tag}"] = size(c, use_dictionary=False, column_encoding={c: "BYTE_STREAM_SPLIT"}, **kw)
    best = min(r, key=r.get)
    print(f"{c:24s} best {best:16s} {r[best]:>10,}  " + "  ".join(f"{k}={v:,}" for k, v in r.items() if 'zstd3' in k), flush=True)
    res[c] = r
json.dump(res, open(f"measure/encoding_trials_{month}_rg{rg}.json", "w"), indent=1)
