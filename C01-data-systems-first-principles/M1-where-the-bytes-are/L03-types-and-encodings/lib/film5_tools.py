"""DSEAI · Course 1 · Lesson 3 — Types and encodings · film5_tools.py: the measurements of section 13 of the lesson's notebook (the corrected film's,
after a claims audit of the first cut; imported by the notebook). Everything here READS the lesson's stores and writes only under the
work dir it is given. pyarrow wrote and read every byte; DuckDB answers the one-day question (lesson_tools.py: the
bytes its reads returned).
"""
import glob
import os
import statistics
import time

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

import lesson_tools as lt

PICK, FARE, PAY = "tpep_pickup_datetime", "fare_amount", "payment_type"
MIB = 1024 * 1024                      # pyarrow's default dictionary_pagesize_limit (its docs: "the default 1MB";
#                                        Arrow's source, tag apache-arrow-26.0.1: cpp/src/parquet/properties.h
#                                        l. 175-178, and column_writer.cc l. 1848-1880: past the limit the rest
#                                        of the row group is written PLAIN)
WHOLE = {"dictionary_pagesize_limit": 1 << 30}      # a dictionary that is never abandoned


def files(store):
    return sorted(glob.glob(store + "/*.parquet"))


def alone(work, arr, **kw):
    """One column written alone. -> its chunks' compressed bytes, uncompressed bytes, encodings, groups."""
    path = f"{work}/film5-one.parquet"
    pq.write_table(pa.table({"c": arr}), path, **kw)
    m = pq.ParquetFile(path).metadata
    ch = [m.row_group(g).column(0) for g in range(m.num_row_groups)]
    return {"bytes": sum(c.total_compressed_size for c in ch), "raw": sum(c.total_uncompressed_size for c in ch),
            "encodings": sorted({e for c in ch for e in c.encodings}), "groups": len(ch),
            "physical_type": m.schema.column(0).physical_type}


# ---- finding 1: the dictionary on the pickup time as text ------------------------------------------------------------
def dictionary_on_text(work, legacy, month=2):
    """March's pickup times as text, written alone: plain, with the writer's DEFAULT dictionary (abandoned once it
    holds 1 MiB of values, the rest of the row group plain), and with the dictionary kept WHOLE; no compression, Snappy,
    ZSTD. And every other month without compression."""
    out = {"months": {}}
    for k, f in enumerate(files(legacy)):
        picks = pq.read_table(f, columns=[PICK]).column(0)
        d = {"rows": len(picks), "distinct": pc.count_distinct(picks).as_py()}
        for codec in (("none", "snappy", "zstd") if k == month else ("none",)):
            d[codec] = {"plain": alone(work, picks, use_dictionary=False, compression=codec),
                        "default": alone(work, picks, compression=codec),
                        "whole": alone(work, picks, compression=codec, **WHOLE)}
        n = d["none"]
        d["default_saves"] = 1 - n["default"]["bytes"] / n["plain"]["bytes"]
        d["whole_saves"] = 1 - n["whole"]["bytes"] / n["plain"]["bytes"]
        out["months"][os.path.basename(f)[-15:-8]] = d      # "2025-03" (a figure's name holds no dot)
        if k == month:
            out["march"] = d
            # the default IS a limit of 1 MiB: the same bytes when it is stated
            stated = alone(work, picks, compression="none", dictionary_pagesize_limit=MIB)
            out["default_is_one_mebibyte"] = stated["bytes"] == n["default"]["bytes"]
            out["limit_bytes"] = MIB
            for codec in ("snappy", "zstd"):
                d[codec]["whole_over_plain"] = d[codec]["whole"]["bytes"] / d[codec]["plain"]["bytes"]
    out["whole_saves_by_month"] = {"least": min(v["whole_saves"] for v in out["months"].values()),
                                   "most": max(v["whole_saves"] for v in out["months"].values())}
    out["default_saves_by_month"] = {"least": min(v["default_saves"] for v in out["months"].values()),
                                     "most": max(v["default_saves"] for v in out["months"].values())}
    return out


# ---- finding 2: what the sort cost the fare and the payment type -----------------------------------------------------
def _runs(a):
    a = np.asarray(a)
    return int(1 + (a[1:] != a[:-1]).sum())


def _long(a, least=8):
    """The rows that sit in runs of `least` equal values or more (what a page's run-length code can use)."""
    a = np.asarray(a)
    edges = np.concatenate(([0], np.flatnonzero(a[1:] != a[:-1]) + 1, [len(a)]))
    n = np.diff(edges)
    return int(n[n >= least].sum())


