# DSEAI · Course 1 · Lesson 1 — The query that reads everything · lab/tests/test_lab.py
"""The lab's checks. Each names the defect it catches; all of them pass on a correct system.
Run:  python -m pytest -q tests        (from lab/; DSEAI_LAB_SYSTEM picks another system folder)

Every store under test is built from the slice AND the vendor's next month (next_month.py's whole file), so it holds
at least two monthly files in sample mode too."""
import os
import shutil

import duckdb
import pytest

from bytes import measure_python
from conftest import copy_vendor

# The questions: asked with their columns NOT in alphabetical order (an answer handed to the wrong name shows), and
# one on two columns with real NULLs (July has a million in each; the two sit side by side in the files, so an honest
# pass reads the same bytes every time). "third_fare_and_extra" is the hidden third of the specification: named here,
# measured here.
QUESTIONS = {"fare_and_tip": ["tip_amount", "fare_amount"],
             "tip_and_tolls": ["tolls_amount", "tip_amount"],
             "third_fare_and_extra": ["fare_amount", "extra"],
             "with_nulls": ["congestion_surcharge", "Airport_fee"]}
BUDGETED = sorted(QUESTIONS)                      # every question is held to a byte budget
ROOM = 1.3   # the budget: 30 % above the most an honest one-pass query read in three runs ON THIS ENGINE
NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
           "FLOAT", "DOUBLE", "DECIMAL")


def csv_sql(files):
    return "read_csv([" + ", ".join(f"'{f}'" for f in files) + "], union_by_name = true)"


def parquet_sql(files):
    return "read_parquet([" + ", ".join(f"'{f}'" for f in files) + "], union_by_name = true)"


def fingerprint(csv_files, parquet_files):
    """Column by column, the CSV's and the store's: how many values are not NULL, and an ORDER-FREE fingerprint of
    the values (the sum of their hashes; numbers compared as numbers, so a wider type is not a change); and one of
    each TRIP's values together (a column joined back onto the wrong trips shows). The values are the vendor's file as
    DuckDB's read_csv reads it: an empty field is NULL. Names are compared without regard to case."""
    kinds = duckdb.sql(f"DESCRIBE SELECT * FROM {csv_sql(csv_files)}").fetchall()
    stored = duckdb.sql(f"DESCRIBE SELECT * FROM {parquet_sql(parquet_files)}").fetchall()
    missing = sorted({c.lower() for c, *_ in kinds} - {c.lower() for c, *_ in stored})
    assert not missing, f"the store lost the vendor's columns {missing}"
    parts, names, together = ["count(*)"], ["rows"], []
    for c, t, *_ in kinds:
        cast = "DOUBLE" if t.startswith(NUMERIC) else "TIMESTAMP" if t.startswith("TIMESTAMP") else "VARCHAR"
        parts += [f'count("{c}")', f'sum(hash(CAST("{c}" AS {cast})))']
        names += [f"{c}: values", f"{c}: fingerprint"]
        together.append(f'CAST("{c}" AS {cast})')
    parts.append(f"sum(hash({', '.join(together)}))")
    names.append("the trips: each trip's values together")
    sql = ", ".join(parts)
    want = duckdb.sql(f"SELECT {sql} FROM {csv_sql(csv_files)}").fetchall()[0]
    got = duckdb.sql(f"SELECT {sql} FROM {parquet_sql(parquet_files)}").fetchall()[0]
    return [n for n, w, g in zip(names, want, got) if w != g]


def trips_files(store):
    """Every file of the store's trips: its name and its CONTENT (how many trips, and an order-free fingerprint of
    them) - a month replaced by other trips shows; a month written again with the same trips does not."""
    return sorted((f.name,) + duckdb.sql(f"SELECT count(*), bit_xor(hash(t)) FROM read_parquet('{f}') t").fetchall()[0]
                  for f in (store / "trips").glob("*.parquet"))


def month_files(store, csv_name):
    """The store's files of one vendor file (named after it)."""
    return sorted(f for f in (store / "trips").glob("*.parquet") if csv_name[:-4] in f.name)


def direct_tile(files):
    rows = duckdb.sql(f"SELECT CAST(tpep_pickup_datetime AS DATE), count(*), avg(fare_amount) "
                      f"FROM {csv_sql(files)} GROUP BY 1 ORDER BY 1").fetchall()
    headline = duckdb.sql(f"SELECT avg(fare_amount) FROM {csv_sql(files)}").fetchall()[0][0]
    return headline, rows


