# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# One-off audit: (1) check the snippet's answer against a full scan, (2) estimate bytes for every day of 2025.
import glob, json, statistics, duckdb, datetime as dt, pyarrow.parquet as pq
D='/data/tlc/yellow-2025/'
print(duckdb.sql(f"""select payment_type, count(*) n, round(avg(tip_amount),2) t from read_parquet('{D}*.parquet')
 where tpep_pickup_datetime>='2025-07-04' and tpep_pickup_datetime<'2025-07-05' group by 1 order by 1""").fetchall())
COLS=['tpep_pickup_datetime','payment_type','tip_amount']
a=json.load(open('audit_days.json'))
rgs=[]; footer=0
for f in sorted(glob.glob(D+'*.parquet')):
    m=pq.ParquetFile(f).metadata; footer+=m.serialized_size+8
    names=[m.schema.column(j).name for j in range(m.num_columns)]
    for i in range(m.num_row_groups):
        rg=m.row_group(i); c={names[j]:rg.column(j) for j in range(m.num_columns)}
        s=c['tpep_pickup_datetime'].statistics
        rgs.append(dict(key=f"{f.split('_')[-1][:7]}#{i}",mn=s.min,mx=s.max,
            pick=c['tpep_pickup_datetime'].total_compressed_size,
            rest=c['payment_type'].total_compressed_size+c['tip_amount'].total_compressed_size))
A=[];A2=[];T=[]
d=dt.date(2025,1,1)
while d.year==2025:
    s=dt.datetime.combine(d,dt.time()); e=s+dt.timedelta(days=1)
    cand=[r for r in rgs if r['mn']<e and r['mx']>=s]
    true=[r for r in cand if str(d) in a[r['key']]]
    A.append(sum(r['pick']+r['rest'] for r in cand)); A2.append(sum(r['pick'] for r in cand)+sum(r['rest'] for r in true))
    T.append(sum(r['pick']+r['rest'] for r in true)); 
    if str(d)=='2025-07-04': print('jul4 cand',[r['key'] for r in cand],'est',A[-1],'footers',footer)
    d+=dt.timedelta(days=1)
for n,x in [('stats pruning',A),('two-phase',A2),('perfect rg index',T)]:
    print(n, 'min %.1f median %.1f max %.1f MB, year total %.2f GB'%(min(x)/1e6,statistics.median(x)/1e6,max(x)/1e6,sum(x)/1e9))
