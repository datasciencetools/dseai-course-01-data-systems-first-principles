# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Profile the vendor's CSVs as TEXT: what each column really holds (null/empty, shapes, decimals, ranges)."""
import sys, duckdb, json
SRC = "/data/tlc/yellow-2025-csv/*.csv"
con = duckdb.connect()
con.execute("SET memory_limit='3GB'; SET threads=8")
con.execute(f"CREATE VIEW t AS SELECT * FROM read_csv('{SRC}', all_varchar=true, header=true, filename=true)")
cols = [r[0] for r in con.execute("DESCRIBE t").fetchall() if r[0] != 'filename']
out = {}
for c in cols:
    q = f'''SELECT count(*) n, count(*) FILTER (WHERE "{c}" IS NULL) nulls,
      count(*) FILTER (WHERE "{c}" = '') empties,
      approx_count_distinct("{c}") ndv, max(length("{c}")) maxlen,
      count(*) FILTER (WHERE regexp_full_match("{c}", '-?[0-9]+')) ints,
      count(*) FILTER (WHERE regexp_full_match("{c}", '-?[0-9]+\\.[0-9]+')) decs,
      max(CASE WHEN regexp_full_match("{c}", '-?[0-9]+\\.[0-9]+') THEN length(split_part("{c}", '.', 2)) END) maxdp,
      count(*) FILTER (WHERE regexp_full_match("{c}", '-0(\\.0*)?')) negzero,
      count(*) FILTER (WHERE regexp_full_match("{c}", '[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}} [0-9]{{2}}:[0-9]{{2}}:[0-9]{{2}}')) ts,
      min("{c}") mn, max("{c}") mx FROM t'''
    r = con.execute(q).fetchone()
    names = ["n","nulls","empties","ndv","maxlen","ints","decs","maxdp","negzero","ts","min","max"]
    out[c] = dict(zip(names, r))
    print(c, out[c], flush=True)
json.dump(out, open(sys.argv[1], "w"), indent=1, default=str)