def assert_tile(got, files, headline_too=True):
    headline, rows = direct_tile(files)
    assert not headline_too or abs(got["average_fare"] - round(headline, 2)) <= 0.005 + 1e-9, (got["average_fare"], headline)
    assert [d["day"] for d in got["days"]] == [str(r[0]) for r in rows]
    assert [d["trips"] for d in got["days"]] == [r[1] for r in rows]
    assert all(abs(d["average_fare"] - round(r[2], 2)) <= 0.005 + 1e-9 for d, r in zip(got["days"], rows))


def assert_averages(system, store, files, cols):
    want = duckdb.sql(f"SELECT {', '.join(f'avg({c})' for c in cols)} FROM {csv_sql(files)}").fetchall()[0]
    got = system["averages"].averages(str(store), cols)
    for c, w in zip(cols, want):
        assert got[c] == pytest.approx(w, rel=1e-9), (c, got[c], w)


# --- 1. silent correctness: the tile's numbers ------------------------------------------------------------------
def test_tile_average_fare_is_total_over_trips(system, store, vendor):
    """Catches: the average taken as the mean of the DAILY averages (a day of 3 trips weighs as much as a day of
    100,000)."""
    want = duckdb.sql(f"SELECT avg(fare_amount) FROM {csv_sql(vendor)}").fetchall()[0][0]
    got = system["tile"].tile(str(store))
    assert abs(got["average_fare"] - round(want, 2)) <= 0.005 + 1e-9, (got["average_fare"], want)


def test_tile_days_match_a_direct_query(system, store, vendor):
    """Each day's trips and average fare, against ONE direct query of the vendor's files (by pickup date)."""
    assert_tile(system["tile"].tile(str(store)), vendor, headline_too=False)


def test_tile_refresh_reads_under_a_megabyte(system_dir, store):
    """The monitor's number: what one refresh reads from the store. (The starting system passes this.)"""
    code = (f"import sys; sys.path.insert(0, {str(system_dir)!r}); from tile import tile; "
            f"tile({str(store)!r})")
    assert measure_python(code, [store])["bytes"] < 1_000_000


def test_the_store_keeps_every_column_and_value(store, vendor):
    """Catches: an ingest that drops a column of the vendor's, or changes or loses values (the trips any later
    question will read). Each of the vendor's columns must be in the store's trips with as many values and the same
    values (an order-free fingerprint); a column of your own beside them is fine."""
    differ = fingerprint(vendor, sorted((store / "trips").glob("*.parquet")))
    assert not differ, f"the store's trips are not the vendor's: {differ}"


# --- 2. cost: the 'any other question' helper ------------------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(QUESTIONS))
def test_averages_are_right(name, system, store, vendor):
    """Catches: a filter that drops trips (a year kept, a sign kept), the answers handed to the wrong names, a NULL
    counted as a zero or as a trip, one file of the store read instead of all. Every question, against ONE direct
    query of the vendor's files: SQL's avg, NULLs left out."""
    assert_averages(system, store, vendor, QUESTIONS[name])


_MEASURED = {}


def measured(name, system_dir, store):
    """One question, measured once a session with the lab's one instrument (bytes.py, strace): an honest one-pass
    query three times, then the system's helper once. Each is {"read", "mapped", "bytes"}."""
    if name not in _MEASURED:
        cols = QUESTIONS[name]
        pattern = f"{store}/trips/*.parquet"
        honest = (f"import duckdb; duckdb.sql(\"SELECT {', '.join(f'avg({c})' for c in cols)} "
                  f"FROM read_parquet('{pattern}', union_by_name = true)\").fetchall()")
        code = (f"import sys; sys.path.insert(0, {str(system_dir)!r}); from averages import averages; "
                f"averages({str(store)!r}, {cols!r})")
        _MEASURED[name] = {"honest": [measure_python(honest, [store]) for _ in range(3)],
                           "helper": measure_python(code, [store])}
    return _MEASURED[name]


@pytest.mark.parametrize("name", sorted(BUDGETED))
def test_question_reads_under_its_budget(name, system_dir, store):
    """Catches what costs BYTES: the same columns read twice (a UNION ALL of two SELECTs that each read them), a
    filter on a column the question does not need, columns the question never named, a temporary copy of every
    column. The budget is MEASURED here: an honest one-pass DuckDB query, three runs, on your store and this engine,
    + 30 %. It holds the bytes of ANY reader taken out of the store it is given: reads, kernel copies, a file mapped
    into memory (counted whole), another name of a store file (bytes.py says exactly what it sees and does not). One
    that reads a third more than DuckDB's one pass is refused even when it reads only the named columns once. It does
    NOT hold the shape of the question: asked once per column, each column read once, a question reads about an
    honest pass's bytes."""
    m = measured(name, system_dir, store)
    budget = ROOM * max(h["bytes"] for h in m["honest"])
    got = m["helper"]
    assert got["bytes"] > 0, f"{name}: the helper read nothing from {store} - it must answer from the store it is given"
    rule = (" - a rule of the counter, not a cost: read without a map (README, 'Before you pick a reader')"
            if got["mapped"] else "")
    assert got["bytes"] <= budget, (f"{name}: the helper read {got['bytes']:,} bytes ({got['mapped']:,} of them "
                                    f"mapped into memory, counted whole{rule}); budget {budget:,.0f} (an honest one "
                                    f"pass, + 30 %)")


