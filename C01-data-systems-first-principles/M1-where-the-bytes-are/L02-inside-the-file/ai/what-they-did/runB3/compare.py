# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Bytes actually read by a process (Linux /proc/self/io 'rchar': every read/pread), per approach, for 2025-07-04.
# (Reading the whole folder with all columns is not run: ~48M rows x 20 columns would pass the 6 GB memory limit;
#  its bytes are the folder's size, 831 MB.)
import subprocess, sys
PY = sys.executable
D = '/data/tlc/yellow-2025'
HERE = '/work/trial/runB3'
pre = ("import pandas as pd, pyarrow.parquet as pq, duckdb, datetime as dt\n"
       "def rchar(): return int([l for l in open('/proc/self/io') if l.startswith('rchar')][0].split()[1])\n"
       "a=rchar()\n")
post = "\nprint(f'{(rchar()-a)/1e6:.1f} MB')"
cases = {
 'B pandas, July file only, 3 columns': f"df=pd.read_parquet('{D}/yellow_tripdata_2025-07.parquet', columns=['tpep_pickup_datetime','payment_type','tip_amount'])",
 'C pandas, folder, 2 columns + filters=': f"df=pd.read_parquet('{D}', columns=['payment_type','tip_amount'], filters=[('tpep_pickup_datetime','>=',dt.datetime(2025,7,4)),('tpep_pickup_datetime','<',dt.datetime(2025,7,5))])",
 'D duckdb SQL over the folder': f"duckdb.sql(\"select payment_type,count(*),avg(tip_amount) from read_parquet('{D}/*.parquet') where tpep_pickup_datetime>='2025-07-04' and tpep_pickup_datetime<'2025-07-05' group by 1\").fetchall()",
 'E snippet.tips_by_payment': f"import sys; sys.path.insert(0,'{HERE}'); import importlib.util as u; s=u.spec_from_file_location('s','{HERE}/snippet.py'); m=u.module_from_spec(s); s.loader.exec_module(m)",
 'F re-laid copy, one day folder': f"df=pd.read_parquet('{HERE}/relayout/pickup_date=2025-07-04', columns=['payment_type','tip_amount'])",
}
for name, code in cases.items():
    out = subprocess.run([PY, '-c', pre + code + post], capture_output=True, text=True)
    print(f'{name:42s}', out.stdout.strip().splitlines()[-1] if out.stdout.strip() else out.stderr[-300:])
