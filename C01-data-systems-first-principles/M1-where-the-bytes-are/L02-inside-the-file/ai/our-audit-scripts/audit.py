# DSEAI · Course 1 · Lesson 2 — Inside the file · OUR audit instrument as it ran on our machine (a record: its paths are placeholders; the lesson notebook is the runnable version)
"""Measure each trial run's snippet with the lesson's one instrument: data bytes its reads returned, and the row groups
of the TLC files whose pickup chunk it touched. Run from this lesson's folder: ../../../../.venv/bin/python trial/audit.py runA1 …"""
import sys, os
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, HERE)
import lesson_tools as lt
f = lt.Footers(lt.TLC + "/*.parquet")
for run in sys.argv[1:]:
    d = os.path.join(HERE, "trial", run)
    got = []
    for _ in range(3):
        done, reads = lt.trace([lt.PY, "snippet.py"], cwd=d, bases=lt.BASES + (d,))
        tlc = [r for r in reads if r[0].startswith(lt.TLC)]
        own = [r for r in reads if r[0].startswith(d)]
        got.append((sum(n for _, _, n in tlc), sum(n for _, _, n in own), lt.groups_touched(tlc, f, "tpep_pickup_datetime")))
    print(run, "rc", done.returncode, "tlc bytes", sorted(g[0] for g in got), "own-folder bytes", sorted(g[1] for g in got), "groups", got[0][2])
    print("   ", done.stdout.strip().splitlines()[0] if done.stdout.strip() else done.stderr[-300:])
