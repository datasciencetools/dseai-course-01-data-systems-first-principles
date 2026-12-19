# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# One full pass over the pickup column: for every (file, row group), which 2025 days does it actually hold?
import pyarrow.parquet as pq, pyarrow.compute as pc, glob, collections, json, os
D='/data/tlc/yellow-2025/'
where=collections.defaultdict(lambda: collections.Counter())  # day -> Counter{(file,rg): n}
for f in sorted(glob.glob(D+'*.parquet')):
    pf=pq.ParquetFile(f); m=f[-10:-8]
    md=pf.metadata; i=pf.schema_arrow.names.index('tpep_pickup_datetime')
    c=md.row_group(0).column(i)
    print(os.path.basename(f), 'col idx?', getattr(c,'has_column_index',None), getattr(c,'has_offset_index',None))
    for g in range(pf.num_row_groups):
        t=pf.read_row_group(g, columns=['tpep_pickup_datetime']).column(0)
        d=pc.cast(t, 'date32').to_pandas() if False else None
        days=pc.value_counts(pc.strftime(t, '%Y-%m-%d'))
        for v in days.to_pylist():
            where[v['values']][(os.path.basename(f)[16:23],g)]+=v['counts']
# summary
out={}
off=0
for day in sorted(k for k in where if k and k.startswith('2025')):
    out[day]={f'{a}/rg{b}':n for (a,b),n in where[day].items()}
json.dump(out, open('day_locations.json','w'), indent=0)
print('days 2025:', len(out))
print('2025-07-04:', out['2025-07-04'])
# days whose rows live in a file other than their own month
for day,locs in out.items():
    foreign={k:v for k,v in locs.items() if k[:7]!=day[:7]}
    if foreign: print(day, foreign)
nonyr=sum(sum(c.values()) for k,c in where.items() if not (k and k.startswith('2025')))
print('rows outside 2025:', nonyr)
