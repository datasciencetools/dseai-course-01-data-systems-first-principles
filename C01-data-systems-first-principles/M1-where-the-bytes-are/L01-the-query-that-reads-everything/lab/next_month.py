# DSEAI · Course 1 · Lesson 1 — The query that reads everything · lab/next_month.py, the seeded generator
"""Writes the vendor files the lab's tests use, the same bytes for every learner on the same slice:

    python next_month.py VENDOR_DIR OUT_DIR

  <month + 1>.csv            150,000 trips of the slice's LAST month, moved one month later, the 20 columns, whole: the
                             vendor's next file as expected (the tests put it beside the slice, so that a store always
                             holds two months or more, and re-send it changed)
  drifted/<month + 2>.csv    the same trips moved two months later, with a 21st column `new_fee` (= fare_amount x 0.05,
                             rounded to cents): a file whose schema drifted
  broken/<month + 2>.csv     the same trips moved two months later, the 20 columns, whole, but ONE line's `fare_amount`
                             is the text "n/a" (line 40,000 of the trips, past where an engine samples a file to guess
                             its types): a line that does not parse
  arriving/<month + 2>.csv   the same trips moved two months later, the 20 columns, CUT OFF mid-line after 1,000,000
                             bytes: a file the vendor is still writing (it ends without a newline)

The three bad files are each the month AFTER the whole one, under the same name, so nothing about a file's NAME can
stand in for reading it. main() returns the four paths in that order. No randomness is needed: the rows are the first 150,000 of the last month's
file, in file order.
"""
import glob
import os
import sys

import duckdb

ROWS, CUT, BROKEN_LINE, FARE = 150_000, 1_000_000, 40_000, 10    # FARE: fare_amount's place among the 20 columns


def month_after(ym, k):
    y, m = int(ym[:4]), int(ym[5:7]) + k
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return f"{y:04d}-{m:02d}"


def main(vendor, out):
    last = sorted(glob.glob(os.path.join(vendor, "yellow_tripdata_*.csv")))[-1]
    ym = os.path.basename(last)[16:23]
    os.makedirs(out, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET preserve_insertion_order = true; SET threads = 1")
    src = f"(SELECT * FROM read_csv('{last}') LIMIT {ROWS})"
    shift = ("* REPLACE (tpep_pickup_datetime + INTERVAL {k} MONTH AS tpep_pickup_datetime, "
             "tpep_dropoff_datetime + INTERVAL {k} MONTH AS tpep_dropoff_datetime)")
    def name(k, sub=""):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
        return os.path.join(out, sub, f"yellow_tripdata_{month_after(ym, k)}.csv")
    whole, drifted, broken, arriving = name(1), name(2, "drifted"), name(2, "broken"), name(2, "arriving")
    con.execute(f"COPY (SELECT {shift.format(k=1)} FROM {src}) TO '{whole}' (FORMAT csv, HEADER)")
    con.execute(f"COPY (SELECT {shift.format(k=2)}, round(fare_amount * 0.05, 2) AS new_fee FROM {src}) "
                f"TO '{drifted}' (FORMAT csv, HEADER)")
    con.execute(f"COPY (SELECT {shift.format(k=2)} FROM {src}) TO '{broken}.whole' (FORMAT csv, HEADER)")
    with open(broken + ".whole") as f:
        lines = f.read().split("\n")
    fields = lines[BROKEN_LINE].split(",")      # lines[0] is the header: this is the 40,000th trip
    assert len(fields) == 20 and float(fields[FARE]) == float(fields[FARE]), fields
    fields[FARE] = "n/a"
    lines[BROKEN_LINE] = ",".join(fields)
    with open(broken, "w") as f:
        f.write("\n".join(lines))
    os.remove(broken + ".whole")
    con.execute(f"COPY (SELECT {shift.format(k=2)} FROM {src}) TO '{arriving}.whole' (FORMAT csv, HEADER)")
    with open(arriving + ".whole", "rb") as f:
        data = f.read(CUT)
    if data.endswith(b"\n"):
        data = data[:-1]
    with open(arriving, "wb") as f:
        f.write(data)
    os.remove(arriving + ".whole")
    return whole, drifted, broken, arriving


if __name__ == "__main__":
    print(*main(sys.argv[1], sys.argv[2]), sep="\n")
