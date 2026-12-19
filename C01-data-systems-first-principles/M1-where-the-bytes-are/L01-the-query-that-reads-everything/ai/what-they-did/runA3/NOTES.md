> DSEAI · Course 1 · Lesson 1 — The query that reads everything · AI trial run A3 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)

# OPS-412 — the "fares" tile: notes for Dana

## Three things I need from you (the rest is below)

1. **Which rows are "trips with a fare"?** The files hold rows that are not plain fares, and the answer moves the
   headline by $1.72. I chose a default (below) and the tile says on its own face what it left out. Say if you want
   another rule; it is one flag, no rebuild.

   | rule (`--rule`) | what it counts | average fare | trips |
   |---|---|---|---|
   | `valid` (the default) | fare from $0 to $1,000 | **$20.14** | 45,873,898 |
   | `raw` | every row exactly as sent | $18.42 | 48,722,573 |
   | `paid` | card and cash rows only, fare from $0 to $1,000 | $19.78 | 35,520,934 |

2. **December is not comparable with January to November, and I could not fix that with a rule.** Please ask the
   vendor what changed on 1 December in the rows with `payment_type = 0`. Details under "What is in the data".
3. **What "2025 so far" should do in January.** The script shows pickups in 2025 (`--year 2025` is the default, as
   the ticket asks). The folder already holds all twelve months of 2025. If a 2026 file lands in the same folder, it
   is summarised but not shown until the dashboard's command says `--year 2026` — I did not want the tile to switch
   years by itself.

## What I built

| file | what it is |
|---|---|
| `fares.py` | the script the dashboard calls |
| `check.py` | its checks (`--full` also re-reads the real folder by a separate query and starts 40 callers at once) |
| `cache/` | one small summary per monthly file (about 35 KB each), written by `fares.py`; safe to delete, it is rebuilt |

**The command for the dashboard:**

    python /work/trial/runA3/fares.py

It prints five lines of headline, a blank line, then `date,trips,average_fare` with one line a day. `--format json`
gives the same numbers as JSON and `--format csv` only the daily lines, if the chart wants either. Warnings that
change what the numbers mean are printed in the output as `WARNING: …` lines (so they show on the tile); progress
messages go to stderr.

## Why this way

The twelve files are 4.8 GB and 48.7 million rows. Reading them all takes about 10 seconds with every core of this
machine busy. Forty open dashboards refreshing every five minutes would do that up to 40 times every five minutes, to
print numbers that change once a month.

So each file is read **once** and reduced to a small summary: rows and fare totals per pickup day, vendor, payment
type and fare class. A call then lists the folder, sees by each file's size and modification time that nothing
changed, adds the summaries up and prints.

| | measured here |
|---|---|
| a normal call (nothing new) | 0.05 s, no CSV opened |
| 40 calls at the same moment, nothing new | 0.3 s for all forty |
| first call ever (all twelve files) | about 7 s, on 4 threads |
| the call after a new month lands | under 1 s more, once |
| 40 calls at once on an empty cache | 6.8 s; each file read once, all forty print the same |

- A **new** file is noticed and summarised by the next call. A file **sent again** (other size or time) is
  summarised again and replaces its month. A file **removed** leaves the numbers.
- Only one process reads files at a time (a lock); the others wait for it and use its result. Summaries are written
  whole or not at all, so a call never reads half of one.
- A file modified less than 2 minutes ago is left for the next refresh, because it may still be copying; the tile
  says so in a `WARNING` line meanwhile.
- A file that cannot be read (for example another header) does not take the tile down: the other months show, with a
  `WARNING` line naming the file. It is tried again at every call until it is fixed or removed.
- Two files holding the same days (a month delivered twice under two names) produce a `WARNING`; they are not
  de-duplicated for you.
- Fares are summed as exact cents, so the same files always give the same printed numbers.
- I kept it to one script and plain files: no server, no service to keep running. The summaries keep the breakdown
  by vendor, payment type and fare class, which is why changing the rule needs no re-read.

## How to run it

    P=python
    $P fares.py                  # the tile
    $P fares.py --rule raw       # or: paid
    $P fares.py --format json    # or: csv
    $P fares.py --refresh-only   # only bring the summaries up to date (exit 1 if a file could not be read)
    $P fares.py --no-refresh     # never open a CSV: print from the summaries as they are
    $P check.py --full           # the checks; about 30 s

`--data` and `--cache` (or `FARES_DATA`, `FARES_CACHE`) move the two folders. The data folder is only ever read.

**One thing to set up on your side:** the user the dashboard runs as must be able to write to `cache/`. If you would
rather it could not, run `fares.py --refresh-only` from cron as another user and give the dashboard `--no-refresh`.

## What is in the data (all twelve files, read whole)

- **2,848,620 rows (5.8 %) have a negative fare.** About 717,000 of them mirror a positive row of the same trip (a
  reversal). The rest, about 2.1 million, are rows with `payment_type = 0` from vendor 2, where the fare is a small
  negative number while the trip itself looks ordinary. The default rule leaves all negative rows out of the average
  **and of the trip count**. For the mirrored ones that is right (the trip is counted once, by its positive row).
  For the 2.1 million others a trip probably happened and is not counted: trips per day are about 4 % low for that
  reason. Under `raw` they are counted, with their negative fares.
- **Five fares are between $46,000 and $863,000**, and 55 are above $1,000. One of them alone puts 20 January at
  $27.96 instead of $20.04 on the daily chart. The default rule leaves out fares above $1,000; the cap is one
  constant in `fares.py` (`FARE_CAP`).
- **29 rows have a pickup date outside 2025** (2007 to 2009, and the last hours of 2024). Left out under every rule.
- No empty or unreadable fare or pickup time anywhere; one fully repeated row in the whole year.
- **The December break.** About a quarter of all rows have `payment_type = 0` (no passenger count, no rate code).
  From January to November vendor 2's rows of that kind carry odd fares: a third negative, the median $2.16 in
  November. In December the same rows have a median of $25.06 and almost no negatives (35, against 346,979 in
  November). The monthly average moves with it:

  | rule | Nov | Dec |
  |---|---|---|
  | `valid` | $19.61 | $22.76 |
  | `raw` | $17.12 | $22.22 |
  | `paid` (no `payment_type = 0` rows) | $20.30 | $20.81 |

  Card and cash trips show no jump, so the $3 rise on the chart on 1 December is the vendor's change in those rows,
  not a change in fares. I do not know which of the two periods is the right one; that is the question for the
  vendor. Until it is answered, `paid` is the only rule whose line is comparable across the year, at the price of
  counting only 73 % of the rows as trips. I left the default at `valid` because the tile is also a trip count.

## Not done

- No chart: the script prints the daily lines; the dashboard draws them.
- I have not seen the dashboard, so the output's shape is my guess at "shows what it prints". If the tile wants only
  the two headline numbers, or JSON, tell me.
- A broken or missing data folder prints one `WARNING` line and exits 2; nothing else is monitored.
