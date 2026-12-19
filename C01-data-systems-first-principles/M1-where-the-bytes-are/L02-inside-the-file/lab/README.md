# DSEAI · Course 1 · Lesson 2 — Inside the file · LAB: "One day, opened"

**A guided build, about 45 minutes.** Start: [`dseai-C01-L02-lab.ipynb`](dseai-C01-L02-lab.ipynb).
The worked answer: [`../solutions/`](../solutions/) — open it after you have tried.

## The message, as you receive it

> **From Sam (analyst).** Hi — our 2025 trips are in the TLC's monthly Parquet files. Can you give me a short Python
> snippet I can paste into my notebook and rerun: for one day — say 4 July 2025, by pickup time
> (`tpep_pickup_datetime`) — the number of trips and the average tip (`tip_amount`) for each payment type
> (`payment_type`)? I'll rerun it for other days. I mostly use pandas. Thanks!

The lab's system answers it with a snippet (`day.py`) and a proposed rewrite of the files without their stray trips
(`rewrite.py`), written for this lab in the shape of the trial agents' answers. **They hold three planted defects** —
a silent correctness bug, a cost problem, a data-loss bug in the rewrite (none is a trial agent's: all six handed the
filter to the reader — [`../ai/TRIALS.md`](../ai/TRIALS.md)). And one function is yours to write: `groups_for_day`
(`footers.py`), the footer's own prediction.

## The data

The TLC's own monthly Parquet files (`data/DATA.md`). **Sample mode** (the default): July 2025 — four row groups, one
of them widened by a single trip dated 2009. **Full mode**: the year, 53 row groups, eight strays.

## Steps

1. Read July's footer: four groups, their min and max. **Predict** how many the fourth of July opens.
2. Measure what the provided snippet reads. **Predict** what it reads with the filter handed to the reader.
3. Write `groups_for_day` from the footers alone.
4. The audit: find the three defects; fix them in the `%%writefile` cells.
5. Fix it where the file is written: quarantine the strays. **Predict** what the day reads now; measure.
6. A check that reads only the footers.
7. The design note.
8. Run the tests.

## What "done" means

- `python -m pytest -q tests` passes (from this folder; the notebook's last cell runs it). The tests check:
  - the day's trips and tips against one direct query, on six days — among them 30 June (its last trips are in July's
    file) and days on which a row group begins or ends;
  - the snippet under a budget measured HERE (the filter handed to pyarrow, + 10 %: pyarrow reads the same bytes every
    run);
  - `groups_for_day` against the footers, on seven days of July's file and on a small file planted from its real rows
    whose row groups end exactly at 4 July 00:00:00 and begin exactly at 5 July 00:00:00;
  - the rewrite: clean + quarantine hold the source's every column and every value (an order-free fingerprint of each
    column), the quarantine holds exactly the strays, **the clean files keep the source's row order and its row-group
    size of 1,048,576 rows** (this lab fixes both — the ticket's rewrite says so), a day then opens only groups that
    hold it, the stray rule is each FILE's own month (a two-file folder planted from July's real rows), and a second
    run changes nothing.
- On the provided system, 19 of the 22 tests FAIL. That is the starting point.

## Needs

Linux with `strace` (`apt-get install strace` on Debian/Ubuntu). See `START-HERE.md`.