def _bits(n):
    return max(1, int(np.ceil(np.log2(n))))


def survey(store):
    """The fare and the payment type of a store: bytes (footers), the dictionary pages' and the data pages' compressed
    bytes, each row group's distinct values and rows, the runs of equal values in the file's order; and where the
    month's BLANK rows are (payment type 0: the vendor recorded no passenger count, no payment type)."""
    S = {c: {"bytes": 0, "raw": 0, "dictionary_pages": 0, "data_pages": 0, "distinct": [], "group_rows": [],
             "runs": 0, "rows": 0, "rows_in_runs_of_8_or_more": 0, "dictionary_raw": 0, "encodings": set()} for c in (FARE, PAY)}
    blank = []
    for f in files(store):
        pf = pq.ParquetFile(f)
        m = pf.metadata
        names = [m.schema.column(i).path for i in range(m.num_columns)]
        for g in range(m.num_row_groups):
            t = pf.read_row_group(g, columns=[FARE, PAY])
            for c in (FARE, PAY):
                cc = m.row_group(g).column(names.index(c))
                s = S[c]
                dp = (cc.data_page_offset - cc.dictionary_page_offset) if cc.has_dictionary_page else 0
                s["bytes"] += cc.total_compressed_size
                s["raw"] += cc.total_uncompressed_size
                s["dictionary_pages"] += dp
                s["data_pages"] += cc.total_compressed_size - dp
                s["distinct"].append(pc.count_distinct(t[c]).as_py())
                # the dictionary page before compression: its distinct values, 8 bytes each (its header, some 20 bytes, left out)
                assert cc.physical_type in ("DOUBLE", "INT64") and cc.has_dictionary_page and "PLAIN_DICTIONARY" not in cc.encodings
                s["dictionary_raw"] += 8 * pc.count_distinct(t[c], mode="only_valid").as_py()
                s["group_rows"].append(len(t))
                s["encodings"] |= set(cc.encodings)
        t = pf.read(columns=[FARE, PAY, "passenger_count"])
        for c in (FARE, PAY):
            S[c]["runs"] += _runs(t[c].to_numpy())
            S[c]["rows_in_runs_of_8_or_more"] += _long(t[c].to_numpy())
            S[c]["rows"] += len(t)
        p0 = t[PAY].to_numpy() == 0
        k = int(p0.sum())
        blank.append({"file": os.path.basename(f), "rows": len(t), "blank": k,
                      "blank_in_the_last_rows": int(p0[-k:].sum()) if k else 0,
                      "passenger_count_null": int(t["passenger_count"].null_count),
                      "blank_and_null_are_the_same_rows": bool(
                          (p0 == np.asarray(t["passenger_count"].is_null())).all())})
    for c in S:
        d, r = S[c]["distinct"], S[c]["group_rows"]
        S[c]["encodings"] = sorted(S[c]["encodings"])
        S[c]["groups"] = len(d)
        S[c]["distinct_median"] = statistics.median(d)
        S[c]["distinct_mean"] = sum(d) / len(d)
        S[c]["bits_median"] = statistics.median(_bits(x) for x in d)
        # the indices alone, at each group's bit width, no runs: rows x ceil(log2(distinct)) / 8
        S[c]["index_bytes_at_bit_width"] = sum(n * _bits(x) for n, x in zip(r, d)) // 8
        # what the DATA pages hold for a row, before compression: (the chunks' uncompressed bytes - their dictionary pages) x 8 / rows
        S[c]["bits_a_row_in_data_pages"] = (S[c]["raw"] - S[c]["dictionary_raw"]) * 8 / S[c]["rows"]
    return S, blank


def blank_last(work, src):
    """The counter-test: each month sorted by pickup time AS THE LADDER'S LAST STEP DOES, but with the month's blank rows
    kept together after the others (as the vendor's file has them). ZSTD, pyarrow's defaults. -> the store's folder."""
    dst = f"{work}/film5-blank-last"
    os.makedirs(dst, exist_ok=True)
    for f in files(src):
        t = pq.read_table(f)
        key = pa.table({"b": pc.cast(pc.equal(t[PAY], 0), pa.int8()), "p": t[PICK]})
        idx = pc.sort_indices(key, [("b", "ascending"), ("p", "ascending")])
        pq.write_table(t.take(idx), os.path.join(dst, os.path.basename(f)), compression="zstd")
        del t
    return dst


