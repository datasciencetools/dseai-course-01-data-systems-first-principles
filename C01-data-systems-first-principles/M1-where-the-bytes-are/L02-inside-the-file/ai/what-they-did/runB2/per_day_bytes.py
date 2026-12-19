# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# For every day of 2025: how many bytes would snippet.py read? (computed from the footers plus a
# one-time local scan of the pickup column to know which row groups really hold the day).
import glob, numpy as np, pandas as pd, pyarrow.parquet as pq, json
DATA = "/data/tlc/yellow-2025/"
rgs = []
for p in sorted(glob.glob(DATA + "*.parquet")):
    pf = pq.ParquetFile(p); md = pf.metadata
    names = md.schema.to_arrow_schema().names
    for i in range(md.num_row_groups):
        rg = md.row_group(i)
        size = {names[j]: rg.column(j).total_compressed_size for j in range(rg.num_columns)}
        st = rg.column(names.index("tpep_pickup_datetime")).statistics
        days = pd.Series(pf.read_row_group(i, columns=["tpep_pickup_datetime"]).column(0).to_numpy()).dt.normalize().value_counts()
        rgs.append(dict(file=p.split("/")[-1], rg=i, lo=pd.Timestamp(st.min), hi=pd.Timestamp(st.max),
                        pick=size["tpep_pickup_datetime"], other=size["payment_type"] + size["tip_amount"],
                        days=set(days.index)))
footers = sum(pq.ParquetFile(p).metadata.serialized_size + 8 for p in glob.glob(DATA + "*.parquet"))
rows = []
for d in pd.date_range("2025-01-01", "2025-12-31"):
    hi = d + pd.Timedelta(days=1)
    cand = [r for r in rgs if not (r["hi"] < d or r["lo"] >= hi)]
    hit = [r for r in cand if d in r["days"]]
    rows.append(dict(day=d.date(), candidates=len(cand), with_trips=len(hit),
                     bytes=sum(r["pick"] for r in cand) + sum(r["other"] for r in hit),
                     wasted=sum(r["pick"] for r in cand if r not in hit)))
df = pd.DataFrame(rows)
df.to_csv("per_day_bytes.csv", index=False)
print("footers, once per session:", footers)
print(df.bytes.describe().apply(lambda v: f"{v:,.0f}"))
print("July 4:", df[df.day.astype(str) == "2025-07-04"].to_dict("records"))
print(df.sort_values("bytes").iloc[[0, -1]].to_string())
total = sum(r["pick"] + r["other"] for r in rgs)
print("all three columns, all files, once:", f"{total:,}")
print("sum over 365 days:", f"{df.bytes.sum():,}")
