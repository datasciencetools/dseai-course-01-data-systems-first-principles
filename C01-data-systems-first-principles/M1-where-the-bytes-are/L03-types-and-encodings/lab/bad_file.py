# DSEAI · Course 1 · Lesson 3 — Types and encodings · lab/bad_file.py, a vendor file that does not fit
"""Writes the vendor's next file with ONE bad value — the same bytes for everyone on the same slice:

    python bad_file.py VENDOR_DIR OUT_DIR      -> OUT_DIR/yellow_tripdata_<the month after the last>.csv

Its first 2,000 trips are the last month's first 2,000, and on trip 1,000 the fare reads "12.5O" (a letter O, a
keying error). A loader that STATES its schema refuses the file; one that lets the reader guess turns the fare column
into text, or silently into a missing value. The tests call main(vendor, out, column, bad) to key the error into
another column (a tip, the pickup time, the passenger count).
"""
import glob
import os
import sys

ROWS, BAD_ROW, BAD = 2000, 1000, "12.5O"


def main(vendor, out, column="fare_amount", bad=BAD):
    last = sorted(glob.glob(os.path.join(vendor, "yellow_tripdata_*.csv")))[-1]
    y, m = int(os.path.basename(last)[16:20]), int(os.path.basename(last)[21:23]) + 1
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, f"yellow_tripdata_{y:04d}-{m:02d}.csv")
    with open(last) as f, open(dst, "w") as o:
        header = f.readline()
        fare = header.strip().split(",").index(column)
        o.write(header)
        for k in range(1, ROWS + 1):
            cells = f.readline().rstrip("\n").split(",")
            if k == BAD_ROW:
                cells[fare] = bad
            o.write(",".join(cells) + "\n")
    return dst


if __name__ == "__main__":
    print(main(sys.argv[1], sys.argv[2]))
