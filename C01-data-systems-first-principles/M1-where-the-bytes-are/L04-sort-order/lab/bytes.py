# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · lab/bytes.py, the byte counter (lesson 1's, ported, with the DATA of one Parquet file and a time limit)
"""The lab's ONE instrument: the bytes a command took out of the files you name (strace, Linux).

    from bytes import bytes_read, bytes_of_python
    bytes_read(["python", "-c", "..."], under=["/path/to/store"])   # every byte read from the files under the folders
    bytes_of_python("import pandas as pd; ...", under=[store])        # the same, of a fresh Python process
                                                                      # (the check prices a day with this one)

    from bytes import data_read_of_python
    data_read_of_python("...", "/path/to/one/file.parquet")   # the bytes read BELOW that file's footer: its data
                                                              # (the tests' byte budgets use this one)

What it sees, in the measured process and every process it starts (lesson 1's counter, carried here):
  - what read, pread64, readv, preadv and preadv2 returned on those files;
  - what sendfile, copy_file_range and splice moved OUT of them (a copy made by the kernel, e.g. shutil.copyfile);
  - the whole length of any of them mapped into memory (mmap; `memory_map=True` in pyarrow and pandas): a map lets the
    process touch any byte without a read call, the counter cannot see which pages, so a mapped length counts as read
    whole; a map grown later (mremap): the growth counts too;
  - reads of another name for the same file: a hard link that exists when the command ends (found by its inode), a
    hard link the command itself makes (link, linkat) even if it removes it again, /proc/self/fd/N (strace names the
    real file).
The DATA of a Parquet file (`data_read`): the bytes of those reads that lie below the footer's start. A pread64,
preadv, preadv2, a map's offset, a sendfile or copy_file_range with an offset carry where they read; a plain read(),
readv or splice does not, and is counted whole (pyarrow reads Parquet with pread64 when it is handed a PATH).
What it does NOT see: a separate copy of the file made BEFORE the measured command (by another program, or a hard
link another program made) and read during it; a reflink (`cp --reflink`, which copies no byte); reads made through
io_uring; and a program that behaves one way while it is traced and another way when it is not. The lab's rule: a query
reads the table at the path it is given, with ordinary reads, the same way every time.
A Python file object handed to pyarrow (`pd.read_parquet(open(path, "rb"))`) is read through Python's own buffer and,
under strace, may not end: after `timeout` seconds (default 30) the command is stopped and the counter raises an
error that says so. Hand the readers the table's PATH (a string).
The interpreter's and the libraries' own files are not counted, so it measures the DATA a question reads, not its
seconds. /proc/self/io alone is not this: it counts the libraries' files too.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile

CALLS = ("read", "pread64", "readv", "preadv", "preadv2", "sendfile", "copy_file_range", "splice", "mmap", "mremap",
         "link", "linkat")
TIMEOUT = 30           # thirty times the slowest honest measurement in sample, twenty on the year's table
_LINE = re.compile(r"^(\d+)\s+(\w+)\((.*)\)\s+=\s+(0x[0-9a-fA-F]+|-?\d+)")
_UNFINISHED = re.compile(r"^(\d+)\s+(.*)<unfinished \.\.\.>\s*$")
_RESUMED = re.compile(r"^(\d+)\s+<\.\.\. \w+ resumed>(.*)$")
_FD = re.compile(r"(?:^|[ ,(])-?\d+<([^>]*)>")
_DIRFD = re.compile(r"^\s*(?:AT_FDCWD|-?\d+)(?:<([^>]*)>)?\s*$")
_NUM = re.compile(r"\[?(\d+)\]?")
NOT_DATA = (".py", ".pyc", ".md", ".sh", ".ipynb")   # outside the folders only (the libraries' code); under them, every file counts


def need_strace():
    if shutil.which("strace") is None:
        raise RuntimeError("the byte counter needs strace (Linux): `apt-get install -y strace` (Debian/Ubuntu), "
                           "or use a Linux machine, container or VM — see START-HERE.md")


def _strace(cmd, cwd, env, timeout):
    """Run cmd under strace; return the trace's lines. A command that does not end within `timeout` s is stopped."""
    need_strace()
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        p = subprocess.Popen(["strace", "-f", "-y", "-qq", "-s", "0", "-e", "trace=" + ",".join(CALLS), "-o", f.name]
                             + list(cmd), cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             start_new_session=True)
        try:
            _, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
            raise RuntimeError(
                f"the measured command did not end within {timeout} s under the byte counter. The usual cause: a "
                "reader handed an open Python file (pd.read_parquet(open(path, 'rb')), a file-like object) instead of "
                "the table's PATH - pyarrow reads a Python file through Python's own buffer, and under strace that "
                "may never end. Hand it the path (a string).")
        if p.returncode != 0:
            raise RuntimeError(f"the measured command failed:\n{err[-2000:]}")
        return open(f.name, errors="replace").read().splitlines()


def _join(dirfd, name):
    if os.path.isabs(name):
        return name
    m = _DIRFD.match(dirfd or "")
    base = m.group(1) if m and m.group(1) else os.getcwd()
    return os.path.join(base, name)


def _real(path):
    """The real path of a file that may be gone: its folder resolved, its name kept."""
    return os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))