def sort_cost(work, zstd_store, sorted_store):
    before, blank = survey(zstd_store)
    after, _ = survey(sorted_store)
    cf, _ = survey(blank_last(work, zstd_store))
    out = {"before": before, "after": after, "sorted_with_the_blank_rows_last": cf, "blank_rows": blank}
    out["blank_rows_total"] = sum(b["blank"] for b in blank)
    out["months_with_the_blank_rows_last"] = sum(b["blank"] == b["blank_in_the_last_rows"] > 0 for b in blank)
    for c, name in ((FARE, "fare"), (PAY, "payment")):
        b, a, k = before[c], after[c], cf[c]
        assert b["group_rows"] == a["group_rows"], "the two stores' row groups are not the same rows' places"
        grew = a["bytes"] - b["bytes"]
        out[name] = {
            "grew": grew, "grew_in_dictionary_pages": a["dictionary_pages"] - b["dictionary_pages"],
            "grew_in_data_pages": a["data_pages"] - b["data_pages"],
            "grew_uncompressed": a["raw"] - b["raw"],
            "index_bytes_at_bit_width_grew": a["index_bytes_at_bit_width"] - b["index_bytes_at_bit_width"],
            "share_of_rows_that_begin_a_run": {"before": b["runs"] / b["rows"], "after": a["runs"] / a["rows"]},
            "runs": {"before": b["runs"], "after": a["runs"], "with_the_blank_rows_last": k["runs"]},
            "distinct_median": {"before": b["distinct_median"], "after": a["distinct_median"]},
            "distinct_median_times": a["distinct_median"] / b["distinct_median"],
            "bits_median": {"before": b["bits_median"], "after": a["bits_median"]},
            "bits_a_row_in_data_pages": {"before": b["bits_a_row_in_data_pages"], "after": a["bits_a_row_in_data_pages"]},
            "share_of_rows_in_runs_of_8_or_more": {"before": b["rows_in_runs_of_8_or_more"] / b["rows"], "after": a["rows_in_runs_of_8_or_more"] / a["rows"],
                                                   "with_the_blank_rows_last": k["rows_in_runs_of_8_or_more"] / k["rows"]},
            "share_of_rows_that_continue_a_run": {"before": 1 - b["runs"] / b["rows"], "after": 1 - a["runs"] / a["rows"]},
            "groups": b["groups"],
            "groups_with_more_distinct": sum(y > x for x, y in zip(b["distinct"], a["distinct"])),
            "groups_with_fewer_distinct": sum(y < x for x, y in zip(b["distinct"], a["distinct"])),
            "with_the_blank_rows_last": k["bytes"],
            "share_of_growth_gone_with_the_blank_rows_last": 1 - (k["bytes"] - b["bytes"]) / grew}
    return out


# ---- the boards ------------------------------------------------------------------------------------------------------
def plain_pickup(work, legacy):
    """The year's pickup column written PLAIN (no dictionary, no compression), as text and as timestamps: the bytes
    of its pages. Text: a 4-byte length and 19 characters a value; a timestamp: 8 bytes a value."""
    tot = {"text": 0, "timestamp": 0, "rows": 0}
    for f in files(legacy):
        picks = pq.read_table(f, columns=[PICK]).column(0)
        tot["text"] += alone(work, picks, use_dictionary=False, compression="none")["raw"]
        ts = pc.strptime(picks, format="%Y-%m-%d %H:%M:%S", unit="us")
        tot["timestamp"] += alone(work, ts, use_dictionary=False, compression="none")["raw"]
        tot["rows"] += len(picks)
    tot["text_bytes_a_value"] = tot["text"] / tot["rows"]
    tot["timestamp_bytes_a_value"] = tot["timestamp"] / tot["rows"]
    return tot


def pickup_pages(store):
    """The pickup column's chunks in a store: how many carry a dictionary page, how many also PLAIN data pages."""
    n = d = both = 0
    for f in files(store):
        m = pq.ParquetFile(f).metadata
        ci = [m.schema.column(i).path for i in range(m.num_columns)].index(PICK)
        for g in range(m.num_row_groups):
            c = m.row_group(g).column(ci)
            n += 1
            d += bool(c.has_dictionary_page)
            both += bool(c.has_dictionary_page) and "PLAIN" in c.encodings and "RLE_DICTIONARY" in c.encodings
    return {"chunks": n, "with_a_dictionary_page": d, "dictionary_then_plain": both}


