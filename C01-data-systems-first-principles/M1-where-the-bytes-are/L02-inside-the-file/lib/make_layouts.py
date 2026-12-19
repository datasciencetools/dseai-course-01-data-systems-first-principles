"""DSEAI · Course 1 · Lesson 2 — Inside the file · make_layouts.py.
Write this lesson's two rewrites of the TLC's 2025 files into layouts/ (pyarrow; the TLC files are read-only):
  clean/   each month's file as the TLC wrote it (same row order, same row-group size), less its STRAYS -- trips whose
           pickup is more than one day outside the file's month -- which go to quarantine/strays.parquet
  sorted/  the same rows sorted by pickup time, row groups of 122,880 rows (DuckDB's default), strays quarantined too
Run by lesson_tools.prepare() (or: python make_layouts.py, from this folder)"""
import glob, os, shutil, datetime as dt
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
HERE = os.path.dirname(os.path.abspath(__file__))
import lesson_tools as lt  # the CONFIG cell's environment: mode and data
TLC = lt.TLC
OUT = lt.LAYOUTS
P = "tpep_pickup_datetime"
for sub in ("clean", "sorted", "quarantine"):
    shutil.rmtree(os.path.join(OUT, sub), ignore_errors=True); os.makedirs(os.path.join(OUT, sub))
strays = []
for fn in sorted(glob.glob(TLC + "/*.parquet")):
    ym = fn[-15:-8]; y, m = int(ym[:4]), int(ym[5:])
    lo = dt.datetime(y, m, 1) - dt.timedelta(days=1)
    hi = (dt.datetime(y + (m == 12), m % 12 + 1, 1)) + dt.timedelta(days=1)
    t = pq.read_table(fn)
    keep = pc.and_(pc.greater_equal(t[P], pa.scalar(lo, t[P].type)), pc.less(t[P], pa.scalar(hi, t[P].type)))
    strays.append(t.filter(pc.invert(keep))); good = t.filter(keep)
    name = os.path.basename(fn)
    pq.write_table(good, os.path.join(OUT, "clean", name), compression="zstd", row_group_size=1048576)
    pq.write_table(good.sort_by(P), os.path.join(OUT, "sorted", name), compression="zstd", row_group_size=122880)
    print(name, t.num_rows, "kept", good.num_rows, "strays", t.num_rows - good.num_rows, flush=True)
q = pa.concat_tables(strays)
pq.write_table(q, os.path.join(OUT, "quarantine", "strays.parquet"))
print("quarantined", q.num_rows, sorted(str(x) for x in q[P].to_pylist()))
