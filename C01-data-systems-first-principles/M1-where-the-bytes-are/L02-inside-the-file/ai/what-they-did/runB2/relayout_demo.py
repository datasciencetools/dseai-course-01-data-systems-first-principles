# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# What the same snippet reads if, at the move to cloud storage, a month is rewritten sorted by pickup time
# in row groups of ~100k rows (about a day), stray out-of-month timestamps kept but at the ends.
import pyarrow.parquet as pq, pyarrow.compute as pc, runpy, io, contextlib, os
src = "/data/tlc/yellow-2025/yellow_tripdata_2025-07.parquet"
t = pq.read_table(src)
t = t.take(pc.sort_indices(t, [("tpep_pickup_datetime", "ascending")]))
pq.write_table(t, "relayout/yellow_tripdata_2025-07.parquet", row_group_size=100_000, compression="zstd")
print("rewritten file:", f"{os.path.getsize('relayout/yellow_tripdata_2025-07.parquet'):,}", "bytes (original", f"{os.path.getsize(src):,})")
code = open("snippet.py").read().replace(os.path.dirname(src) + "/", os.path.abspath("relayout") + "/")
with contextlib.redirect_stdout(io.StringIO()):
    ns = {}; exec(compile(code, "snippet-relayout", "exec"), ns)
C = ns["Counted"]
for day in ["2025-07-04", "2025-07-15", "2025-07-31"]:
    b = C.total; r = ns["day_summary"](day)
    print(day, int(r.trips.sum()), "trips,", f"{C.total - b:,}", "bytes")