def narrow_plain(work, pay):
    """The payment type written PLAIN, no compression: as int64 and as int8 (Parquet has no 1-byte integer: INT32)."""
    w64 = alone(work, pay, use_dictionary=False, compression="none")
    w8 = alone(work, pc.cast(pay, pa.int8()), use_dictionary=False, compression="none")
    return {"int64": w64, "int8": w8, "rows": len(pay),
            "int64_bytes_a_value": w64["raw"] / len(pay), "int8_bytes_a_value": w8["raw"] / len(pay)}


def duck_threads(sql, threads):
    return [lt.PY, "-c", "import duckdb; duckdb.sql(\"SET enable_progress_bar = false\"); "
            f"duckdb.sql('SET threads = {threads}'); print(duckdb.sql({sql!r}).fetchall())"]


def by_threads(day_sql, year_sql, counts=(1, 4, 8, 16), runs=5):
    out = {}
    for th in counts:
        got = sorted(lt.bytes_read(duck_threads(day_sql, th)) for _ in range(runs))
        year = lt.bytes_read(duck_threads(year_sql, th))
        out[str(th)] = {"day": lt.spread(got), "day_runs": got, "year": year, "day_over_year": lt.spread(got)["median"] / year}
    return out


def timed(con_sql, runs=10):
    import duckdb
    got = []
    for _ in range(runs):
        con = duckdb.connect()
        t0 = time.perf_counter()
        con.sql(con_sql).fetchall()
        got.append(time.perf_counter() - t0)
    return lt.spread(sorted(got))


def delta_order(work, legacy, month=2, seed=0):
    """March's pickup times as timestamps written alone, plain and as deltas: sorted, in the file's order, and in a
    random order (seeded)."""
    picks = pq.read_table(files(legacy)[month], columns=[PICK]).column(0)
    mar = pc.strptime(picks, format="%Y-%m-%d %H:%M:%S", unit="us").combine_chunks()
    orders = {"sorted": pc.take(mar, pc.sort_indices(mar)), "file_order": mar,
              "random": pc.take(mar, pa.array(np.random.default_rng(seed).permutation(len(mar))))}
    out = {}
    for name, arr in orders.items():
        out[name] = {}
        for codec in ("none", "zstd"):
            p = alone(work, arr, use_dictionary=False, compression=codec)["bytes"]
            d = alone(work, arr, use_dictionary=False, compression=codec,
                      column_encoding="DELTA_BINARY_PACKED")["bytes"]
            out[name][codec] = {"plain": p, "delta": d, "delta_saves": 1 - d / p}
    return out


def groups_per_day(store):
    """A store's row groups against calendar days, from the footers' pickup ranges."""
    days, ng, span, second = set(), 0, 0, 0
    for f in files(store):
        m = pq.ParquetFile(f).metadata
        ci = [m.schema.column(i).path for i in range(m.num_columns)].index(PICK)
        seen = set()
        for g in range(m.num_row_groups):
            st = m.row_group(g).column(ci).statistics
            a, b = str(st.min)[:10], str(st.max)[:10]
            ng += 1
            span += a != b
            second += a in seen
            seen.add(a)
            days.add(a)
    return {"files": len(files(store)), "groups": ng, "days": len(days), "groups_spanning_two_days": span,
            "second_group_of_a_day_in_one_file": second}


def order_in_days(store, blank_first_key):
    """Breaks of the order (pickup day, [rows with a blank passenger count apart,] vendor, payment type) over a store,
    in the files' order."""
    breaks = rows = 0
    for f in files(store):
        t = pq.read_table(f, columns=[PICK, "VendorID", PAY, "passenger_count"])
        day = pc.cast(pc.cast(t[PICK], pa.date32(), safe=False), pa.int32()).to_numpy()
        keys = [day.astype(np.int64)]
        if blank_first_key:
            keys.append(np.asarray(t["passenger_count"].is_null()).astype(np.int64))
        keys += [t["VendorID"].to_numpy().astype(np.int64), t[PAY].to_numpy().astype(np.int64)]
        lower = np.zeros(len(day) - 1, bool)
        equal = np.ones(len(day) - 1, bool)
        for k in keys:
            lower |= equal & (k[1:] < k[:-1])
            equal &= k[1:] == k[:-1]
        breaks += int(lower.sum())
        rows += len(day)
    return {"rows": rows, "breaks": breaks}
