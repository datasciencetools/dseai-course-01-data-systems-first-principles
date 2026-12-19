# DSEAI · Course 1 · Lesson 2 — Inside the file · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Cross-check snippet.py against a brute-force DuckDB scan of every file, on several days.
import duckdb, pandas as pd, runpy, io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    ns = runpy.run_path("snippet.py")
D = ns["DATA"]
for day in ["2025-07-04", "2025-01-01", "2025-01-12", "2025-03-09", "2025-11-02", "2025-12-31"]:
    a = ns["day_summary"](day)[["trips", "avg_tip"]]
    b = duckdb.sql(f"""select payment_type, count(*) trips, round(avg(tip_amount),2) avg_tip
        from read_parquet('{D}*.parquet') where tpep_pickup_datetime >= timestamp '{day}'
        and tpep_pickup_datetime < timestamp '{day}' + interval 1 day group by 1 order by 1""").df().set_index("payment_type")
    ok = (a.trips.values == b.trips.values).all() and (abs(a.avg_tip.values - b.avg_tip.values) < 0.006).all() and list(a.index) == list(b.index)
    print(day, "match" if ok else "MISMATCH", int(a.trips.sum()))
