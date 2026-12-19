# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""A local filesystem for pyarrow/pandas that counts every byte a reader pulls from a file.

This is the number a bill "per byte read" would charge: the footer, every column chunk, every page —
whatever the reader actually asks the storage for. Usage:

    fs = CountingFS()
    df = pd.read_parquet(path, ..., filesystem=fs.fs)
    fs.bytes_read, fs.read_calls
"""
from __future__ import annotations

import pyarrow as pa
import pyarrow.fs as pafs


class _CountingFile:
    """A Python file object over a real file; counts the bytes returned by every read."""

    def __init__(self, path: str, owner: "_Handler"):
        self._f = open(path, "rb")
        self._owner = owner
        self.closed = False

    def read(self, n=-1):
        data = self._f.read(n)
        self._owner.bytes_read += len(data)
        self._owner.read_calls += 1
        return data

    def readinto(self, buf):  # pragma: no cover - pyarrow uses read()
        n = self._f.readinto(buf)
        self._owner.bytes_read += n
        self._owner.read_calls += 1
        return n

    def seek(self, pos, whence=0):
        return self._f.seek(pos, whence)

    def tell(self):
        return self._f.tell()

    def seekable(self):
        return True

    def readable(self):
        return True

    def writable(self):
        return False

    def close(self):
        self._f.close()
        self.closed = True

    def size(self):
        import os
        return os.fstat(self._f.fileno()).st_size


class _Handler(pafs.FileSystemHandler):
    def __init__(self):
        self._local = pafs.LocalFileSystem()
        self.bytes_read = 0
        self.read_calls = 0

    # --- what readers use -------------------------------------------------
    def open_input_file(self, path):
        return pa.PythonFile(_CountingFile(path, self), mode="r")

    def open_input_stream(self, path):
        return pa.PythonFile(_CountingFile(path, self), mode="r")

    def get_file_info(self, paths):
        return self._local.get_file_info(paths)

    def get_file_info_selector(self, selector):
        return self._local.get_file_info(selector)

    def normalize_path(self, path):
        return self._local.normalize_path(path)

    def get_type_name(self):
        return "counting-local"

    def equals(self, other):
        return other is self

    # --- read-only: everything else refuses -------------------------------
    def _ro(self, *a, **k):
        raise PermissionError("CountingFS is read-only")

    create_dir = delete_dir = delete_dir_contents = delete_root_dir_contents = _ro
    delete_file = move = copy_file = open_output_stream = open_append_stream = _ro


class CountingFS:
    """Holds a pyarrow filesystem (``.fs``) whose reads are counted."""

    def __init__(self):
        self.handler = _Handler()
        self.fs = pafs.PyFileSystem(self.handler)

    @property
    def bytes_read(self) -> int:
        return self.handler.bytes_read

    @property
    def read_calls(self) -> int:
        return self.handler.read_calls
