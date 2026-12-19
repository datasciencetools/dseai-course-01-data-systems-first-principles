# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# ONE-TIME re-layout (an experiment here, a proposal for Sam): only the three columns the question needs,
# one folder per pickup day, rows sorted by pickup time. Reads each source file's 3 columns once.
import glob, os, shutil
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq, pyarrow.dataset as ds
SRC = sorted(glob.glob('/data/tlc/yellow-2025/*.parquet'))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'relayout')
shutil.rmtree(OUT, ignore_errors=True)
for i, path in enumerate(SRC):
    t = pq.read_table(path, columns=['tpep_pickup_datetime', 'payment_type', 'tip_amount'])
    t = t.append_column('pickup_date', pc.cast(t['tpep_pickup_datetime'], pa.date32()))
    t = t.sort_by('tpep_pickup_datetime')
    ds.write_dataset(t, OUT, format='parquet', partitioning=['pickup_date'], partitioning_flavor='hive',
                     basename_template=f'from-{i:02d}-{{i}}.parquet', existing_data_behavior='overwrite_or_ignore',
                     file_options=ds.ParquetFileFormat().make_write_options(compression='zstd'))
    del t
tot = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
print('re-laid copy:', len(os.listdir(OUT)), 'day folders,', f'{tot/1e6:.1f} MB')
