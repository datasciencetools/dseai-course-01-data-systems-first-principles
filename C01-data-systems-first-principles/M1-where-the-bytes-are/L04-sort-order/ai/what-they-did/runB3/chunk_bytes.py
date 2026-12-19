# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The plan's bytes from the files' own metadata: footer + every column chunk of every row group
the min/max statistics cannot rule out. This is what a reader that fetches whole column chunks
(e.g. pyarrow's pre-buffering against object storage) reads; strace in measure.py shows what the
local readers actually fetched, which can be less (they skip pages) and varies run to run."""
import datetime as dt
from pathlib import Path
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
OLD = (HERE / "../table/trips.parquet").resolve()
NEW = HERE / "table"


def plan(files, cols, keep):
    total = 0
    for f in files:
        md = pq.ParquetFile(f).metadata
        total += md.serialized_size + 8
        names = [md.schema.column(i).name for i in range(md.num_columns)]
        for g in range(md.num_row_groups):
            rg = md.row_group(g)
            st = {n: rg.column(i).statistics for i, n in enumerate(names)}
            if keep(st):
                total += sum(rg.column(names.index(c)).total_compressed_size for c in cols)
    return total


day0, day1 = dt.datetime(2025, 7, 4), dt.datetime(2025, 7, 5)
y0, y1 = dt.datetime(2025, 1, 1), dt.datetime(2026, 1, 1)
p = "tpep_pickup_datetime"
r = {
 "old dashboard": plan([OLD], [p, "payment_type", "tip_amount"],
                       lambda s: s[p].min < day1 and s[p].max >= day0),
 "old airport": plan([OLD], [p, "PULocationID", "total_amount"],
                     lambda s: s["PULocationID"].min <= 132 <= s["PULocationID"].max and s[p].min < y1 and s[p].max >= y0),
 "new dashboard": plan([NEW / "pickup_date=2025-07-04/trips.parquet"], ["payment_type", "tip_amount"], lambda s: True),
 "new airport": plan(sorted(NEW.glob("pickup_date=2025-*/trips.parquet")), ["PULocationID", "total_amount"],
                     lambda s: s["PULocationID"].min <= 132 <= s["PULocationID"].max),
}
for k, v in r.items():
    print(f"{k:14} {v:>13,} B")
