#!/usr/bin/env python3
# DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""OPS-412 - the "fares" tile: average fare per trip, and trips / average fare per day.

    fares.py                 the text the dashboard shows
    fares.py --format json   the same numbers for a chart component
    fares.py --format csv    the daily rows only
    fares.py --rule all      every row of the export, nothing set aside (see NOTES.md)
    fares.py --check         re-read every CSV from scratch and compare with the cache

How it stays cheap: the monthly CSVs (about 5 GB, 49 million rows) are never read to answer a
call. Each file is read ONCE, when it is new or has changed, into a small per-day summary under
./cache/. A call lists the folder, compares each file's size and modification time with what the
cache was built from, and adds up the summaries - a few hundredths of a second, standard library
only. DuckDB is imported only on the call that finds a new or changed file.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get(
    "FARES_DATA_DIR", "/data/tlc/yellow-2025-csv"))
CACHE_DIR = Path(os.environ.get("FARES_CACHE_DIR", HERE / "cache"))

YEAR = 2025
DATE_COL = "tpep_pickup_datetime"
FARE_COL = "fare_amount"

# ---- the counting rule (Dana to confirm - NOTES.md, "Decisions") -------------------------------
# "valid": a row counts as a trip when its fare is between 0 and FARE_CAP. Rows with a negative
#          fare (the vendor's reversals and adjustments) and rows above the cap (meter errors:
#          five rows in 2025, up to $863,372.12) are set aside, and counted in the footnote.
# "all":   every row with a readable fare, exactly as exported.
DEFAULT_RULE = "valid"
FARE_CAP = 5000.00          # dollars; baked into the cache - changing it rebuilds the cache

SETTLE_SECONDS = 60         # a file modified more recently than this may still be arriving
SCAN_THREADS = 4            # a refresh must not take the whole machine
SCAN_MEMORY = "2GB"
RECIPE = 2                  # bump when the summary's shape or the SQL below changes

# the per-day columns of a summary, in order
FIELDS = ("n_ok", "cents_ok", "n_neg", "cents_neg", "n_over", "cents_over", "n_nofare")

SCAN_SQL = """
WITH r AS (
    SELECT TRY_CAST("{date_col}" AS TIMESTAMP)::DATE AS d,
           TRY_CAST("{fare_col}" AS DOUBLE)          AS fare
    FROM read_csv(?, header = true, all_varchar = true, delim = ',', quote = '"')
), c AS (
    SELECT d, fare, CAST(ROUND(fare * 100) AS HUGEINT) AS cents FROM r
)
SELECT CAST(d AS VARCHAR)                                                    AS d,
       COUNT(*) FILTER (WHERE fare >= 0 AND fare <= {cap})                   AS n_ok,
       COALESCE(SUM(cents) FILTER (WHERE fare >= 0 AND fare <= {cap}), 0)    AS cents_ok,
       COUNT(*) FILTER (WHERE fare < 0)                                      AS n_neg,
       COALESCE(SUM(cents) FILTER (WHERE fare < 0), 0)                       AS cents_neg,
       COUNT(*) FILTER (WHERE fare > {cap})                                  AS n_over,
       COALESCE(SUM(cents) FILTER (WHERE fare > {cap}), 0)                   AS cents_over,
       COUNT(*) FILTER (WHERE fare IS NULL OR isnan(fare))                   AS n_nofare
FROM c GROUP BY d ORDER BY d
"""


# ---- the cache ---------------------------------------------------------------------------------

