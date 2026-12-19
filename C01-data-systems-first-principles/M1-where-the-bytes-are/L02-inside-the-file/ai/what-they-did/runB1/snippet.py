# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import glob, io
import pandas as pd
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

DATA = "/data/tlc/yellow-2025/"
DAY  = "2025-07-04"                                    # change me

class Counted(io.RawIOBase):
    """A file that counts every byte read from it -- what per-byte cloud billing would charge."""
    total = 0
    def __init__(self, path): self.f = open(path, "rb")
    def readable(self): return True
    def seekable(self): return True
    def seek(self, off, whence=0): return self.f.seek(off, whence)
    def tell(self): return self.f.tell()
    def readinto(self, b):
        n = self.f.readinto(b); Counted.total += n; return n
    def close(self): self.f.close(); super().close()

start = pd.Timestamp(DAY); end = start + pd.Timedelta(days=1)
Counted.total, parts = 0, []
for path in sorted(glob.glob(DATA + "*.parquet")):     # all files: late-filed trips land in other months' files
    with Counted(path) as src:
        pf = pq.ParquetFile(src)                       # reads the footer only (~64 KB)
        k = pf.schema_arrow.get_field_index("tpep_pickup_datetime")
        for i in range(pf.metadata.num_row_groups):
            s = pf.metadata.row_group(i).column(k).statistics
            if s is not None and s.has_min_max and (s.min >= end or s.max < start):
                continue                               # footer min/max says the day can't be here: read nothing
            p = pf.read_row_group(i, columns=["tpep_pickup_datetime"])["tpep_pickup_datetime"]
            hit = pc.and_(pc.greater_equal(p, pa.scalar(start, p.type)), pc.less(p, pa.scalar(end, p.type)))
            if pc.any(hit).as_py():                    # only now read the other two columns of this row group
                rest = pf.read_row_group(i, columns=["payment_type", "tip_amount"]).filter(hit)
                parts.append(rest.to_pandas())

trips = pd.concat(parts, ignore_index=True)
names = {0: "0 flex fare/unknown", 1: "1 credit card", 2: "2 cash", 3: "3 no charge",
         4: "4 dispute", 5: "5 unknown", 6: "6 voided"}
out = (trips.groupby("payment_type")
            .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
            .rename(index=names).round({"avg_tip": 2}))
print(out)
print(f"{len(trips):,} trips picked up on {DAY}; bytes read: {Counted.total:,} ({Counted.total/1e6:.1f} MB)")
