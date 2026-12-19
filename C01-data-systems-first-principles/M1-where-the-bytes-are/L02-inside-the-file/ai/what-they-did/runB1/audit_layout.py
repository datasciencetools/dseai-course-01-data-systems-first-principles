# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# One-off audit (not for Sam): where do each day's trips actually live?
import glob, collections, json, pyarrow.parquet as pq, pyarrow.compute as pc, pyarrow as pa
D='/data/tlc/yellow-2025/'
out={}
for f in sorted(glob.glob(D+'*.parquet')):
    pf=pq.ParquetFile(f)
    for i in range(pf.metadata.num_row_groups):
        t=pf.read_row_group(i,columns=['tpep_pickup_datetime'])['tpep_pickup_datetime']
        d=pc.cast(t,pa.date32())
        vc=pc.value_counts(d)
        out[f"{f.split('_')[-1][:7]}#{i}"]={str(k):int(v) for k,v in zip(vc.field('values').to_pylist(),vc.field('counts').to_pylist())}
json.dump(out,open('audit_days.json','w'))
# where does 2025-07-04 live
for k,v in out.items():
    if '2025-07-04' in v: print(k, v['2025-07-04'])