def stat_of(path: Path) -> dict:
    st = path.stat()
    return {"name": path.name, "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def list_sources(data_dir: Path) -> list[Path]:
    return sorted(p for p in data_dir.glob("*.csv") if p.is_file())


def entry_path(cache_dir: Path, name: str) -> Path:
    return cache_dir / "files" / (name + ".json")


def load_entry(cache_dir: Path, name: str) -> dict | None:
    try:
        with open(entry_path(cache_dir, name), encoding="utf-8") as fh:
            entry = json.load(fh)
    except (OSError, ValueError):
        return None
    if entry.get("recipe") != RECIPE or entry.get("cap") != FARE_CAP:
        return None
    return entry


def is_fresh(entry: dict | None, st: dict) -> bool:
    return entry is not None and entry.get("source") == st


def scan_file(path: Path, cache_dir: Path) -> dict:
    """Read one CSV whole, once, into its per-day summary. The only place a CSV is read."""
    import duckdb  # imported here: the everyday call never needs it

    before = stat_of(path)
    tmp = cache_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    try:
        con.execute(f"SET threads = {int(SCAN_THREADS)}")
        con.execute(f"SET memory_limit = '{SCAN_MEMORY}'")
        con.execute(f"SET temp_directory = '{tmp}'")
        sql = SCAN_SQL.format(date_col=DATE_COL, fare_col=FARE_COL, cap=repr(float(FARE_CAP)))
        rows = con.execute(sql, [str(path)]).fetchall()
    finally:
        con.close()
    if stat_of(path) != before:
        raise RuntimeError("the file changed while it was being read")
    days, undated, total = {}, [0] * len(FIELDS), 0
    for d, *vals in rows:
        vals = [int(v) for v in vals]
        total += vals[0] + vals[2] + vals[4] + vals[6]
        if d is None:
            undated = vals
        else:
            days[d] = vals
    if total == 0:
        raise RuntimeError("the file holds no rows")
    return {"recipe": RECIPE, "cap": FARE_CAP, "source": before, "rows": total,
            "fields": list(FIELDS), "days": days, "undated": undated,
            "built": datetime.now().isoformat(timespec="seconds")}


def write_entry(cache_dir: Path, entry: dict) -> None:
    path = entry_path(cache_dir, entry["source"]["name"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(entry, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)       # a reader sees the old summary or the new one, never half of one


def gather(data_dir: Path, cache_dir: Path, now: float | None = None):
    """The summaries to answer from, refreshed if a file is new or changed.

    Returns (entries, warnings). Only ONE process refreshes at a time; the others answer from
    what is there (at worst one file behind for a few seconds) instead of queueing up to read
    the same CSV forty times.
    """
    now = time.time() if now is None else now
    warnings: list[str] = []
    sources = list_sources(data_dir)
    if not sources:
        raise SystemExit(f"fares: no .csv file in {data_dir}")
    stats = {p.name: stat_of(p) for p in sources}
    entries = {name: load_entry(cache_dir, name) for name in stats}
    todo = [p for p in sources if not is_fresh(entries[p.name], stats[p.name])]

    if todo:
        cache_dir.mkdir(parents=True, exist_ok=True)
        have_something = any(e is not None for e in entries.values())
        with open(cache_dir / ".lock", "w") as lock:
            try:
                # with nothing to show, wait for whoever is building; otherwise do not wait
                fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if have_something else 0))
                locked = True
            except BlockingIOError:
                locked = False
            if locked:
                for p in todo:
                    name = p.name
                    stats[name] = stat_of(p)
                    entries[name] = load_entry(cache_dir, name)   # another call may have built it
                    if is_fresh(entries[name], stats[name]):
                        continue
                    if now - stats[name]["mtime_ns"] / 1e9 < SETTLE_SECONDS:
                        continue                                  # still arriving: next call
                    try:
                        entries[name] = scan_file(p, cache_dir)
                        write_entry(cache_dir, entries[name])
                    except Exception as exc:  # one bad file never takes the tile down
                        first = (str(exc).strip().splitlines() or [type(exc).__name__])[0]
                        warnings.append(f"{name} could not be read ({first[:160]})")
                # summaries of files that are gone
                for old in (cache_dir / "files").glob("*.json"):
                    if old.name[:-len(".json")] not in stats:
                        old.unlink(missing_ok=True)

    for name, st in stats.items():
        e = entries[name]
        if e is None:
            if not any(name in w for w in warnings):
                warnings.append(f"{name} is new and not counted yet (it is being read, or still arriving)")
        elif not is_fresh(e, st):
            if not any(name in w for w in warnings):
                warnings.append(f"{name} has changed; its earlier version is shown until it is re-read")
    return {n: e for n, e in entries.items() if e is not None}, warnings


# ---- the numbers -------------------------------------------------------------------------------

def combine(entries: dict, year: int, rule: str) -> dict:
    """Add the per-file summaries up into the tile's numbers. Integer cents: exact."""
    per_day: dict[str, list[int]] = {}
    outside = [0] * len(FIELDS)
    for e in entries.values():
        for d, vals in e["days"].items():
            if d.startswith(f"{year:04d}-"):
                acc = per_day.setdefault(d, [0] * len(FIELDS))
            else:
                acc = outside
            for i, v in enumerate(vals):
                acc[i] += v
        for i, v in enumerate(e["undated"]):
            outside[i] += v

    def pick(v):  # (trips, cents) under the rule
        if rule == "all":
            return v[0] + v[2] + v[4], v[1] + v[3] + v[5]
        return v[0], v[1]

    days, trips, cents = [], 0, 0
    tot = [0] * len(FIELDS)
    for d in sorted(per_day):
        v = per_day[d]
        n, c = pick(v)
        trips += n
        cents += c
        for i, x in enumerate(v):
            tot[i] += x
        days.append({"date": d, "trips": n, "avg_fare": round(c / n / 100, 2) if n else None})

    n_all = tot[0] + tot[2] + tot[4]
    c_all = tot[1] + tot[3] + tot[5]
    months = sorted({d[:7] for d in per_day})
    missing = []
    if days:
        first, last = date.fromisoformat(days[0]["date"]), date.fromisoformat(days[-1]["date"])
        have = set(per_day)
        missing = [date.fromordinal(o).isoformat() for o in range(first.toordinal(), last.toordinal())
                   if date.fromordinal(o).isoformat() not in have]
    return {
        "year": year, "rule": rule, "fare_cap": FARE_CAP,
        "avg_fare": round(cents / trips / 100, 2) if trips else None,
        "trips": trips,
        "first_day": days[0]["date"] if days else None,
        "last_day": days[-1]["date"] if days else None,
        "months": months, "files": sorted(entries),
        "days": days,
        "set_aside": {
            "negative_fare_rows": tot[2], "negative_fare_dollars": tot[3] / 100,
            "over_cap_rows": tot[4], "over_cap_dollars": tot[5] / 100,
            "no_fare_rows": tot[6],
            "outside_year_rows": sum(outside[i] for i in (0, 2, 4, 6)),
        },
        "all_rows": {"trips": n_all, "avg_fare": round(c_all / n_all / 100, 2) if n_all else None},
        "valid_rows": {"trips": tot[0], "avg_fare": round(tot[1] / tot[0] / 100, 2) if tot[0] else None},
        "missing_days": missing,
    }


def notes_for(res: dict) -> list[str]:
    s = res["set_aside"]
    out = []
    if res["rule"] == "valid":
        out.append(f"Counted: trips with a fare from $0 to ${res['fare_cap']:,.0f}, by pickup date.")
        out.append(f"Set aside: {s['negative_fare_rows']:,} rows with a negative fare (reversals, adjustments)"
                   f" and {s['over_cap_rows']:,} above ${res['fare_cap']:,.0f} (meter errors).")
        out.append(f"Every row as exported: {res['all_rows']['trips']:,} rows, average ${res['all_rows']['avg_fare']:,.2f}.")
    else:
        out.append("Counted: every row of the export, by pickup date - negative fares and meter errors included.")
        out.append(f"Of these, {s['negative_fare_rows']:,} rows have a negative fare and {s['over_cap_rows']:,} are above"
                   f" ${res['fare_cap']:,.0f}; without them: {res['valid_rows']['trips']:,} trips, average ${res['valid_rows']['avg_fare']:,.2f}.")
    extra = []
    if s["outside_year_rows"]:
        extra.append(f"{s['outside_year_rows']:,} rows with a pickup date outside {res['year']}")
    if s["no_fare_rows"]:
        extra.append(f"{s['no_fare_rows']:,} rows with no readable fare")
    if extra:
        out.append("Not shown: " + " and ".join(extra) + ".")
    return out


def problems_for(res: dict, warnings: list[str]) -> list[str]:
    out = list(warnings)
    ms = res["months"]
    if ms:
        y, m = map(int, ms[0].split("-"))
        expected = []
        while f"{y:04d}-{m:02d}" <= ms[-1]:
            expected.append(f"{y:04d}-{m:02d}")
            y, m = (y, m + 1) if m < 12 else (y + 1, 1)
        gone = [x for x in expected if x not in ms]
        if gone:
            out.append("no trips at all for " + ", ".join(gone) + " (a month's file is missing?)")
    md = [d for d in res["missing_days"] if not any(d.startswith(g) for g in (gone if ms else []))]
    if md:
        out.append(f"{len(md)} day(s) with no trips inside the period, the first {md[0]}")
    return out


# ---- output ------------------------------------------------------------------------------------

def render_text(res: dict, problems: list[str]) -> str:
    L = [f"FARES {res['year']} - {res['first_day']} to {res['last_day']} ({len(res['files'])} monthly files)", ""]
    for p in problems:
        L.append(f"WARNING: {p}")
    if problems:
        L.append("")
    avg = "n/a" if res["avg_fare"] is None else f"${res['avg_fare']:,.2f}"
    L.append(f"Average fare per trip   {avg}")
    L.append(f"Trips                   {res['trips']:,}")
    L.append("")
    L.extend(notes_for(res))
    L.append("")
    L.append(f"{'date':<10}  {'trips':>9}  {'avg_fare':>8}")
    for d in res["days"]:
        a = "" if d["avg_fare"] is None else f"{d['avg_fare']:.2f}"
        L.append(f"{d['date']:<10}  {d['trips']:>9}  {a:>8}")
    return "\n".join(L) + "\n"


def render_csv(res: dict) -> str:
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["date", "trips", "avg_fare"])
    for d in res["days"]:
        w.writerow([d["date"], d["trips"], "" if d["avg_fare"] is None else f"{d['avg_fare']:.2f}"])
    return buf.getvalue()


