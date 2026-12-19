# DSEAI · Course 1 · Lesson 1 — The query that reads everything · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""The three Parquet-building runs: what does the FIRST ingest of the year read from the
vendor's CSV files? Each run's own ingest.py, unchanged, into an empty scratch store
(its own environment variable), alone on the machine; the scratch store is deleted.
  python course/c01-…/trial/audit_ingest.py >> course/c01-…/trial/AUDIT.txt"""
import os, shutil, subprocess, sys, time
src = open(os.path.join(os.path.dirname(__file__), "audit.py")).read()
exec(src[:src.index("TILES = ")])          # the instrument, the same one
RUNS = {"runB1": "FARES_STORE_DIR", "runB2": "TRIPS_STORE_DIR", "runB3": "FARES_STORE_DIR"}
csv_total = sum(os.path.getsize(f"{CSV}/{f}") for f in os.listdir(CSV))
print(f"[ingest] the vendor's CSV files: {csv_total:,} bytes")
for run, var in RUNS.items():
    store = f"{T}/_scratch-{run}"; shutil.rmtree(store, ignore_errors=True)
    env = dict(os.environ, **{var: store})
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        t0 = time.perf_counter()
        p = subprocess.run(["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64", "-o", f.name, PY, "ingest.py"],
                           cwd=f"{T}/{run}", env=env, capture_output=True, text=True)
        t = time.perf_counter() - t0
        got = 0; waiting = {}
        for line in open(f.name, errors="replace"):
            m = LINE.match(line)
            if m: path, n = m.group(2), int(m.group(3))
            else:
                o = OPEN.match(line)
                if o: waiting[o.group(1)] = o.group(2); continue
                d = DONE.match(line)
                if not d or d.group(1) not in waiting: continue
                path, n = waiting.pop(d.group(1)), int(d.group(2))
            if path.startswith(CSV): got += n
    size = sum(os.path.getsize(os.path.join(dp, x)) for dp, _, fs in os.walk(store) for x in fs)
    print(f"[ingest] {run} rc={p.returncode} read {got:>14,} bytes of CSV = {got / csv_total:.2f} x the files · "
          f"{t:.1f} s under the instrument · store written {size:,} bytes", flush=True)
    shutil.rmtree(store, ignore_errors=True)
print("EXIT=0")
