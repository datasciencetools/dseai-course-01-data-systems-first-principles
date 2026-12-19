# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Trips and average tip by payment type for ONE day of pickups, reading as few bytes as possible.
import glob, io, os, struct
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq

DATA = "/data/tlc/yellow-2025/"
DAY = "2025-07-04"                       # change and rerun
PAYMENT = {0: "Flex fare", 1: "Credit card", 2: "Cash", 3: "No charge",
           4: "Dispute", 5: "Unknown", 6: "Voided trip"}

class Counted(io.RawIOBase):
    """A read-only file that counts every byte actually read from storage."""
    total = 0
    def __init__(self, path): self.f = open(path, "rb")
    def readable(self): return True
    def seekable(self): return True
    def seek(self, pos, whence=0): return self.f.seek(pos, whence)
    def tell(self): return self.f.tell()
    def readinto(self, b):
        n = self.f.readinto(b); Counted.total += n; return n
    def close(self): self.f.close(); super().close()

def footer(path):
    """Read only the Parquet footer (its exact length, not a speculative 64 KB tail)."""
    with Counted(path) as f:
        f.seek(-8, 2); n, magic = struct.unpack("<I4s", f.read(8))
        assert magic == b"PAR1", path
        f.seek(-8 - n, 2); raw = f.read(n)
    return pq.read_metadata(io.BytesIO(b"PAR1" + raw + struct.pack("<I", n) + b"PAR1"))

# Footers are read once per notebook session and reused for every day you run.
if "_FOOTERS" not in globals():
    _FOOTERS = {p: footer(p) for p in sorted(glob.glob(os.path.join(DATA, "*.parquet")))}

def day_summary(day):
    lo = pd.Timestamp(day); hi = lo + pd.Timedelta(days=1)
    parts = []
    for path, md in _FOOTERS.items():
        names = md.schema.to_arrow_schema().names
        ip = names.index("tpep_pickup_datetime")
        for rg in range(md.num_row_groups):
            s = md.row_group(rg).column(ip).statistics
            # Skip a row group whose pickup range cannot touch the day (no stats -> must read it).
            if s is not None and s.has_min_max and (s.max < lo or s.min >= hi):
                continue
            with Counted(path) as f:
                pf = pq.ParquetFile(f, metadata=md, pre_buffer=False)
                t = pf.read_row_group(rg, columns=["tpep_pickup_datetime"]).column(0)
                pick = t.to_numpy(zero_copy_only=False)
                keep = (pick >= lo.to_datetime64()) & (pick < hi.to_datetime64())
                if not keep.any():          # stats said "maybe", data said "no": skip the other columns
                    continue
                other = pf.read_row_group(rg, columns=["payment_type", "tip_amount"]).to_pandas()
            parts.append(other[keep])
    trips = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["payment_type", "tip_amount"])
    out = (trips.groupby("payment_type", dropna=False)
                .agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean")))
    out.insert(0, "payment", [PAYMENT.get(k, "?") if pd.notna(k) else "missing" for k in out.index])
    return out.round({"avg_tip": 2})

before = Counted.total
result = day_summary(DAY)
print(result.to_string())
print(f"\n{int(result.trips.sum()):,} trips picked up on {DAY}")
print(f"bytes read: {Counted.total:,} total this session "
      f"({Counted.total - before:,} for this day; footers {sum(1 for _ in _FOOTERS)} files, read once)")
