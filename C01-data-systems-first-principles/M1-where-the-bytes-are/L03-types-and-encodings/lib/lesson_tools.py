"""DSEAI · Course 1 · Lesson 3 — Types and encodings · lesson_tools.py, the notebook's instrument (the film's, paths made portable).
Its folders (the data, the legacy store, the trial runs' stores) are set by the notebook's CONFIG cell.

ONE quantity: the bytes a command's `read` / `pread64` calls RETURNED on data files (strace
-f -y), each read with its file and, for pread64, its OFFSET. The interpreter's and the
libraries' own files, and code and notes (.py .pyc .md .sh), are not counted. It is the
instrument of lesson 1's audit, with each read's offset, in one place.
"""
import glob
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # the lesson's folder (this file is in its lib/)
LIB = Path(__file__).resolve().parent        # lib/: the lesson's own modules
PY = sys.executable
# --- DSEAI: where things are. Set by the notebook's CONFIG cell (environment variables); nothing else to edit. ---
MODE = os.environ.get("DSEAI_MODE", "sample")          # "sample": July 2025 only · "full": the year 2025, as the film
if MODE not in ("sample", "full"):
    raise SystemExit(f"DSEAI_MODE must be 'sample' or 'full', not {MODE!r}")
REPO = HERE.parents[2]
DATA = Path(os.environ.get("DSEAI_DATA", REPO / "data" / "tlc")).resolve()
ROOT_DATA = DATA / "sample" if MODE == "sample" else DATA
WORK = Path(os.environ.get("DSEAI_WORK", HERE / "work" / MODE)).resolve()   # what this notebook builds; deletable
CSV = str(ROOT_DATA / "yellow-2025-csv")
TLC = str(ROOT_DATA / "yellow-2025")
TRIAL = str(WORK / "trial")          # the AI trial runs (ai/what-they-did/), re-built here on YOUR data
LEGACY = str(WORK / "trial/legacy/store")             # the store the ticket is about (re-built by its own loader)
BASES = (CSV, TLC, TRIAL, str(WORK))
MARCH = 2 if MODE == "full" else 0          # the file the March cells read (July's, in sample mode)
DAY = "2025-03-14" if MODE == "full" else "2025-07-14"        # the one-day question's day
DAY_AFTER = "2025-03-15" if MODE == "full" else "2025-07-15"
BUILD_STEPS = [("legacy", [["-c", "import os; os.makedirs('store', exist_ok=True)"], ["load.py"]]),
               ("runA1", [["load.py"]]), ("runA2", [["load.py", "--all"]]), ("runA3", [["load.py"]]),
               ("runB1", [["load.py"]]), ("runB2", [["load.py"]]), ("runB3", [["load.py"]])]
STAGE_EXTRA = []
AFTER_PREPARE = []


def _stage_legacy():
    _stage_run(HERE / "ai" / "starting-point" / "legacy", Path(TRIAL) / "legacy")


PRE_BUILD = [_stage_legacy]
NOT_DATA = (".py", ".pyc", ".md", ".sh")

_FULL_P = re.compile(r"^(\d+)\s+pread64\(\d+<([^>]*)>,.*, (\d+), (\d+)\)\s+=\s+(\d+)\s*$")
_FULL_R = re.compile(r"^(\d+)\s+read\(\d+<([^>]*)>,.*\)\s+=\s+(\d+)\s*$")
_OPEN_P = re.compile(r"^(\d+)\s+pread64\(\d+<([^>]*)>,.*, (\d+), (\d+) <unfinished \.\.\.>\s*$")
_OPEN_ANY = re.compile(r"^(\d+)\s+(read|pread64)\(\d+<([^>]*)>.*<unfinished \.\.\.>\s*$")
_DONE = re.compile(r"^(\d+)\s+<\.\.\. (read|pread64) resumed>(.*)\)\s+=\s+(\d+)\s*$")