# ---- the check ---------------------------------------------------------------------------------

def check(data_dir: Path, cache_dir: Path, year: int) -> int:
    """Read every CSV again in ONE independent query and compare with what the cache answers."""
    import duckdb
    entries, warnings = gather(data_dir, cache_dir)
    tmp = cache_dir / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(":memory:")
    con.execute(f"SET temp_directory = '{tmp}'")
    t0 = time.time()
    # typed, auto-detected read: deliberately not the cache's own text-and-cast path
    direct = con.execute(f"""
        SELECT CAST(CAST({DATE_COL} AS DATE) AS VARCHAR) d,
               COUNT(*) FILTER (WHERE {FARE_COL} >= 0 AND {FARE_COL} <= {float(FARE_CAP)!r}) n_ok,
               SUM({FARE_COL}) FILTER (WHERE {FARE_COL} >= 0 AND {FARE_COL} <= {float(FARE_CAP)!r}) s_ok,
               COUNT({FARE_COL}) n_all, SUM({FARE_COL}) s_all
        FROM read_csv(?, union_by_name = true)
        WHERE year({DATE_COL}) = {int(year)} GROUP BY 1 ORDER BY 1""",
        [[str(data_dir / n) for n in sorted(entries)]]).fetchall()
    took = time.time() - t0
    bad = 0
    for rule, ni, si in (("valid", 1, 2), ("all", 3, 4)):
        res = combine(entries, year, rule)
        mine = {d["date"]: d for d in res["days"]}
        n = sum(r[ni] for r in direct)
        s = sum(r[si] or 0 for r in direct)
        ok = n == res["trips"] and len(direct) == len(mine)
        for r in direct:
            m = mine.get(r[0])
            if m is None or m["trips"] != r[ni] or (r[ni] and abs(m["avg_fare"] - r[si] / r[ni]) > 0.006):
                ok = False
        ok = ok and (n == 0 or abs(res["avg_fare"] - s / n) <= 0.006)
        bad += not ok
        print(f"{'OK  ' if ok else 'DIFF'} rule={rule:<5} cache: {res['trips']:,} trips, ${res['avg_fare']}"
              f" | full scan: {n:,} trips, ${s / n:.4f} | {len(direct)} days")
    print(f"full scan of {len(entries)} files took {took:.1f} s")
    for w in warnings:
        print("WARNING:", w)
    return 1 if bad or warnings else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The fares tile (OPS-412).")
    ap.add_argument("--format", choices=("text", "json", "csv"), default="text")
    ap.add_argument("--rule", choices=("valid", "all"), default=DEFAULT_RULE)
    ap.add_argument("--year", type=int, default=YEAR)
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    ap.add_argument("--cache-dir", type=Path, default=CACHE_DIR)
    ap.add_argument("--check", action="store_true", help="full re-scan, compared with the cache")
    a = ap.parse_args(argv)

    if a.check:
        return check(a.data_dir, a.cache_dir, a.year)
    entries, warnings = gather(a.data_dir, a.cache_dir)
    if not entries:
        print("fares: nothing could be read: " + "; ".join(warnings), file=sys.stderr)
        return 2
    res = combine(entries, a.year, a.rule)
    problems = problems_for(res, warnings)
    for p in problems:
        print(f"fares: WARNING: {p}", file=sys.stderr)
    if a.format == "json":
        res["warnings"] = problems
        res["notes"] = notes_for(res)
        out = json.dumps(res, indent=1) + "\n"
    elif a.format == "csv":
        out = render_csv(res)
    else:
        out = render_text(res, problems)
    try:
        sys.stdout.write(out)
        sys.stdout.flush()
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main())
