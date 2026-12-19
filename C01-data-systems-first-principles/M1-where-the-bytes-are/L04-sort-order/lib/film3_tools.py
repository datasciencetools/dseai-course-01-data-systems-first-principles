"""DSEAI · Course 1 · Lesson 4 — Sort order is a decision · film3_tools.py.
FILM 3 (the correction) of lesson 1.1.4 — the instrument of the notebook's NEW section (imported by
the lesson's notebook, section 10; not filmed). It reads; it writes nothing beside the lesson. Bytes read by a command are
lesson_tools.trace's (strace), as everywhere in the lesson.

What it measures, for the four findings of the claims audit of 2026-12-01:
  1. a column the sort never named, in the file sorted by pickup time: what the footers say of it, group by group;
  2. why the timestamps take more bytes in zone order: the DISTINCT values a row group holds, whether its values are
     in order, and one row group's values written again in another order and with another encoding;
  3. one more layout (work/<mode>/layouts-film3/day_zone, make_layout_film3.py): that it holds the same rows in the order it
     claims, and what each day of the year would read on it, from the footers;
  4. each plain run's OWN queries.py under the lesson's instrument.
"""
import datetime as dt
import glob
import io
import os

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import lesson_tools as lt

P, D, Z = "tpep_pickup_datetime", "tpep_dropoff_datetime", "PULocationID"
FULL = 122880
HERE = str(lt.HERE)
LAYOUT3 = str(lt.WORK / "layouts-film3")   # DSEAI: built in work/<mode> by lesson_tools.prepare()
DAY_ZONE = LAYOUT3 + "/day_zone/trips.parquet"


def ranges(path, col):
    """[(min, max)] of `col`, one a row group, from the footer."""
    m = pq.ParquetFile(path).metadata
    c = m.schema.names.index(col)
    return [(m.row_group(g).column(c).statistics.min, m.row_group(g).column(c).statistics.max)
            for g in range(m.num_row_groups)]


def opened_on(rng, day):
    """The row groups whose range of a time column cannot rule one calendar day out."""
    a = dt.datetime.combine(day, dt.time()); b = a + dt.timedelta(days=1)
    return [g for g, (lo, hi) in enumerate(rng) if lo < b and hi >= a]