def trace(cmd, cwd=None, bases=BASES):
    """Run cmd under strace. -> (the finished process, [(path, offset or None, bytes), ...])
    for every read on a data file under `bases`. A call that another thread's line cut in two
    ("unfinished" ... "resumed") is put together by its thread id."""
    reads, waiting = [], {}
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        done = run_child(["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64", "-o", f.name] + list(cmd),
                              cwd=cwd, capture_output=True, text=True)
        for line in open(f.name, errors="replace"):
            m = _FULL_P.match(line)
            if m:
                path, off, n = m.group(2), int(m.group(4)), int(m.group(5))
            else:
                m = _FULL_R.match(line)
                if m:
                    path, off, n = m.group(2), None, int(m.group(3))
                else:
                    o = _OPEN_P.match(line)
                    if o:
                        waiting[o.group(1)] = (o.group(2), int(o.group(4))); continue
                    o = _OPEN_ANY.match(line)
                    if o:
                        waiting[o.group(1)] = (o.group(3), None if o.group(2) == "read" else "later"); continue
                    d = _DONE.match(line)
                    if not d or d.group(1) not in waiting:
                        continue
                    path, off = waiting.pop(d.group(1)); n = int(d.group(4))
                    if off == "later":
                        off = int(re.search(r", (\d+), (\d+)$", d.group(3)).group(2))
            if path.startswith(tuple(bases)) and not path.endswith(NOT_DATA):
                reads.append((path, off, n))
    return done, reads


def bytes_read(cmd, cwd=None):
    """The data bytes a command's reads returned."""
    return sum(n for _, _, n in trace(cmd, cwd)[1])


def unique_bytes(reads):
    """Of the positioned reads: the bytes of the files they cover, each counted once."""
    spans = {}
    for path, off, n in reads:
        if off is not None:
            spans.setdefault(path, []).append((off, off + n))
    total = 0
    for runs in spans.values():
        runs.sort(); end = -1
        for a, b in runs:
            if b > end:
                total += b - max(a, end); end = b
    return total


def seconds(cmd, cwd=None, runs=3):
    """The best of `runs`, without strace, warm cache."""
    best = 9e9
    for _ in range(runs):
        t0 = time.perf_counter(); run_child(cmd, cwd=cwd, capture_output=True); best = min(best, time.perf_counter() - t0)
    return best


def duck(sql):
    """The command that asks DuckDB one question in a fresh process."""
    mem = os.environ.get("DSEAI_DUCKDB_MEMORY")
    pre = f"duckdb.sql(\"SET memory_limit = '{mem}'\"); " if mem else ""
    return [PY, "-c", f"import duckdb; {pre}duckdb.sql(\"SET enable_progress_bar = false\"); print(duckdb.sql({sql!r}).fetchall())"]


def answer(done):
    """What a duck() command printed."""
    return done.stdout.strip()


def ten(cmd, cwd=None, runs=10):
    """bytes_read, `runs` times, sorted: least ... most."""
    return sorted(bytes_read(cmd, cwd) for _ in range(runs))


