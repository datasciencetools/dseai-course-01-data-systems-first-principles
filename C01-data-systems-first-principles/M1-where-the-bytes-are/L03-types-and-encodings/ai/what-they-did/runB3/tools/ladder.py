# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Build the store one change at a time over the whole year and MEASURE each step (tools/measure_store.py), so each
column's saving can be put on the change that bought it. Every step is built from the vendor's CSVs by load.py's own
code with one profile, measured, then deleted (only the measurements are kept, in measure/). The last step is the
loader's own profile, built into ./store by `python load.py` and measured as measure/store_new.json.
Usage: python tools/ladder.py [STEP ...]"""
import os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import load
from tools import measure_store

BASE = dict(load.PROFILE)
# The pyarrow defaults the old loader got through pandas, for the footer: statistics on every column, the Arrow
# schema stored, no page index.
DEFAULT_FOOTER = dict(stats_columns=True, store_schema=True, page_index=False)
BASE = dict(load.PROFILE) | DEFAULT_FOOTER | dict(cluster=False)
STEPS = {
    # 1: the exact narrow types; everything else as the old loader wrote (pyarrow's defaults via pandas: snappy,
    #    row groups of 1,048,576 rows, a dictionary on every column, the vendor's row order).
    "s1_types": BASE | dict(sort=False, row_group_rows=1_048_576, compression="snappy", compression_level=None, tuned_encodings=False),
    # 2a: + rows sorted by pickup time (row groups still 1,048,576 rows: about a week each)
    "s2a_sorted": BASE | dict(sort=True, row_group_rows=1_048_576, compression="snappy", compression_level=None, tuned_encodings=False),
    # 2b: + one row group per pickup day
    "s2b_daygroups": BASE | dict(compression="snappy", compression_level=None, tuned_encodings=False),
    # 3: + zstd (level 3)
    "s3_zstd": BASE | dict(tuned_encodings=False),
    # 4: + per-column encodings
    "s4_encodings": BASE,
    # 5: + inside each day, the rows without a rate code apart (load.CLUSTER), then the time
    "s5_cluster": BASE | dict(cluster=True),
    # 6 = the loader's own profile (+ the small footer) = ./store, measured as store_new.json.
    # Alternatives measured around the choice (queries only):
    "rg_65536": BASE | dict(row_group_rows=65_536, page_index=True),
    "rg_131072": BASE | dict(row_group_rows=131_072, page_index=True),
    "rg_262144": BASE | dict(row_group_rows=262_144, page_index=True),
    "rg_524288": BASE | dict(row_group_rows=524_288, page_index=True),
    "lean_65536": load.PROFILE | dict(row_group_rows=65_536),
    "lean_131072": load.PROFILE | dict(row_group_rows=131_072),
    "lean_262144": load.PROFILE | dict(row_group_rows=262_144),
    "lean_day": load.PROFILE | dict(cluster=False),
    "lean_day_blank": load.PROFILE | dict(cluster=["_blank"]),
    "lean_day_codes": load.PROFILE | dict(cluster=True),
    "day_allstats_noindex": BASE,
    "day_allstats_index": BASE | dict(page_index=True),
}
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for name in (sys.argv[1:] or STEPS):
    out = os.path.join(here, "scratch", name)
    shutil.rmtree(out, ignore_errors=True)
    print("== building", name, flush=True)
    load.load(None, out, STEPS[name])
    measure_store.main(out, os.path.join(here, "measure", f"store_{name}.json"), columns=name.startswith("s") and name[1].isdigit())
    shutil.rmtree(out)
print("LADDER DONE", flush=True)
