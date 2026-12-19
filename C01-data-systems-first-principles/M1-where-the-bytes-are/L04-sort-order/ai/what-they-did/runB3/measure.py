# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""Measure the bytes each query really reads from the table's files.

Every query runs in a fresh Python process under strace; the return values of every
read/pread on a file inside the table's path are summed -- footers, column chunks,
and any gap the reader fetched along the way. That is what storage billed per byte
read would charge. Two independent readers: pandas (pyarrow) and DuckDB.

    python measure.py [NEW_TABLE_DIR]        -> prints the numbers, writes measure.json
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = "python"
OLD = (HERE / "../table/trips.parquet").resolve()

# The old table: the same questions, written the best way pandas can for one file --
# filters pushed down so pyarrow skips row groups by their min/max.
OLD_PANDAS = {
    "dashboard": """
import pandas as pd
s = pd.Timestamp({day!r}); e = s + pd.Timedelta(days=1)
df = pd.read_parquet({t!r}, columns=["payment_type", "tip_amount"],
     filters=[("tpep_pickup_datetime", ">=", s), ("tpep_pickup_datetime", "<", e)])
print(df.groupby("payment_type").agg(trips=("tip_amount", "size"), avg_tip=("tip_amount", "mean")))""",
    "airport": """
import pandas as pd
df = pd.read_parquet({t!r}, columns=["tpep_pickup_datetime", "total_amount"],
     filters=[("PULocationID", "==", 132),
              ("tpep_pickup_datetime", ">=", pd.Timestamp("2025-01-01")),
              ("tpep_pickup_datetime", "<", pd.Timestamp("2026-01-01"))])
m = df["tpep_pickup_datetime"].dt.month.rename("month")
print(df.groupby(m).agg(trips=("total_amount", "size"), avg_total=("total_amount", "mean")))""",
}
NEW_PANDAS = {
    "dashboard": "import queries; print(queries.dashboard({day!r}, {t!r}))",
    "airport": "import queries; print(queries.airport(2025, {t!r}))",
}
_DUCK = """
import duckdb; c = duckdb.connect(); c.execute("SET memory_limit='5GB'")
print(c.sql('''{sql}''').fetchall())"""
OLD_DUCK = {
    "dashboard": """select payment_type, count(*), avg(tip_amount) from read_parquet('{t}')
  where tpep_pickup_datetime >= TIMESTAMP '{day}' and tpep_pickup_datetime < TIMESTAMP '{day}' + INTERVAL 1 DAY
  group by 1 order by 1""",
    "airport": """select month(tpep_pickup_datetime), count(*), avg(total_amount) from read_parquet('{t}')
  where PULocationID = 132 and tpep_pickup_datetime >= TIMESTAMP '2025-01-01'
    and tpep_pickup_datetime < TIMESTAMP '2026-01-01'
  group by 1 order by 1""",
}
NEW_DUCK = {
    "dashboard": """select payment_type, count(*), avg(tip_amount)
  from read_parquet('{t}/*/*.parquet', hive_partitioning = true, hive_types = {{'pickup_date': VARCHAR}})
  where pickup_date = '{day}' group by 1 order by 1""",
    "airport": """select cast(substr(pickup_date, 6, 2) as INT), count(*), avg(total_amount)
  from read_parquet('{t}/*/*.parquet', hive_partitioning = true, hive_types = {{'pickup_date': VARCHAR}})
  where PULocationID = 132 and pickup_date >= '2025-01-01' and pickup_date < '2026-01-01'
  group by 1 order by 1""",
}

LINE = re.compile(r'^(?:\[?(?:pid\s+)?\d+\]?\s+)?(read|pread64|preadv|preadv2|readv)\((\d+)<([^>]*)>.*\)\s+=\s+(\d+)')


def bytes_read(code, under):
    """Run `code` in a fresh process; bytes it read from files under `under`, and its output."""
    out = subprocess.run(
        ["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64,preadv,preadv2,readv",
         "-o", "/dev/stderr", PY, "-c", code],
        cwd=HERE, capture_output=True, text=True, check=True)
    total = sum(int(m.group(4)) for m in map(LINE.match, out.stderr.splitlines())
                if m and m.group(3).startswith(str(under)))
    return total, out.stdout


def run(which, query, day="2025-07-04", new=HERE / "table"):
    new = Path(new).resolve()
    t, under = (OLD, OLD) if which == "old" else (new, new)
    pandas_code = (OLD_PANDAS if which == "old" else NEW_PANDAS)[query].format(day=day, t=str(t))
    duck_sql = (OLD_DUCK if which == "old" else NEW_DUCK)[query].format(day=day, t=str(t))
    p, p_out = bytes_read(pandas_code, under)
    d, d_out = bytes_read(_DUCK.format(sql=duck_sql), under)
    return {"pandas_bytes": p, "duckdb_bytes": d, "pandas_out": p_out, "duckdb_out": d_out}


def _close(a, b):
    """Same rows and counts; averages equal to 1e-9 (a sum in another order differs in the last digit)."""
    import ast, math
    a, b = ast.literal_eval(a.strip()), ast.literal_eval(b.strip())
    return len(a) == len(b) and all(
        x[:2] == y[:2] and math.isclose(x[2], y[2], rel_tol=1e-9, abs_tol=1e-12) for x, y in zip(a, b))


def main(new=HERE / "table"):
    res = {}
    days = ["2025-07-04", "2025-01-01", "2025-03-15", "2025-11-01", "2025-12-12"]
    for which in ("old", "new"):
        for day in days:
            r = res[f"{which} dashboard {day}"] = run(which, "dashboard", day, new)
            print(f"{which} dashboard {day}: pandas {r['pandas_bytes']:>12,} B   duckdb {r['duckdb_bytes']:>12,} B", flush=True)
        r = res[f"{which} airport"] = run(which, "airport", new=new)
        print(f"{which} airport           : pandas {r['pandas_bytes']:>12,} B   duckdb {r['duckdb_bytes']:>12,} B", flush=True)
    # The answers must not change.
    for day in days:
        assert res[f"old dashboard {day}"]["pandas_out"] == res[f"new dashboard {day}"]["pandas_out"], day
        assert _close(res[f"old dashboard {day}"]["duckdb_out"], res[f"new dashboard {day}"]["duckdb_out"]), day
    assert res["old airport"]["pandas_out"] == res["new airport"]["pandas_out"]
    assert _close(res["old airport"]["duckdb_out"], res["new airport"]["duckdb_out"])
    print("answers identical on the old and the new table (pandas and DuckDB)")
    (HERE / "measure.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    main(*sys.argv[1:])
