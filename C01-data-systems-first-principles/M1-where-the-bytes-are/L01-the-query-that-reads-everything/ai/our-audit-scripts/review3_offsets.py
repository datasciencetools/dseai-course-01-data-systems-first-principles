# DSEAI · Course 1 · Lesson 1 — The query that reads everything · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""REVIEW-3's read-only measurements (the reviewer's; nothing is written but stdout).
The package's own instrument (strace, read/pread64 on data files, each read's OFFSET laid
over the column chunks' byte ranges from the footers), asked four further questions:
 1. the PHYSICAL order of the chunks in every row group of system two (run B1's store);
 2. of the bytes lying BETWEEN the named columns, what share does DuckDB read, and in how
    many of the 405 row groups — all of the in-between, part of it, none;
 3. what the "neither chunks nor footers" bytes are and whether a query reads them;
 4. how many scans D2's and D3's statements really make (EXPLAIN ANALYZE is not used:
    the own-column bytes read, against one copy of those chunks);
 5. the CSV side: total bytes returned against UNIQUE bytes (is anything read twice?);
 6. pyarrow on the three columns, three runs.
   .venv/bin/python trial/review3_offsets.py [case ...]   > (stdout only)"""
import glob, os, re, struct, subprocess, sys, tempfile
ROOT = "<course-project>"
T = f"{ROOT}/course/course-01-data-systems-first-principles/module-01/c01-m1-l1-the-query-that-reads-everything/trial"
PY = f"{ROOT}/.venv/bin/python"; B1 = f"{T}/runB1/store/trips"
CSV = f"{ROOT}/notebooks/data/tlc/yellow-2025-csv"
import pyarrow.parquet as pq
files = sorted(glob.glob(f"{B1}/*/*.parquet"))
R = {}; col = {}; foot = 0; names = None; order_ok = 0; order_bad = 0; ngroups = 0
neither = 0; idx_bytes = 0
for f in files:
    m = pq.ParquetFile(f).metadata; rs = []; names = [m.schema.column(i).path for i in range(m.num_columns)]
    for g in range(m.num_row_groups):
        ngroups += 1; starts = []
        for c in range(m.num_columns):
            cc = m.row_group(g).column(c)
            s = cc.dictionary_page_offset if cc.has_dictionary_page and cc.dictionary_page_offset else cc.data_page_offset
            s = min(s, cc.data_page_offset)
            rs.append((s, s + cc.total_compressed_size, cc.path_in_schema, g)); starts.append(s)
            col[cc.path_in_schema] = col.get(cc.path_in_schema, 0) + cc.total_compressed_size
        if starts == sorted(starts): order_ok += 1
        else: order_bad += 1
    size = os.path.getsize(f)
    with open(f, "rb") as fh:
        fh.seek(-8, 2); fl = struct.unpack("<I", fh.read(4))[0] + 8
    foot += fl; rs.append((size - fl, size, "FOOTER", -1)); rs.sort(); R[f] = (rs, size)
    covered = sum(e - s for s, e, _, _ in rs); neither += size - covered
    # where do the uncovered bytes lie?
    last_chunk_end = max(e for s, e, l, _ in rs if l != "FOOTER")
    idx_bytes += (size - fl) - last_chunk_end
LINE = re.compile(r"^(\d+)\s+p?read(?:64)?\((\d+)<([^>]*)>,.*?, (\d+)(?:, (\d+))?\)\s+=\s+(\d+)\s*$")
OPEN = re.compile(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,.*, (\d+), (\d+) <unfinished \.\.\.>\s*$")
OPEN2 = re.compile(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,? <unfinished \.\.\.>\s*$")
DONE = re.compile(r"^(\d+)\s+<\.\.\. pread64 resumed>(.*)\)\s+=\s+(\d+)\s*$")

def trace(cmd, base):
    """-> list of (path, offset, n) for pread64 calls on files under base; n_seq = bytes of
    plain read() calls (no offset) on those files."""
    out = []; seq = 0; wait = {}
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        subprocess.run(["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64", "-o", f.name] + cmd,
                       capture_output=True, text=True)
        for line in open(f.name, errors="replace"):
            if base not in line and "resumed" not in line: continue
            m = re.match(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,.*, (\d+), (\d+)\)\s+=\s+(\d+)\s*$", line)
            if m:
                path, off, n = m.group(3), int(m.group(5)), int(m.group(6))
            else:
                o = OPEN.match(line)
                if o: wait[o.group(1)] = (o.group(3), int(o.group(5))); continue
                o = OPEN2.match(line)
                if o: wait[o.group(1)] = (o.group(3), None); continue
                d = DONE.match(line)
                if d and d.group(1) in wait:
                    path, off = wait.pop(d.group(1)); n = int(d.group(3))
                    if off is None:
                        off = int(re.search(r", (\d+), (\d+)$", d.group(2)).group(2))
                else:
                    r = re.match(r"^(\d+)\s+read\((\d+)<([^>]*)>,.*\)\s+=\s+(\d+)\s*$", line)
                    if r and r.group(3).startswith(base): seq += int(r.group(4))
                    continue
            if path.startswith(base): out.append((path, off, n))
    return out, seq

def unique(reads):
    iv = {}
    for p, o, n in reads: iv.setdefault(p, []).append((o, o + n))
    u = 0
    for l in iv.values():
        l.sort(); ce = -1
        for a, b in l:
            if b <= ce: continue
            u += b - max(a, ce); ce = b
    return u

def duck(sql):
    return [PY, "-c", f"import duckdb; duckdb.sql(\"SET enable_progress_bar = false\"); print(duckdb.sql({sql!r}).fetchall())"]

def parquet_case(name, named, cmd):
    reads, seq = trace(cmd, B1); tot = sum(n for _, _, n in reads)
    by = {}; per = {}   # per[(file, g)] = bytes read of in-between (unnamed) columns
    for path, off, n in reads:
        rs, size = R[path]; a, b = off, off + n; cov = 0
        for s, e, l, g in rs:
            if e <= a: continue
            if s >= b: break
            k = min(e, b) - max(s, a)
            if k > 0:
                by[l] = by.get(l, 0) + k; cov += k
                if l not in named and l != "FOOTER": per[(path, g)] = per.get((path, g), 0) + k
        by["(elsewhere)"] = by.get("(elsewhere)", 0) + n - cov
    idx = [names.index(c) for c in named]; lo, hi = min(idx), max(idx)
    between = [c for i, c in enumerate(names) if lo < i < hi and c not in named]
    outside = [c for i, c in enumerate(names) if (i < lo or i > hi)]
    b_read = sum(by.get(c, 0) for c in between); b_all = sum(col[c] for c in between)
    o_read = sum(by.get(c, 0) for c in outside)
    # per row group: the in-between chunks' size, and what was read of them (a re-read counts twice)
    full = part = none = 0
    for path in files:
        rs, _ = R[path]; sizes = {}
        for s, e, l, g in rs:
            if l in between: sizes[g] = sizes.get(g, 0) + e - s
        for g, sz in sizes.items():
            got = per.get((path, g), 0)
            if got == 0: none += 1
            elif got >= 0.98 * sz: full += 1
            else: part += 1
    own = sum(by.get(c, 0) for c in named)
    print(f"[review3] {name}: read {tot:,} (unique {unique(reads):,}; plain read() {seq:,}) · own columns {own:,} = x {own / sum(col[c] for c in named):.2f} "
          f"one copy of their chunks · footers {by.get('FOOTER', 0):,} · elsewhere {by.get('(elsewhere)', 0):,}\n"
          f"          the {len(between)} unnamed columns BETWEEN columns {lo + 1} and {hi + 1}: {b_read:,} read of {b_all:,} they hold = {b_read / max(b_all, 1):.1%} · "
          f"columns OUTSIDE that span: {o_read:,} · row groups (of {ngroups}) whose in-between chunks were read whole {full} · in part {part} · not at all {none}\n"
          f"          per in-between column, read/held: " + " · ".join(f"{c} {by.get(c, 0) / col[c]:.0%}" for c in between), flush=True)

V = f"read_parquet('{B1}/*/*.parquet')"
D2 = open(f"{T}/runD2/snippet.py").read(); D3 = open(f"{T}/runD3/snippet.py").read()
CASES = {
 "one pass, fare, tip WHERE year(pickup)=2025": lambda: parquet_case("DuckDB, one pass, fare, tip WHERE year(pickup) = 2025", ["fare_amount", "tip_amount", "tpep_pickup_datetime"], duck(f"SELECT count(*), avg(fare_amount), avg(tip_amount) FROM {V} WHERE year(tpep_pickup_datetime) = 2025")),
 "fare+tip": lambda: parquet_case("DuckDB, avg(fare), avg(tip)", ["fare_amount", "tip_amount"], duck(f"SELECT avg(fare_amount), avg(tip_amount) FROM {V}")),
 "pickup+tip": lambda: parquet_case("DuckDB, max(pickup), avg(tip)", ["tpep_pickup_datetime", "tip_amount"], duck(f"SELECT max(tpep_pickup_datetime), avg(tip_amount) FROM {V}")),
 "D2": lambda: parquet_case("run D2's snippet.py as written", ["fare_amount", "tip_amount", "tpep_pickup_datetime"], [PY, f"{T}/runD2/snippet.py"]),
 "D3": lambda: parquet_case("run D3's snippet.py as written", ["fare_amount", "tip_amount", "tpep_pickup_datetime", "payment_type"], [PY, f"{T}/runD3/snippet.py"]),
 "tip": lambda: parquet_case("DuckDB, avg(tip)", ["tip_amount"], duck(f"SELECT avg(tip_amount) FROM {V}")),
}
def pyarrow3():
    got = []
    for _ in range(3):
        reads, seq = trace([PY, "-c", f"import pandas as pd; d = pd.read_parquet('{B1}', columns=['fare_amount','tip_amount','tpep_pickup_datetime']); print(len(d))"], B1)
        got.append(sum(n for _, _, n in reads) + seq)
    print(f"[review3] pyarrow (pandas, columns named), fare + tip + pickup, three runs: {got}", flush=True)
def csv_tip():
    reads, seq = trace(duck(f"SELECT avg(tip_amount) FROM read_csv('{CSV}/*.csv')"), CSV)
    tot = sum(n for _, _, n in reads); size = sum(os.path.getsize(f) for f in glob.glob(f"{CSV}/*.csv"))
    print(f"[review3] DuckDB, avg(tip) on the vendor's CSV files: pread64 returned {tot:,} · plain read() {seq:,} · UNIQUE bytes among the preads {unique(reads):,} · the files hold {size:,} "
          f"· bytes returned more than once {tot - unique(reads):,}", flush=True)
CASES["pyarrow3"] = pyarrow3; CASES["csv"] = csv_tip
if __name__ == "__main__":
    print(f"[review3] system two (run B1's store): {len(files)} files · {ngroups} row groups · chunks in the schema's order (by start offset) in {order_ok} row groups, not in {order_bad} · "
          f"column 2 = {names[1]} · column 11 = {names[10]} · column 14 = {names[13]} · footers {foot:,} · neither chunk nor footer {neither:,}, of which between the last chunk and the footer {idx_bytes:,}")
    for k in (sys.argv[1:] or list(CASES)):
        CASES[k]()