def _events(lines):
    """[(kind, path, n, offset)] from the trace: kind "read" (with the offset it read at, or None) or "mapped" (the
    offset of the map), and ("link", source, 0, destination) for a hard link the command made."""
    out, pending, maps = [], {}, {}
    for line in lines:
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
        call, args, ret = m.group(2), m.group(3), m.group(4)
        a = [x.strip() for x in args.split(",")]
        fds = _FD.findall(args)
        if call in ("link", "linkat"):
            names = re.findall(r'"((?:[^"\\]|\\.)*)"', args)
            if len(names) == 2:
                if call == "link":
                    src, dst = _join(None, names[0]), _join(None, names[1])
                else:
                    src, dst = _join(a[0], names[0]), _join(a[2], names[1])
                out.append(("link", _real(src), 0, _real(dst)))
            continue
        if call == "mremap":                                   # a map grown: the growth of a mapped file counts
            if a[0] in maps:
                path, off = maps.pop(a[0])
                old, new = int(a[1]), int(a[2])
                if new > old:
                    out.append(("mapped", path, new - old, off + old))
                maps[ret] = (path, off)
            continue
        if call == "mmap":
            if not fds:
                continue                                       # an anonymous map
            n, off = int(a[1]), int(a[-1], 0)                      # strace prints a map's offset in hex (0x2000)
            out.append(("mapped", fds[0], n, off))
            maps[ret] = (fds[0], off)
            continue
        n = int(ret)
        if call == "sendfile":                                 # sendfile(out, IN, offset, count)
            if len(fds) < 2:
                continue
            off = _NUM.match(a[2])                             # "[1000] => [2000]": the offset before the call
            out.append(("read", fds[1], n, int(off.group(1)) if off else None))
            continue
        if not fds:
            continue
        off = None
        if call == "pread64" or call == "preadv":
            off = int(a[-1])
        elif call == "preadv2":
            off = int(a[-2])
        elif call == "copy_file_range":                        # copy_file_range(IN, off_in, out, off_out, len, flags)
            o = _NUM.match(a[1])
            off = int(o.group(1)) if o else None
        out.append(("read", fds[0], n, off))
    return out


def _same_file(path, ident, cache):
    """Is `path` (still there) the file `ident` = (st_dev, st_ino)? Cached by path."""
    if path not in cache:
        try:
            st = os.stat(path)
            cache[path] = (st.st_dev, st.st_ino)
        except OSError:
            cache[path] = None
    return cache[path] in ident


def _aliases(events, of):
    """Every name under which the files in `of` (a predicate on a real path) were read: their own, the hard links the
    command made from them, and the names that are the same file (inode) when the command has ended."""
    names = set()
    for kind, path, _, dst in events:
        if kind == "link" and (of(path) or path in names):
            names.add(dst)
    return names


def measure(cmd, under, cwd=None, env=None, timeout=TIMEOUT):
    """Run cmd under strace; return {"read": the bytes its reads returned and its copies moved out, "mapped": the
    lengths it mapped into memory, "bytes": the two together} on the files under any folder in `under` (and on other
    names of those same files)."""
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
    events = _events(_strace(cmd, cwd, env, timeout))
    links = _aliases(events, lambda p: p.startswith(roots))
    got, cache = {"read": 0, "mapped": 0}, {}
    for kind, path, n, _ in events:
        if kind == "link":
            continue
        if path.startswith(roots) or path in links:
            got[kind] += n
        elif not path.endswith(NOT_DATA) and _same_file(path, inodes, cache):   # another name of a file there
            got[kind] += n
    return {"read": got["read"], "mapped": got["mapped"], "bytes": got["read"] + got["mapped"]}


def bytes_read(cmd, under, cwd=None, env=None, timeout=TIMEOUT):
    """Run cmd under strace; return the bytes it read from files under any folder in `under` (mapped files whole)."""
    return measure(cmd, under, cwd=cwd, env=env, timeout=timeout)["bytes"]


def bytes_of_python(code, under, cwd=None, timeout=TIMEOUT):
    """bytes_read of a fresh Python process running `code`."""
    return bytes_read([sys.executable, "-c", code], under, cwd=cwd, timeout=timeout)


def measure_python(code, under, cwd=None, timeout=TIMEOUT):
    """measure() of a fresh Python process running `code`."""
    return measure([sys.executable, "-c", code], under, cwd=cwd, timeout=timeout)


# ---- the DATA of one Parquet file: the bytes read below its footer (the lab tests' byte budgets) --------------------
def footer_start(path):
    """Where a Parquet file's footer (its metadata, then 4 bytes of length and the magic PAR1) begins."""
    import struct
    with open(path, "rb") as f:
        f.seek(-8, os.SEEK_END)
        n = struct.unpack("<i", f.read(4))[0]
    return os.path.getsize(path) - 8 - n


def data_read(cmd, path, cwd=None, env=None, timeout=TIMEOUT):
    """Run cmd under strace; return the bytes its reads (every call above, under any name of the file) took from
    `path` BELOW the footer's start: the data the question needed, without the footer (a reader may read the footer
    once or twice: that is not data). A read that carries its offset is clipped to the data; one that does not
    (read, readv, splice) is counted whole; a map counts its length below the footer."""
    real, end = os.path.realpath(path), footer_start(path)
    st0 = os.stat(real)
    ident = {(st0.st_dev, st0.st_ino)}
    events = _events(_strace(cmd, cwd, env, timeout))
    links = _aliases(events, lambda p: p == real)
    total, cache = 0, {}
    for kind, p, n, off in events:
        if kind == "link":
            continue
        if p != real and p not in links and not _same_file(p, ident, cache):
            continue
        total += n if off is None else max(0, min(off + n, end) - off)
    return total


def data_read_of_python(code, path, cwd=None, timeout=TIMEOUT):
    """data_read of a fresh Python process running `code`."""
    return data_read([sys.executable, "-c", code], path, cwd=cwd, timeout=timeout)
