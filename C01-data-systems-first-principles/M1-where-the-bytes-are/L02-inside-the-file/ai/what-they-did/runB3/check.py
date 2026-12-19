# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# 1) the snippet's answer against a full scan of every file (DuckDB, no pruning tricks)
# 2) bytes read by the snippet for every day of 2025, plus the footer-only floor
# 3) what the obvious pandas calls read, measured by the OS's own read counter (/proc/self/io rchar)
import json, os, sys, glob, subprocess
import pandas as pd, duckdb
sys.argv=['x']; exec(open('snippet.py').read().split('result, nbytes =')[0])
D='/data/tlc/yellow-2025/*.parquet'
truth = duckdb.sql(f"""select payment_type, count(*) trips, avg(tip_amount) avg_tip from read_parquet('{D}')
  where tpep_pickup_datetime >= '2025-07-04' and tpep_pickup_datetime < '2025-07-05' group by 1 order by 1""").df().set_index('payment_type')
mine,_ = tips_by_payment('2025-07-04')
print('matches full scan:', (truth.trips.values==mine.trips.values).all(), float((truth.avg_tip-mine.avg_tip).abs().max()))
# footer-only bytes (no row group read)
fb=0
for p in FILES:
    with CountingFile(p) as fh: pq.ParquetFile(fh); fb+=fh.nbytes
print('footers alone, 12 files:', fb)
rows=[]
for day in pd.date_range('2025-01-01','2025-12-31'):
    r,n=tips_by_payment(day); rows.append((day.date().isoformat(), int(r.trips.sum()), n))
df=pd.DataFrame(rows,columns=['day','trips','bytes']); df.to_csv('bytes_per_day.csv',index=False)
print(df.bytes.describe().apply(lambda v: f'{v/1e6:.1f} MB' if v>1000 else v))
print(df.sort_values('bytes').iloc[[0,-1]])
