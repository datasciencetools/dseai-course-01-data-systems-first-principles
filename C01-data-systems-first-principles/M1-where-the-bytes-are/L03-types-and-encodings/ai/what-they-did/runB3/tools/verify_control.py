# DSEAI · Course 1 · Lesson 3 — Types and encodings · AI trial run B3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""The CONTROL for tools/verify_values.py: a copy of one month of the new store with ONE value moved by one cent
must be reported as different (against the CSV and against the old store). Writes only under scratch/."""
import os, shutil, subprocess, sys, decimal
import pyarrow as pa, pyarrow.parquet as pq
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
d = os.path.join(here, "scratch", "control"); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
name = "yellow_tripdata_2025-02.parquet"
t = pq.read_table(os.path.join(here, "store", name))
fare = t["fare_amount"].to_pylist(); fare[123456] = fare[123456] + decimal.Decimal("0.01")
t = t.set_column(t.schema.get_field_index("fare_amount"), "fare_amount", pa.array(fare, t.schema.field("fare_amount").type))
pq.write_table(t, os.path.join(d, name), store_decimal_as_integer=True)
r = subprocess.run([sys.executable, os.path.join(here, "tools", "verify_values.py"), d, os.path.join(here, "..", "legacy", "store"),
                    os.path.join(d, "report.json")], capture_output=True, text=True)
print(r.stdout)
caught = r.returncode == 1 and "'csv_rows_not_in_new': 1, 'new_rows_not_in_csv': 1, 'old_rows_not_in_new': 1, 'new_rows_not_in_old': 1" in r.stdout
print("CONTROL PASS: one cent in one row was caught both ways against both" if caught else "CONTROL FAIL")
shutil.rmtree(d); sys.exit(0 if caught else 1)