# --- 3. reliability: what the vendor sends next ------------------------------------------------------------------------
ORDINARY = {}                                     # store -> the report's keys that name a file taken CLEAN


@pytest.fixture()
def fresh(system, vendor, made, tmp_path):
    v = copy_vendor(vendor, tmp_path / "vendor")
    first = system["ingest"].ingest(str(v), str(tmp_path / "store"))
    ORDINARY[str(tmp_path / "store")] = {k for k, x in (first or {}).items() if any(f.name in str(x) for f in vendor)}
    return v, tmp_path / "store", made


def put(v, name, data):
    """The vendor sends `data` under `name`: a new file in its folder (never written through a link to the slice)."""
    (v / name).unlink(missing_ok=True)
    (v / name).write_bytes(data if isinstance(data, bytes) else data.encode())


def ingest_loudly(system, v, store):
    """The ingest's report - or, if it raised, {"error": ...} and raised = True (refusing loudly is allowed). The
    vendor's folder is the vendor's: around every ingest each of its files keeps its name, size and time of change."""
    look = lambda: sorted((p.name, p.is_symlink(), p.lstat().st_size, p.lstat().st_mtime_ns) for p in v.iterdir())
    listing = look()
    try:
        report, raised = system["ingest"].ingest(str(v), str(store)), False
    except Exception as e:              # noqa: BLE001
        report, raised = {"error": str(e)}, True
    assert look() == listing, f"the ingest added, moved, removed or changed a vendor file: {listing} -> {look()}"
    return report, raised


def test_a_file_still_arriving_does_not_change_the_tile(system, fresh):
    """Catches: an ingest that takes a file the vendor is still writing - one cut mid-line, and one cut inside its
    last field (every field there, no final newline) - or that moves it away, or never looks at it again once it is
    whole; and one that loses a month it already holds when that month's file is sent again, still being written.
    Each cut: nothing of it in the store, the tile as before, its name in the report, the vendor's folder as it was.
    Then the file, whole: taken. Then a cut under the name of a month the store already holds: that month stays."""
    v, store, made = fresh
    name = made["arriving"].name
    before, files_before = system["tile"].tile(str(store)), trips_files(store)
    for cut in (made["arriving"].read_bytes(),                                   # cut mid-line: fields missing
                made["broken"].read_bytes().replace(b"n/a", b"9.5")[:-3]):       # cut inside its LAST field
        put(v, name, cut)
        report, _ = ingest_loudly(system, v, store)
        assert system["tile"].tile(str(store)) == before
        assert name in str(report), "the report should say the file was not taken"
        assert trips_files(store) == files_before, f"a file still being written changed trips/: {trips_files(store)}"
    put(v, name, made["broken"].read_bytes().replace(b"n/a", b"9.5"))         # the same file, now whole
    ingest_loudly(system, v, store)
    files = sorted(v.glob("*.csv"))
    assert_tile(system["tile"].tile(str(store)), files)
    assert month_files(store, name), f"{name}, once whole, is not in the store"
    whole = made["whole"].name                                                   # a month the store holds
    before, files_before = system["tile"].tile(str(store)), trips_files(store)
    put(v, whole, made["whole"].read_bytes()[:500_000])
    report, _ = ingest_loudly(system, v, store)
    assert whole in str(report), "the report should say the file was not taken"
    assert trips_files(store) == files_before, f"{whole}, sent again still being written, changed trips/"
    assert system["tile"].tile(str(store)) == before, f"{whole}, sent again still being written, moved the tile"


