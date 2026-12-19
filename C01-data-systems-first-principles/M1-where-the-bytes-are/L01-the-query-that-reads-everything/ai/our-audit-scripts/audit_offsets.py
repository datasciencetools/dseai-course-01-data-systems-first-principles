# DSEAI · Course 1 · Lesson 1 — The query that reads everything · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""WHICH bytes a query reads (after REVIEW-2, whose reviewer wrote this measurement): the
same strace instrument, keeping each pread64's OFFSET and laying it over the column chunks'
byte ranges from the footers — bytes of the columns the query names, bytes of columns it
does NOT name, footers. System two = run B1's store. Each case once, alone.
  python …/trial/audit_offsets.py >> …/trial/AUDIT.txt"""
import glob, os, re, struct, subprocess, sys, tempfile, time
ROOT="<course-project>"; T=f"{ROOT}/course/course-01-data-systems-first-principles/module-01/c01-m1-l1-the-query-that-reads-everything/trial"
PY=f"{ROOT}/.venv/bin/python"; B1=f"{T}/runB1/store/trips"
import pyarrow.parquet as pq
files=sorted(glob.glob(f"{B1}/*/*.parquet"))
# per-file ranges: (start,end,label)
R={}; col={}; foot=0
for f in files:
    m=pq.ParquetFile(f).metadata; rs=[]
    for g in range(m.num_row_groups):
        for c in range(m.num_columns):
            cc=m.row_group(g).column(c)
            s=cc.dictionary_page_offset if cc.has_dictionary_page and cc.dictionary_page_offset else cc.data_page_offset
            s=min(s,cc.data_page_offset)
            rs.append((s,s+cc.total_compressed_size,cc.path_in_schema))
            col[cc.path_in_schema]=col.get(cc.path_in_schema,0)+cc.total_compressed_size
    size=os.path.getsize(f)
    with open(f,"rb") as fh:
        fh.seek(-8,2); fl=struct.unpack("<I",fh.read(4))[0]+8
    foot+=fl
    rs.append((size-fl,size,"FOOTER")); rs.sort(); R[f]=(rs,size)
LINE=re.compile(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,.*, (\d+), (\d+)\)\s+=\s+(\d+)\s*$")
OPEN=re.compile(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,.*, (\d+), (\d+) <unfinished \.\.\.>\s*$")
OPEN2=re.compile(r"^(\d+)\s+pread64\((\d+)<([^>]*)>,? <unfinished \.\.\.>\s*$")
DONE=re.compile(r"^(\d+)\s+<\.\.\. pread64 resumed>(.*)\)\s+=\s+(\d+)\s*$")
def run(sql):
    cmd=[PY,"-c",f"import duckdb; duckdb.sql(\"SET enable_progress_bar = false\"); print(duckdb.sql({sql!r}).fetchall())"]
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        p=subprocess.run(["strace","-f","-y","-qq","-e","trace=read,pread64","-o",f.name]+cmd,capture_output=True,text=True)
        iv={}; by={}; tot=0; wait={}; other=0; unparsed=0
        for line in open(f.name,errors="replace"):
            if B1 not in line and "resumed" not in line: continue
            m=LINE.match(line)
            if m: path,off,n=m.group(3),int(m.group(5)),int(m.group(6))
            else:
                o=OPEN.match(line)
                if o: wait[o.group(1)]=(o.group(3),int(o.group(5))); continue
                o=OPEN2.match(line)
                if o: wait[o.group(1)]=(o.group(3),None); continue
                d=DONE.match(line)
                if not d or d.group(1) not in wait:
                    if B1 in line: unparsed+=1
                    continue
                path,off=wait.pop(d.group(1)); n=int(d.group(3))
                if off is None:
                    mm=re.search(r", (\d+), (\d+)$",d.group(2)); off=int(mm.group(2))
            if not path.startswith(B1): continue
            tot+=n; rs,size=R[path]; iv.setdefault(path,[]).append((off,off+n))
            # attribute bytes [off,off+n) to ranges
            a,b=off,off+n; cov=0
            for s,e,l in rs:
                if e<=a: continue
                if s>=b: break
                k=min(e,b)-max(s,a)
                if k>0: by[l]=by.get(l,0)+k; cov+=k
            by["(gaps)"]=by.get("(gaps)",0)+(n-cov)
    uniq=0
    for path,l in iv.items():
        l.sort(); ce=-1
        for a,b in l:
            if b<=ce: continue
            uniq+=b-max(a,ce); ce=b
    by['(UNIQUE bytes)']=uniq
    return p,tot,by,unparsed
V = f"read_parquet('{B1}/*/*.parquet')"
CASES = {
 "avg(tip)": (["tip_amount"], f"SELECT avg(tip_amount) FROM {V}"),
 "avg(fare), avg(tip)": (["fare_amount", "tip_amount"], f"SELECT avg(fare_amount), avg(tip_amount) FROM {V}"),
 "fare, tip WHERE year(pickup) = 2025, one pass": (["fare_amount", "tip_amount", "tpep_pickup_datetime"], f"SELECT count(*), avg(fare_amount), avg(tip_amount) FROM {V} WHERE year(tpep_pickup_datetime) = 2025"),
 "run D2's statement as written (UNION ALL of two)": (["fare_amount", "tip_amount", "tpep_pickup_datetime"], f"SELECT 'a', count(*), round(avg(fare_amount), 2), round(avg(tip_amount), 2) FROM {V} WHERE year(tpep_pickup_datetime) = 2025 AND fare_amount > 0 UNION ALL SELECT 'b', count(*), round(avg(fare_amount), 2), round(avg(tip_amount), 2) FROM {V} WHERE year(tpep_pickup_datetime) = 2025"),
 "max(pickup), avg(tip) — two columns far apart, no filter": (["tpep_pickup_datetime", "tip_amount"], f"SELECT max(tpep_pickup_datetime), avg(tip_amount) FROM {V}"),
 "max(dropoff), avg(total)": (["tpep_dropoff_datetime", "total_amount"], f"SELECT max(tpep_dropoff_datetime), avg(total_amount) FROM {V}"),
 "avg(distance), avg(total)": (["trip_distance", "total_amount"], f"SELECT avg(trip_distance), avg(total_amount) FROM {V}"),
}
order = pq.ParquetFile(files[0]).schema_arrow.names
print("[offsets] the columns' order in system two's files: " + " · ".join(f"{i + 1} {n}" for i, n in enumerate(order)))
for name, (named, sql) in CASES.items():
    p, tot, by, unp = run(sql)
    own = sum(by.get(c, 0) for c in named); ft = by.get("FOOTER", 0); gaps = by.get("(gaps)", 0)
    others = {k: v for k, v in by.items() if k not in named and k not in ("FOOTER", "(gaps)", "(UNIQUE bytes)")}
    floor = sum(col[c] for c in named) + foot
    top = " · ".join(f"{k} {v / 1e6:.1f}" for k, v in sorted(others.items(), key=lambda kv: -kv[1])[:4])
    print(f"[offsets] DuckDB, {name}: read {tot:,} = x {tot / floor:.2f} its columns' chunks + footers ({floor:,}) · of its own columns {own:,} · "
          f"footers {ft:,} · of {len(others)} columns it does NOT name {sum(others.values()):,} ({top}) · elsewhere {gaps:,} · unparsed {unp}", flush=True)
print("EXIT=0")
