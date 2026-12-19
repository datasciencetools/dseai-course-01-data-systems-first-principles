# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import sys, time, statistics
sys.path.insert(0, ".")
import pandas as pd, pyarrow.parquet as pq, duckdb
from queries import dashboard, airport, bytes_read
days = ["2025-01-15", "2025-03-11", "2025-07-04", "2025-10-31", "2025-12-25"]
con = duckdb.connect(); con.execute("SET memory_limit='5GB'"); con.execute("SET threads=4")
def t(fn,*a,n=7):
    fn(*a); ts=[]
    for _ in range(n):
        s=time.perf_counter(); fn(*a); ts.append(time.perf_counter()-s)
    return statistics.median(ts)*1000
DCOLS=["tpep_pickup_datetime","payment_type","tip_amount"]; JCOLS=["PULocationID","tpep_pickup_datetime","total_amount"]
for p in sys.argv[1:]:
    mbs=[]
    for d in days:
        d0=pd.Timestamp(d); d1=d0+pd.Timedelta(days=1)
        mbs.append(bytes_read(p, DCOLS, lambda s: s["tpep_pickup_datetime"].min < d1 and s["tpep_pickup_datetime"].max >= d0)[0]/1e6)
    jmb=bytes_read(p, JCOLS, lambda s: s["PULocationID"].min <= 132 <= s["PULocationID"].max)[0]/1e6
    tot=sum(pq.ParquetFile(p).metadata.row_group(i).total_byte_size for i in range(0))  # unused
    dt=statistics.median(t(dashboard,d,p) for d in days); at=t(airport,p)
    ddk=statistics.median(t(lambda d: con.sql(f"select payment_type,count(*),avg(tip_amount) from '{p}' where tpep_pickup_datetime>=TIMESTAMP '{d}' and tpep_pickup_datetime<TIMESTAMP '{d}'+INTERVAL 1 DAY group by 1").fetchall(), d) for d in days)
    adk=t(lambda: con.sql(f"select month(tpep_pickup_datetime),count(*),avg(total_amount) from '{p}' where PULocationID=132 and year(tpep_pickup_datetime)=2025 group by 1").fetchall())
    print(f"{p.split('/')[-1] if 'exp/' in p else p:28} dash: {statistics.median(mbs):6.1f} MB {dt:5.0f} ms (duckdb {ddk:4.0f}) | airport: {jmb:6.1f} MB {at:5.0f} ms (duckdb {adk:4.0f})", flush=True)