def year_of(rng, days=None):
    """Groups opened by each day of 2025: mean, median, most. DSEAI: `days` (day numbers from 1 January)
    limits it to the days a table holds - None, every day of 2025 (as the film: full mode)."""
    days = range(365) if days is None else days
    per = sorted(len(opened_on(rng, dt.date(2025, 1, 1) + dt.timedelta(days=k))) for k in days)
    return {"mean": sum(per) / len(per), "median": per[len(per) // 2], "most": per[-1], "least": per[0]}


def span_hours(rng):
    """The median width of a group's range, in hours, without the first and the last group (as the lesson's `why`)."""
    s = sorted((hi - lo).total_seconds() / 3600 for lo, hi in rng[1:-1])
    return s[len(s) // 2]


def every_column(path):
    """For every column: in how many row groups its range is the column's whole range in the file."""
    m = pq.ParquetFile(path).metadata
    out = {}
    for c, name in enumerate(m.schema.names):
        st = [m.row_group(g).column(c).statistics for g in range(m.num_row_groups)]
        lo, hi = min(s.min for s in st), max(s.max for s in st)
        out[name] = sum(1 for s in st if s.min == lo and s.max == hi)
    return out


# ---- 2. the timestamps -------------------------------------------------------------------------------------------
def per_group(path, col):
    """For every row group: rows, distinct values of `col`, whether `col` is in order inside it, the chunk's bytes,
    whether the chunk has a dictionary page, the zone's min and max."""
    pf = pq.ParquetFile(path); m = pf.metadata
    c, z = m.schema.names.index(col), m.schema.names.index(Z)
    out = []
    for g in range(m.num_row_groups):
        v = pf.read_row_group(g, columns=[col])[col].to_numpy().astype("i8")
        cc = m.row_group(g).column(c)
        out.append({"rows": len(v), "distinct": int(len(np.unique(v))), "in_order": bool((np.diff(v) >= 0).all()),
                    "bytes": cc.total_compressed_size, "dictionary": bool(cc.has_dictionary_page),
                    "span_hours": float((v.max() - v.min()) / 3.6e9),
                    "one_zone": m.row_group(g).column(z).statistics.min == m.row_group(g).column(z).statistics.max})
    return out


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs)


def written(values, how="default"):
    """The bytes of ONE column chunk holding `values`, written by pyarrow with ZSTD: `default` (the writer's own
    choice, as the lesson's files: a dictionary), `plain` (no dictionary), `delta` (DELTA_BINARY_PACKED)."""
    kw = {"default": {}, "plain": {"use_dictionary": False},
          "delta": {"use_dictionary": False, "column_encoding": {"t": "DELTA_BINARY_PACKED"}}}[how]
    buf = io.BytesIO()
    pq.write_table(pa.table({"t": pa.array(values)}), buf, compression="zstd", **kw)
    return pq.ParquetFile(io.BytesIO(buf.getvalue())).metadata.row_group(0).column(0).total_compressed_size


def one_group(path, g, col):
    """Row group g's values of `col`: as stored, and the same values in a shuffled order (seed 0), under three
    encodings."""
    v = pq.ParquetFile(path).read_row_group(g, columns=[col])[col].combine_chunks().to_numpy()
    sh = v.copy(); np.random.RandomState(0).shuffle(sh)
    out = {"rows": len(v), "distinct": int(len(np.unique(v))), "in_order": bool((np.diff(v.astype("i8")) >= 0).all()),
           "span_hours": float((v.max() - v.min()).astype("m8[s]").astype("i8") / 3600)}
    for how in ("default", "plain", "delta"):
        out[how] = {"as_stored": written(v, how), "shuffled": written(sh, how)}
    return out


# ---- 3. the layout day -> zone -> time ---------------------------------------------------------------------------
def order_check_rows(path):
    """Row by row: how often (day, zone, pickup time) DESCENDS from one row to the next in the file (0 = sorted), how
    many row groups hold rows of two calendar days, the rows."""
    pf = pq.ParquetFile(path); last, bad, two_days, rows = None, 0, 0, 0
    for g in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(g, columns=[P, Z])
        p = t[P].to_numpy().astype("M8[us]").astype("i8"); z = t[Z].to_numpy().astype("i8")
        day = p // 86400000000
        two_days += int(day.min() != day.max()); rows += len(p)
        k = [day, z, p]
        if last is not None:
            k = [np.concatenate([[l], a]) for l, a in zip(last, k)]
        lt_, eq = np.zeros(len(k[0]) - 1, bool), np.ones(len(k[0]) - 1, bool)
        for a in k:
            d = np.diff(a); lt_ |= eq & (d < 0); eq &= d == 0
        bad += int(lt_.sum()); last = [a[-1] for a in k]
    return {"rows": rows, "descents": bad, "groups": pf.metadata.num_row_groups, "groups_holding_two_days": two_days}


def chunk_sizes(path, cols):
    """{group: the compressed bytes of `cols`' chunks in it}, and the footer's bytes (lesson_tools.Footers)."""
    foot = lt.Footers(path); size = {}
    for rs in foot.ranges.values():
        for s0, e0, label, g in rs:
            if label in cols:
                size[g] = size.get(g, 0) + e0 - s0
    return size, foot.footer_bytes


def year_bytes(path, cols):
    """For each day of 2025: the bytes the dashboard must read by the footers — the chunks of its columns in the
    row groups the day's filter cannot rule out, plus the footer."""
    size, footer = chunk_sizes(path, cols); rng = ranges(path, P)
    return [sum(size[g] for g in opened_on(rng, dt.date(2025, 1, 1) + dt.timedelta(days=k))) + footer
            for k in range(365)]


# ---- 4. the plain runs' own queries ------------------------------------------------------------------------------
_SAME = ("\nimport pandas as pd\npd.testing.assert_frame_equal(new, old, check_exact=False, rtol=1e-12)"
         "\nprint('SAME AS ON THE ORIGINAL')")
OWN = {"runA1": ("import queries as q\nnew = q.dashboard(q.NEW, '2025-07-04')\nold = q.dashboard(q.OLD, '2025-07-04')",
                 "import queries as q\nnew = q.airport(q.NEW)\nold = q.airport(q.OLD)"),
       "runA2": ("import queries as q\nnew = q.dashboard('2025-07-04')\nold = q.dashboard('2025-07-04', q.OLD)",
                 "import queries as q\nnew = q.jfk_by_month()\nold = q.jfk_by_month(q.OLD)"),
       "runA3": ("import queries as q\nnew = q.dashboard('2025-07-04')\nold = q.dashboard('2025-07-04', q.OLD)",
                 "import queries as q\nnew = q.airport()\nold = q.airport(q.OLD)")}


def own(run):
    """The run's own queries.py (its dashboard on 4 July, its airport page) under the lesson's instrument: bytes its
    reads returned on the run's NEW table (the original, read after it for the comparison, lies outside `bases` and is
    not counted), the files it read there, its return code, and whether its answer equals its own answer on the
    original table (the run's own comparison: rtol 1e-12). -B: no .pyc is written into the run."""
    d = f"{lt.TRIAL}/{run}"; out = {}
    for name, code in zip(("day", "jfk"), OWN[run]):
        done, reads = lt.trace([lt.PY, "-B", "-c", code + _SAME], cwd=d, bases=(d + "/table",))
        out[name] = sum(n for _, _, n in reads)
        out[name + "_files"] = len({p for p, _, _ in reads})
        out[name + "_rc"] = done.returncode
        out[name + "_same_answer"] = done.stdout.strip().endswith("SAME AS ON THE ORIGINAL")
    out["table_files"] = len(glob.glob(d + "/table/**/*.parquet", recursive=True))
    return out