def test_a_new_column_is_never_dropped_silently(system, fresh):
    """Catches: the vendor's 21st column read and thrown away (or kept by name with its values lost) without a word,
    and a file said to be refused that is published anyway. Either choice passes: REFUSED (named in the report's
    'refused', trips/ unchanged, the tile as before) or ACCEPTED (named with its new column in the report's
    'new_columns', and every one of its columns, the new one included, in the store with the file's own values)."""
    v, store, made = fresh
    name = made["drifted"].name
    before, files_before = system["tile"].tile(str(store)), trips_files(store)
    shutil.copyfile(made["drifted"], v / name)
    report, raised = ingest_loudly(system, v, store)
    assert not raised, f"the ingest raised on a new column: {report} (refuse it by name in 'refused', or keep it)"
    kept = month_files(store, name)
    if name in str(report.get("refused", "")):
        assert trips_files(store) == files_before, f"{name} is said to be refused, and trips/ changed: {trips_files(store)}"
        assert system["tile"].tile(str(store)) == before, f"{name} is said to be refused, and the tile moved"
        return
    named = [c for f, c in report.get("new_columns", {}).items() if os.path.basename(str(f)) == name]   # a path will do
    assert "new_fee" in str(named), f"neither refused nor reported: {report}"
    assert kept, f"{name} is reported with its new column, and nothing of it is in the store"
    differ = fingerprint([made["drifted"]], kept)
    assert not differ, f"{name} is in the store, but not as the vendor sent it: {differ}"


# The kinds of a line that does not parse: (what is put on that line, the columns it touches).
FARE, PICKUP, DROPOFF, PASSENGERS, VENDOR = 10, 1, 2, 3, 0
BROKEN = {"fare": ("field", FARE, "n/a"), "fare_dashes": ("field", FARE, "--"),
          "pickup_time": ("field", PICKUP, "n/a"), "dropoff_time": ("field", DROPOFF, "n/a"),
          "passenger_count": ("field", PASSENGERS, "n/a"), "vendor": ("field", VENDOR, "??"),
          "passengers_fraction": ("field", PASSENGERS, "1.5"),     # a number, not a WHOLE one: a cast would round it
          "zone_fraction": ("field", 7, "100.5"),                  # the same in another whole-number column (PULocationID)
          "short": ("short", 17, None), "long": ("long", None, "7.7")}
COLUMN_NAMES = ["VendorID", "tpep_pickup_datetime", "tpep_dropoff_datetime", "passenger_count", "trip_distance",
                "RatecodeID", "store_and_fwd_flag", "PULocationID", "DOLocationID", "payment_type", "fare_amount",
                "extra", "mta_tax", "tip_amount", "tolls_amount", "improvement_surcharge", "total_amount",
                "congestion_surcharge", "Airport_fee", "cbd_congestion_fee"]


def broken_lines(text, kind, at=40_000):
    """(the file with ONE line that does not parse, the file without that line, the columns that line touches).
    `text` is a whole vendor file; its line `at` (a trip: line 0 is the header) is spoiled as `kind` says."""
    how, k, value = BROKEN[kind]
    lines = text.split("\n")
    fields = lines[at].split(",")
    assert len(fields) == 20, fields
    if how == "field":
        fields[k] = value
        touched = [COLUMN_NAMES[k]]
    elif how == "short":                                   # a field missing (three, in fact)
        fields = fields[:k]
        touched = COLUMN_NAMES[k:]
    else:                                                  # a field too many
        fields = fields + [value]
        touched = []
    bad = lines[:at] + [",".join(fields)] + lines[at + 1:]
    good = lines[:at] + lines[at + 1:]
    return "\n".join(bad), "\n".join(good), touched


def check_a_bad_file(system, v, store, name, bad, good, whole, touched, tmp_path):
    """One bad file sent under `name`. REFUSED loudly: trips/ and the tile as before. Or TAKEN - with every line or
    without the bad one - AND named in the report outside 'ingested', and every OTHER value of the file as sent."""
    trips = bad.count("\n") - 1                                # one line each; the header's line is not a trip
    before, files_before = system["tile"].tile(str(store)), trips_files(store)
    put(v, name, bad)
    report, raised = ingest_loudly(system, v, store)
    if raised or name in str(report.get("refused", "")):
        assert trips_files(store) == files_before, f"{name} is refused, and trips/ changed: {trips_files(store)}"
        assert system["tile"].tile(str(store)) == before, f"{name} is refused, and the tile moved"
        return
    kept = month_files(store, name)
    assert kept, f"{name} is neither refused nor in the store: {report}"
    rows = duckdb.sql(f"SELECT count(*) FROM {parquet_sql(kept)}").fetchall()[0][0]
    clean = sorted(p.name for p in v.glob("*.csv"))[0]           # the slice's first month: never a bad file
    said = any(name in str(x) and clean not in str(x)          # named under a key that does not name a clean file too
               for k, x in report.items() if k != "ingested" and k not in ORDINARY.get(str(store), ()))
    assert said and rows in (trips, trips - 1), \
        f"{name}: {trips:,} trips sent, {rows:,} in the store, and the report says {report}"
    (tmp_path / "good.csv").write_text(good)
    (tmp_path / "whole.csv").write_text(whole)
    aside = ("rows", "the trips: each trip's values together") + tuple(f"{c}: " for c in touched)
    others = [[n for n in fingerprint([tmp_path / f], kept) if not n.startswith(aside)]
              for f in ("good.csv", "whole.csv")]
    assert not others[0] or not others[1], \
        f"{name} is taken, and values other than the bad line's are not as sent: {others[0]} / {others[1]}"
    for c in touched:                                          # the bad line's column(s): every OTHER trip's value
        want = duckdb.sql(f'SELECT count("{c}") FROM {csv_sql([tmp_path / "good.csv"])}').fetchall()[0][0]
        got = duckdb.sql(f'SELECT count("{c}") FROM {parquet_sql(kept)}').fetchall()[0][0]
        assert got >= want, f"{name} is taken, and {c} lost values on other trips: {got:,} of {want:,}"


