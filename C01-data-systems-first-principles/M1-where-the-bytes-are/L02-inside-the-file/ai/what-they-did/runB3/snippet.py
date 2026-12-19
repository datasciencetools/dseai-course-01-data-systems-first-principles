# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
import glob, io
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

FILES = sorted(glob.glob("/data/tlc/yellow-2025/*.parquet"))


class CountingFile(io.FileIO):
    """A local file that counts the bytes actually read from it (what a cloud store would bill)."""
    nbytes = 0
    def read(self, n=-1):
        b = super().read(n); self.nbytes += len(b); return b
    def readinto(self, buf):
        n = super().readinto(buf) or 0; self.nbytes += n; return n


def tips_by_payment(day, files=FILES):
    """Trips and average tip per payment_type for one day of pickups [day 00:00, next day 00:00).

    Reads only: each file's footer, the pickup column of row groups whose min/max could hold the day,
    and payment_type + tip_amount only of row groups where the day was actually found.
    Every file is checked, because a few trips sit in a neighbouring month's file.
    """
    lo = pd.Timestamp(day).normalize()
    hi = lo + pd.Timedelta(days=1)
    parts, nbytes = [], 0
    for path in files:
        with CountingFile(path) as fh:
            pf = pq.ParquetFile(fh)
            col = pf.schema.names.index("tpep_pickup_datetime")
            for g in range(pf.num_row_groups):
                st = pf.metadata.row_group(g).column(col).statistics
                if st is not None and st.has_min_max and (st.max < lo or st.min >= hi):
                    continue                                   # footer says: this day is not in here
                t = pf.read_row_group(g, columns=["tpep_pickup_datetime"]).column(0)
                keep = pc.and_(pc.greater_equal(t, pa.scalar(lo, t.type)), pc.less(t, pa.scalar(hi, t.type)))
                if not pc.any(keep).as_py():
                    continue                                   # read the pickups, none on that day
                parts.append(pf.read_row_group(g, columns=["payment_type", "tip_amount"]).filter(keep))
            nbytes += fh.nbytes
    df = pa.concat_tables(parts).to_pandas() if parts else pd.DataFrame(columns=["payment_type", "tip_amount"])
    out = (df.groupby("payment_type", dropna=False)
             .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean"))
             .sort_index())
    return out, nbytes


result, nbytes = tips_by_payment("2025-07-04")
print(result.round(2))
print(f"total trips: {result['trips'].sum():,}   bytes read: {nbytes:,} ({nbytes / 1e6:.1f} MB)")
