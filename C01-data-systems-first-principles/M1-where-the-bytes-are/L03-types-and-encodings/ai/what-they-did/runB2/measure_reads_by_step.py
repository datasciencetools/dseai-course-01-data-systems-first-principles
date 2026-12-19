# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Which change bought the READ savings of a one-day query — measured, step by step.

The intermediate stores S1, S2 and S3 of measure_storage.py are built in full (the whole year, with the loader's own
functions), one at a time in scratch/, queried, and deleted; S0 is the legacy store and S4 the new ./store. On each,
the same one-day queries as measure_queries.py run in fresh processes and their bytes read (rchar) are recorded.

    python measure_reads_by_step.py   -> reads_by_step.json, reads_by_step.md
"""
import glob
import json
import os
import shutil

import pyarrow.parquet as pq

import load as L
import measure_queries as Q

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ["S0 legacy", "S1 types", "S2 layout", "S3 zstd", "S4 delta"]
SNAPPY = dict(compression="snappy", use_dictionary=True, write_statistics=True)
ZSTD = dict(compression="zstd", compression_level=3, use_dictionary=True, write_statistics=True)
QUERIES = {"one day, 3 columns": Q.TYPICAL["one day, 3 columns"],
           "one week, 3 columns": Q.TYPICAL["one week, 3 columns"],
           "one day, all columns": Q.TYPICAL["one day, all columns"]}
QUERIES.update({f"one day: {c}": f"SELECT count({c}), max({c}) FROM T WHERE {Q.DAY}" for c in Q.COLUMNS})


def build(step, out):
    os.makedirs(out, exist_ok=True)
    for csv in sorted(glob.glob(os.path.join(L.SRC, "*.csv"))):
        p = os.path.join(out, os.path.basename(csv).replace(".csv", ".parquet"))
        t = L.read_month(csv)
        if step == "S1 types":
            pq.write_table(t, p, **SNAPPY)
            continue
        t, days = L.order_by_day(t)
        L.write_month(t, days, p, **(SNAPPY if step == "S2 layout" else ZSTD))


def measure(step):
    out = {}
    for name, sql in QUERIES.items():
        r = Q.run(step, sql, 1)
        out[name] = {"bytes": r["bytes"], "answer": r["answer"]}
    return out


def main():
    Q.STORES["S0 legacy"] = Q.STORES["legacy"]
    Q.STORES["S4 delta"] = Q.STORES["new"]
    res = {}
    for step in STEPS:
        tmp = None
        if step in ("S1 types", "S2 layout", "S3 zstd"):
            tmp = os.path.join(HERE, "scratch", "step")
            shutil.rmtree(tmp, ignore_errors=True)
            build(step, tmp)
            Q.STORES[step] = os.path.join(tmp, "*.parquet")
        res[step] = measure(step)
        print(step, res[step]["one day, 3 columns"]["bytes"], flush=True)
        if tmp:
            shutil.rmtree(tmp)
    json.dump(res, open(os.path.join(HERE, "reads_by_step.json"), "w"), indent=1)
    lines = ["# MB read by one-day queries (2025-03-05), store by store — measured (rchar, fresh process, one run)", "",
             "| query | " + " | ".join(STEPS) + " | same answer on all |", "|---|" + "---:|" * len(STEPS) + "---|"]
    for name in QUERIES:
        v = [res[s][name]["bytes"] for s in STEPS]
        same = len({res[s][name]["answer"] for s in STEPS}) == 1
        lines.append(f"| {name} | " + " | ".join(f"{x / 1e6:,.2f}" for x in v) + f" | {'yes' if same else 'NO'} |")
    open(os.path.join(HERE, "reads_by_step.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