@pytest.mark.parametrize("kind", sorted(BROKEN))
def test_a_line_that_does_not_parse_is_never_dropped_silently(kind, system, fresh, tmp_path):
    """Catches: an ingest that skips a line it cannot read, pads it or cuts it, or reads its bad value as a NULL or
    a zero, without a word (DuckDB's ignore_errors, null_padding; a NULL spelling); one that checks some columns
    only; one that takes and reports the file but changes its other values; one that loses a month it holds when
    that month is sent again with a bad line. The vendor's file ends with a newline, and ONE of its 150,000 trips
    does not parse: a value that is not of its column's type (eight kinds over six columns, a fraction in two whole-number
    columns among them), a field missing, a field too many. Passes: the file REFUSED loudly (an exception, or its name in the report's 'refused'; trips/
    unchanged, the tile as before); or taken - with every line or without that one - AND the file named in the report
    outside 'ingested' under a key that does not also name the files it takes clean, every other value as sent - the bad line's own
    column included, on every other trip. Twice: as a new month (the bad line at trip 40,000), and under a month the
    store holds (the bad line near the file's end, trip 149,990: past where a check of the file's head
    would stop)."""
    v, store, made = fresh
    for name, whole, at in ((made["broken"].name, made["broken"].read_text().replace("n/a", "9.5", 1), 40_000),
                            (made["whole"].name, made["whole"].read_text(), 149_990)):
        bad, good, touched = broken_lines(whole, kind, at)
        check_a_bad_file(system, v, store, name, bad, good, whole, touched, tmp_path)


def test_a_resent_month_replaces_the_old_one(system, fresh):
    """Catches: an ingest that skips a month it has converted before when the vendor sends that month AGAIN, changed
    (here: its first 1,000 trips taken out), then a THIRD time at the same size (the LAST trip's fare changed by one
    digit), then a FOURTH time as it first was, then a FIFTH time with 500 trips taken out and a time stamp a day OLDER
    than the first (a copy that kept its date); and anything that answers from what it kept before. After each
    ingest, the tile and the averages are held against one direct query of the files as they now are - on this
    store, not the session's."""
    v, store, made = fresh
    name = made["whole"].name
    cols = QUESTIONS["fare_and_tip"]
    system["tile"].tile(str(store))
    system["averages"].averages(str(store), cols)            # whatever a system keeps between calls, it keeps it now
    text = made["whole"].read_text().split("\n")

    def send(lines, stamp=None):
        (v / (name + ".new")).write_text("\n".join(lines))
        if stamp:
            os.utime(v / (name + ".new"), (stamp, stamp))     # a copy that kept its date (cp -p, rsync -t)
        os.replace(v / (name + ".new"), v / name)             # the link is replaced by the vendor's new file
        ingest_loudly(system, v, store)
        files = sorted(v.glob("*.csv"))
        assert_tile(system["tile"].tile(str(store)), files)
        assert_averages(system, store, files, cols)

    send(text[:1] + text[1001:])
    again = text[:1] + text[1001:]                             # ... the same size, the LAST trip's fare changed
    f = again[-2].split(",")                                  # the text ends with a newline: [-1] is ""
    k = next(i for i, ch in enumerate(f[FARE]) if ch.isdigit())
    f[FARE] = f[FARE][:k] + ("9" if f[FARE][k] != "9" else "1") + f[FARE][k + 1:]
    again[-2] = ",".join(f)
    send(again)
    send(text)                                                # ... and as it first was
    send(text[:1] + text[501:], stamp=made["whole"].stat().st_mtime - 86_400)   # ... and dated BEFORE the first
