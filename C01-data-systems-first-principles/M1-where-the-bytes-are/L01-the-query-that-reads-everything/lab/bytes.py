# DSEAI · Course 1 · Lesson 1 — The query that reads everything · lab/bytes.py, the byte counter
"""The lab's ONE instrument: the bytes a command took out of the files under the folders you name (strace, Linux).

What it sees, in the measured process and every process it starts:
  - what read, pread64, readv, preadv and preadv2 returned on those files;
  - what sendfile, copy_file_range and splice moved OUT of them (a copy made by the kernel, e.g. shutil.copyfile);
  - the whole length of any of them mapped into memory (mmap): a map lets the process touch any byte without a read
    call, and the counter cannot see which pages it touched, so a mapped file counts as read whole (pyarrow's and
    pandas' memory_map=True map the file; polars' own Parquet reader maps each file for a moment and reads the chunks
    with pread - counted whole all the same: the rule is the counter's, it does not say that such a reader read the
    whole file);
  - a map grown later (mremap): the growth counts too;
  - reads of another name for the same file (a hard link elsewhere that still exists when the command ends, or
    /proc/self/fd/N: strace names the real file);
  - every file under those folders, whatever its name ends with.
What it does NOT see: reads of a file OUTSIDE those folders that is a separate copy - a copy made earlier (by an
ingest), or a reflink (`cp --reflink`, which copies no byte); a hard link made, read and removed again during the run (links are
found by their inode at the end); reads made through io_uring; and a program that behaves
one way while it is traced and another way when it is not (it can ask /proc/self/status whether it is traced). A
helper that answers from such a copy, or that is honest only while traced, reads nothing more the counter can see: the
lab's rule is that a helper answers from the store it is given, the same way every time.
The interpreter's and the libraries' own files are not counted, so it measures the DATA a question reads, not its
seconds. /proc/self/io alone is not this: it counts the libraries' files too.

    from bytes import bytes_read, bytes_of_python, measure
    bytes_read(["python", "-c", "..."], under=["/path/to/store"])
    bytes_of_python("import duckdb; print(duckdb.sql('SELECT 1'))", under=[store])
    measure(["python", "-c", "..."], under=[store])     # {"read": ..., "mapped": ..., "bytes": read + mapped}

It counts BYTES, and only bytes: not how many times a file was opened, not the shape of the SQL. A question asked once
per column, each column read once, reads about what one pass reads, and the counter says so.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

CALLS = ("read", "pread64", "readv", "preadv", "preadv2", "sendfile", "copy_file_range", "splice", "mmap", "mremap")
_LINE = re.compile(r"^(\d+)\s+(\w+)\((.*)\)\s+=\s+(0x[0-9a-fA-F]+|-?\d+)")
_UNFINISHED = re.compile(r"^(\d+)\s+(.*)<unfinished \.\.\.>\s*$")
_RESUMED = re.compile(r"^(\d+)\s+<\.\.\. \w+ resumed>(.*)$")
_FD = re.compile(r"(?:^|[ ,(])-?\d+<([^>]*)>")
NOT_DATA = (".py", ".pyc", ".md", ".sh", ".ipynb")   # outside the folders only (the libraries' code); under them, every file counts


def need_strace():
    if shutil.which("strace") is None:
        raise RuntimeError("the byte counter needs strace (Linux): `apt-get install -y strace` (Debian/Ubuntu), "
                           "or use a Linux machine, container or VM — see START-HERE.md")


def measure(cmd, under, cwd=None, env=None):
    """Run cmd under strace; return {"read": the bytes its reads returned and its copies moved out, "mapped": the
    lengths it mapped into memory, "bytes": the two together} on the files under any folder in `under` (and on other
    names of those same files)."""
    need_strace()
    roots = tuple(os.path.join(os.path.realpath(u), "") for u in under)      # "store/", never "store-shadow"
    inodes = set()
    for r in roots:
        for d, _, fs in os.walk(r):
            for f in fs:
                try:
                    st = os.stat(os.path.join(d, f))
                    inodes.add((st.st_dev, st.st_ino))
                except OSError:
                    pass
    ours, elsewhere = {"read": 0, "mapped": 0}, {}
    pending, maps = {}, {}                                     # maps: an address a store file was mapped at -> its length
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        done = subprocess.run(["strace", "-f", "-y", "-qq", "-s", "0", "-e", "trace=" + ",".join(CALLS), "-o", f.name]
                              + list(cmd), cwd=cwd, env=env, capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"the measured command failed:\n{done.stderr[-2000:]}")
        for line in open(f.name, errors="replace"):
            u = _UNFINISHED.match(line)
            if u:
                pending[u.group(1)] = u.group(2)
                continue
            r = _RESUMED.match(line)
            if r:
                if r.group(1) not in pending:
                    continue
                line = f"{r.group(1)} {pending.pop(r.group(1))}{r.group(2)}"
            m = _LINE.match(line)
            if not m or m.group(4).startswith("-"):
                continue
            call, args = m.group(2), m.group(3)
            fds = _FD.findall(args)
            if call == "mremap":                               # a map grown: the growth of a store file's map counts
                a = [x.strip() for x in args.split(",")]
                if a[0] in maps:
                    old, new = int(a[1]), int(a[2])
                    ours["mapped"] += max(new - old, 0)
                    maps[m.group(4)] = maps.pop(a[0])
                continue
            if call == "mmap":
                if not fds:
                    continue                                   # an anonymous map
                kind, path, n = "mapped", fds[0], int(args.split(",")[1])
                if path.startswith(roots):
                    maps[m.group(4)] = path
            elif call in CALLS:
                if call == "sendfile":                         # sendfile(out, IN, ...): the second fd is the source
                    if len(fds) < 2:
                        continue
                    path = fds[1]
                elif not fds:
                    continue
                else:
                    path = fds[0]
                kind, n = "read", int(m.group(4))
            else:
                continue
            if path.startswith(roots):
                ours[kind] += n
            elif not path.endswith(NOT_DATA):
                elsewhere[(path, kind)] = elsewhere.get((path, kind), 0) + n
    for (path, kind), n in elsewhere.items():                  # another name of a store file: a hard link
        try:
            st = os.stat(path)
        except OSError:
            continue
        if (st.st_dev, st.st_ino) in inodes:
            ours[kind] += n
    return {"read": ours["read"], "mapped": ours["mapped"], "bytes": ours["read"] + ours["mapped"]}


def bytes_read(cmd, under, cwd=None, env=None):
    """Run cmd under strace; return the bytes it read from files under any folder in `under` (mapped files whole)."""
    return measure(cmd, under, cwd=cwd, env=env)["bytes"]


def bytes_of_python(code, under, cwd=None):
    """bytes_read of a fresh Python process running `code`."""
    return bytes_read([sys.executable, "-c", code], under, cwd=cwd)


def measure_python(code, under, cwd=None):
    """measure() of a fresh Python process running `code`."""
    return measure([sys.executable, "-c", code], under, cwd=cwd)
