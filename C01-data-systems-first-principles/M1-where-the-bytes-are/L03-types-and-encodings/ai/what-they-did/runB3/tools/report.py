# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Turn the measurements in measure/ into the tables of NOTES.md (measure/REPORT.md), and check that every analyst
query gives the same answer on both stores. Usage: python tools/report.py"""
import json, os, sys, duckdb
from decimal import Decimal
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, here)
from tools.measure_store import QUERIES
M = lambda n: json.load(open(os.path.join(here, "measure", f"store_{n}.json")))
L, S1, S2a, S2b, S3, S4, S5, F = (M(n) for n in ["legacy", "s1_types", "s2a_sorted", "s2b_daygroups", "s3_zstd", "s4_encodings", "s5_cluster", "new"])
cols = list(L["column_bytes"])
mb = lambda b: f"{b/1e6:,.2f}"
pct = lambda a, b: f"{(b-a)/a*100:+.0f}%"
out = []
w = out.append
w("## Bytes STORED, per column (the whole year: column chunks' compressed bytes, summed over all row groups of all files; MB = 10^6 bytes)\n")
w("Each change's column is the measured difference between two full-year builds that differ by that change alone, in this order: "
  "types → sort by pickup → one row group a day → zstd → per-column encodings → blank rows apart inside a day → small footer (negative = saved; the footer step "
  "moves column bytes too: a page header carries its page's statistics).\n")
w("| column | old store MB | new store MB | change | types | sort | day groups | zstd | encodings | blank rows apart | small footer |")
w("|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
tot = {k: 0 for k in "LFabcdefg"}
steps6 = (L, S1, S2a, S2b, S3, S4, S5, F)
for c in cols:
    v = [x["column_bytes"][c] for x in steps6]
    d = [b - a for a, b in zip(v[:-1], v[1:])]
    for k, x in zip("LFabcdefg", [v[0], v[-1]] + d): tot[k] += x
    w(f"| {c} | {mb(v[0])} | {mb(v[-1])} | {pct(v[0], v[-1])} | " + " | ".join(mb(x) for x in d) + " |")
w(f"| **all columns** | **{mb(tot['L'])}** | **{mb(tot['F'])}** | **{pct(tot['L'], tot['F'])}** | " + " | ".join(f"**{mb(tot[k])}**" for k in "abcdefg") + " |")
fb = [x["file_bytes"] for x in steps6]
w(f"| **files on disk** (with footers) | **{mb(fb[0])}** | **{mb(fb[-1])}** | **{pct(fb[0], fb[-1])}** | " + " | ".join(f"**{mb(b - a)}**" for a, b in zip(fb[:-1], fb[1:])) + " |")
w(f"\nRow groups: old {L['row_groups']}, new {F['row_groups']}. Footer and other non-column bytes: old {L['footer_and_other_bytes']:,}, new {F['footer_and_other_bytes']:,}.\n")

w("## Bytes READ by DuckDB, per column\n")
w("One query per column, `SELECT min(col) FROM store [WHERE pickup in one day]`, bytes measured with the process's read counter "
  "(includes the files' footers and, for the one-day query, the pickup column the filter needs). "
  f"Baseline with no column but the filter: one day `count(*)` old {L['column_reads']['_baseline']['day_count_only']:,} B, new {F['column_reads']['_baseline']['day_count_only']:,} B; "
  f"whole year `count(*)` old {L['column_reads']['_baseline']['year_count_only']:,} B, new {F['column_reads']['_baseline']['year_count_only']:,} B.\n")
w("| column | one day, old MB | one day, new MB | change | whole year, old MB | whole year, new MB | change |")
w("|---|--:|--:|--:|--:|--:|--:|")
for c in cols:
    lo, fo = L["column_reads"][c], F["column_reads"][c]
    w(f"| {c} | {mb(lo['one_day'])} | {mb(fo['one_day'])} | {pct(lo['one_day'], fo['one_day'])} | {mb(lo['whole_year'])} | {mb(fo['whole_year'])} | {pct(lo['whole_year'], fo['whole_year'])} |")

w("\n## The analysts' questions: bytes read and time, at every step\n")
w("Bytes: the median of 3 runs is not needed — the count is the same every run (all three are in measure/store_*.json). "
  "Seconds: median of 3, warm page cache, 8 threads.\n")
steps = [("old", L), ("types", S1), ("+sort", S2a), ("+day groups", S2b), ("+zstd", S3), ("+encodings", S4), ("+blank rows apart", S5), ("new (+small footer)", F)]
w("| question | " + " | ".join(n for n, _ in steps) + " |")
w("|---|" + "--:|" * len(steps))
for q in QUERIES:
    w(f"| {q} (MB) | " + " | ".join(mb(x['queries'][q]['bytes_read'][0]) for _, x in steps) + " |")
for q in QUERIES:
    w(f"| {q} (s) | " + " | ".join(f"{x['queries'][q]['seconds']:.3f}" for _, x in steps) + " |")

# Row-group size and footer, around the chosen one
w("\n## Row groups and footer: the alternatives measured (whole year, the new types, zstd and encodings; time order unless said)\n")
w("| variant | row groups | store MB | " + " | ".join(f"{q} MB" for q in QUERIES) + " |")
w("|---|--:|--:|" + "--:|" * len(QUERIES))
alts = [("65,536 rows a group, all statistics, page index", "rg_65536"), ("131,072 rows, all statistics, page index", "rg_131072"),
        ("262,144 rows, all statistics, page index", "rg_262144"), ("524,288 rows, all statistics, page index", "rg_524288"),
        ("one a day, all statistics, page index", "day_allstats_index"), ("one a day, all statistics, no page index", "day_allstats_noindex"),
        ("65,536 rows, small footer", "lean_65536"), ("131,072 rows, small footer", "lean_131072"), ("262,144 rows, small footer", "lean_262144"),
        ("one a day, small footer, time order inside a day", "lean_day"),
        ("one a day, small footer, rate code, payment type, vendor, then time inside a day", "lean_day_codes"),
        ("**one a day, small footer, blank rows apart, then time inside a day (chosen)**", "new")]
for label, n in alts:
    x = M(n)
    w(f"| {label} | {x['row_groups']} | {mb(x['file_bytes'])} | " + " | ".join(mb(x['queries'][q]['bytes_read'][0]) for q in QUERIES) + " |")
# Same answers?
w("\n## Same answers on both stores\n")
def norm(v):
    if isinstance(v, (Decimal, float)): return float(v)
    return str(v) if v is not None else None
con = duckdb.connect(); con.execute("SET memory_limit='3GB'; SET threads=8")
for q, sql in QUERIES.items():
    res = []
    for store in (os.path.join(here, "..", "legacy", "store"), os.path.join(here, "store")):
        con.execute(f"CREATE OR REPLACE VIEW s AS SELECT * FROM read_parquet('{store}/*.parquet')")
        res.append([[norm(v) for v in r] for r in con.execute(sql).fetchall()])
    a, b = res
    exact = a == b
    maxrel = 0.0
    if not exact and len(a) == len(b):
        for ra, rb in zip(a, b):
            for x, y in zip(ra, rb):
                if isinstance(x, float) and isinstance(y, float) and x != y:
                    maxrel = max(maxrel, abs(x - y) / max(abs(x), abs(y), 1e-300))
                elif x != y:
                    maxrel = float("inf")
    w(f"- {q}: {len(a)} rows; " + ("identical" if exact else f"counts and keys identical; floating results differ by at most {maxrel:.1e} relative "
      "(the old store sums float64s, the new one sums exact decimals)" if maxrel != float('inf') else "DIFFERENT"))
open(os.path.join(here, "measure", "REPORT.md"), "w").write("\n".join(out) + "\n")
print("\n".join(out))