def spread(got):
    return {"least": got[0], "median": got[len(got) // 2], "most": got[-1]}


class Footers:
    """What the footers of a set of Parquet files say: each column's chunks (compressed bytes, and where each lies), the
    footers' own bytes, the columns' order."""

    def __init__(self, pattern):
        import pyarrow.parquet as pq
        self.files = sorted(glob.glob(pattern))
        self.size = sum(os.path.getsize(f) for f in self.files)
        self.col, self.ranges, self.groups, self.footer_bytes = {}, {}, 0, 0
        self.names = None
        for f in self.files:
            meta = pq.ParquetFile(f).metadata
            self.names = [meta.schema.column(i).path for i in range(meta.num_columns)]
            rs = []
            for g in range(meta.num_row_groups):
                self.groups += 1
                for c in range(meta.num_columns):
                    cc = meta.row_group(g).column(c)
                    start = cc.data_page_offset
                    if cc.has_dictionary_page and cc.dictionary_page_offset:
                        start = min(start, cc.dictionary_page_offset)
                    rs.append((start, start + cc.total_compressed_size, cc.path_in_schema, g))
                    self.col[cc.path_in_schema] = self.col.get(cc.path_in_schema, 0) + cc.total_compressed_size
            size = os.path.getsize(f)
            with open(f, "rb") as fh:
                fh.seek(-8, 2); length = struct.unpack("<I", fh.read(4))[0] + 8
            self.footer_bytes += length
            rs.append((size - length, size, "FOOTER", -1)); rs.sort()
            self.ranges[f] = rs
        self.chunk_bytes = sum(self.col.values())

    def floor(self, columns):
        """The least a question over every row can read: its columns' chunks + the footers."""
        return sum(self.col[c] for c in columns) + self.footer_bytes

    def attribute(self, reads, named):
        """Lay each positioned read over the chunks' byte ranges: bytes of the NAMED columns, of the footers, of each
        column the query does NOT name, elsewhere; and, for the unnamed columns lying BETWEEN the named ones, in how
        many row groups their chunks were read whole (98 % or more), in part, not at all."""
        by, per, total = {}, {}, 0
        for path, off, n in reads:
            if path not in self.ranges or off is None:
                continue
            total += n; a, b = off, off + n; covered = 0
            for s, e, label, g in self.ranges[path]:
                if e <= a:
                    continue
                if s >= b:
                    break
                k = min(e, b) - max(s, a)
                if k > 0:
                    by[label] = by.get(label, 0) + k; covered += k
                    if label != "FOOTER" and label not in named:
                        per[(path, g, label)] = per.get((path, g, label), 0) + k
            by["(elsewhere)"] = by.get("(elsewhere)", 0) + n - covered
        idx = [self.names.index(c) for c in named]; lo, hi = min(idx), max(idx)
        between = [c for i, c in enumerate(self.names) if lo < i < hi and c not in named]
        unnamed = {k: v for k, v in by.items() if k not in named and k not in ("FOOTER", "(elsewhere)")}
        whole = part = none = 0
        for path in self.files:
            held, got = {}, {}
            for s, e, label, g in self.ranges[path]:
                if label in between:
                    held[g] = held.get(g, 0) + e - s
            for (p, g, label), k in per.items():
                if p == path and label in between:
                    got[g] = got.get(g, 0) + k
            for g, size in held.items():
                r = got.get(g, 0)
                if r == 0:
                    none += 1
                elif r >= 0.98 * size:
                    whole += 1
                else:
                    part += 1
        own = sum(by.get(c, 0) for c in named)
        between_held = sum(self.col[c] for c in between)
        between_read = sum(by.get(c, 0) for c in between)
        return {"read": total, "named": own, "named_copies": own / sum(self.col[c] for c in named),
                "footers": by.get("FOOTER", 0), "elsewhere": by.get("(elsewhere)", 0),
                "unnamed": sum(unnamed.values()), "unnamed_columns": len(unnamed),
                "between_columns": len(between), "between_held": between_held, "between_read": between_read,
                "between_share": between_read / between_held if between_held else 0.0,
                "groups_whole": whole, "groups_part": part, "groups_none": none}


# ---------------------------------------------------------------------------------------------------------------
# DSEAI: prepare() — added for the course repository (not in the film's instrument). It gets what the film's
# notebook found ready on our machine: the TLC files (data/get_data.py, sizes and SHA-256 checked), the CSV export,
# and — in a lesson whose BUILD_STEPS name any — the AI trial runs' systems, re-built from the agents' own code
# (ai/what-they-did/) on YOUR data.
# ---------------------------------------------------------------------------------------------------------------
_PLACEHOLDERS = ("/data/tlc/", "/work/trial")


def _need_strace():
    import shutil as _sh
    if _sh.which("strace") is None:
        raise SystemExit("This notebook measures bytes with strace (Linux). Install it (Debian/Ubuntu: "
                         "`apt-get install -y strace`), or use a Linux machine, container or VM. See START-HERE.md.")


def _stage_run(src, dst):
    """Copy one trial run's files, mapping the trial machine's paths (written /data/tlc/ and /work/trial in the
    repository) to this machine's."""
    import shutil as _sh
    _sh.rmtree(dst, ignore_errors=True)
    for path in Path(src).rglob("*"):
        if path.is_dir():
            continue
        out = Path(dst) / path.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix in (".py", ".md", ".sh", ".txt", ".json", ".csv", ".out"):
            text = path.read_text()
            text = text.replace("/data/tlc/", str(ROOT_DATA) + "/").replace("/work/trial", TRIAL)
            out.write_text(text)
        else:
            _sh.copyfile(path, out)


# Every child process of this instrument is waited on through run_child(): a time limit and ONE retry. (One of the AI
# trial runs' own scripts was seen to hang at its exit, about 3 runs in 100: without a limit the notebook waits for
# ever.) A retry is always printed - a child that hung never changes a figure silently: a time measured around it
# holds the wait, and the line above it says so.
CHILD_TIMEOUT = float(os.environ.get("DSEAI_CHILD_TIMEOUT", 1800 if MODE == "sample" else 21600))   # seconds


def run_child(cmd, cwd=None, capture_output=False, text=False):
    """run_child(cmd, cwd=..., capture_output=..., text=...) with a limit of CHILD_TIMEOUT seconds: a child
    that has not exited by then is stopped with everything it started, and run ONE more time."""
    import signal
    pipe = subprocess.PIPE if capture_output else None
    for attempt in (1, 2):
        child = subprocess.Popen(cmd, cwd=cwd, stdout=pipe, stderr=pipe, text=text, start_new_session=True)
        try:
            out, err = child.communicate(timeout=CHILD_TIMEOUT)
            return subprocess.CompletedProcess(cmd, child.returncode, out, err)
        except BaseException as stop:       # the limit, or an interrupt: leave nothing running behind
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except (AttributeError, OSError):       # no process groups here, or already gone
                child.kill()
            child.communicate()
            if not isinstance(stop, subprocess.TimeoutExpired):
                raise
        if attempt == 1:
            print(f"retried: the child did not exit in {CHILD_TIMEOUT:,.0f} s and was stopped - "
                  f"{' '.join(map(str, cmd))[:200]}", flush=True)
    raise SystemExit(f"{' '.join(map(str, cmd))[:300]} (in {cwd}) did not exit in {CHILD_TIMEOUT:,.0f} s, twice. "
                     f"Stopped. If this machine is only slow, set DSEAI_CHILD_TIMEOUT (seconds) higher.")


def _run(cmd, cwd):
    done = run_child(cmd, cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(map(str, cmd))} (in {cwd}) failed:\n{done.stdout[-2000:]}\n{done.stderr[-2000:]}")
    return done


def prepare(verbose=True):
    """Idempotent: fetches what is missing, re-builds the trial systems once per mode (work/<mode>/trial)."""
    _need_strace()
    args = [PY, str(REPO / "data" / "get_data.py"), "--csv", "--dest", str(DATA)] + (["--sample"] if MODE == "sample" else [])
    done = _run(args, REPO)
    if verbose:
        print(done.stdout.strip().splitlines()[-1], "·", MODE, "·", TLC)
    stamp = WORK / "trial" / ".staged"
    if stamp.exists():
        for f in AFTER_PREPARE:
            f()
        return
    (WORK / "trial").mkdir(parents=True, exist_ok=True)
    src = HERE / "ai" / "what-they-did"
    for name in sorted(p.name for p in src.iterdir()):
        if (src / name).is_dir():
            _stage_run(src / name, Path(TRIAL) / name)
        else:
            _stage_run_file = Path(TRIAL) / name
            _stage_run_file.write_text((src / name).read_text().replace("/data/tlc/", str(ROOT_DATA) + "/").replace("/work/trial", TRIAL))
    for f in globals().get("PRE_BUILD", []):
        f()
    for run, cmds in BUILD_STEPS:
        for cmd in cmds:
            if verbose:
                print(f"  re-building trial run {run}: python {' '.join(cmd)}", flush=True)
            _run([PY] + list(cmd), Path(TRIAL) / run)
    for extra in STAGE_EXTRA:
        (Path(TRIAL) / Path(extra).name).write_text((HERE / extra).read_text())
    stamp.write_text(MODE + "\n")
    for f in AFTER_PREPARE:
        f()
