# DSEAI · Course 1 · Lesson 3 — Types and encodings · lab/bytes.py, the byte counter (the same as lesson 1's)
"""The lab's ONE instrument: the bytes a command's read/pread64 calls RETURNED on files under the folders you name
(strace, Linux). The interpreter's and the libraries' own files are not counted, so it measures the DATA a question
reads, not its seconds. /proc/self/io alone is not this: it counts the libraries' files too.

    from bytes import bytes_read, bytes_of_python
    bytes_read(["python", "-c", "..."], under=["/path/to/store"])
    bytes_of_python("import duckdb; print(duckdb.sql('SELECT 1'))", under=[store])
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

_FULL = re.compile(r"^(\d+)\s+(?:read|pread64)\(\d+<([^>]*)>.*\)\s+=\s+(\d+)\s*$")
_OPEN = re.compile(r"^(\d+)\s+(?:read|pread64)\(\d+<([^>]*)>.*<unfinished \.\.\.>\s*$")
_DONE = re.compile(r"^(\d+)\s+<\.\.\. (?:read|pread64) resumed>.*\)\s+=\s+(\d+)\s*$")
NOT_DATA = (".py", ".pyc", ".md", ".sh", ".ipynb")


def need_strace():
    if shutil.which("strace") is None:
        raise RuntimeError("the byte counter needs strace (Linux): `apt-get install -y strace` (Debian/Ubuntu), "
                           "or use a Linux machine, container or VM — see START-HERE.md")


def bytes_read(cmd, under, cwd=None, env=None):
    """Run cmd under strace; return the bytes its reads returned on files under any folder in `under`."""
    need_strace()
    roots = tuple(os.path.realpath(u) for u in under)
    total, waiting = 0, {}
    with tempfile.NamedTemporaryFile(suffix=".strace") as f:
        done = subprocess.run(["strace", "-f", "-y", "-qq", "-e", "trace=read,pread64", "-o", f.name] + list(cmd),
                              cwd=cwd, env=env, capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"the measured command failed:\n{done.stderr[-2000:]}")
        for line in open(f.name, errors="replace"):
            m = _FULL.match(line)
            if m:
                path, n = m.group(2), int(m.group(3))
            else:
                o = _OPEN.match(line)
                if o:
                    waiting[o.group(1)] = o.group(2)
                    continue
                d = _DONE.match(line)
                if not d or d.group(1) not in waiting:
                    continue
                path, n = waiting.pop(d.group(1)), int(d.group(2))
            if path.startswith(roots) and not path.endswith(NOT_DATA):
                total += n
    return total


def bytes_of_python(code, under, cwd=None):
    """bytes_read of a fresh Python process running `code`."""
    return bytes_read([sys.executable, "-c", code], under, cwd=cwd)
