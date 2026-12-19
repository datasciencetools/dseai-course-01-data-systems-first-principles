# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B1 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
"""A local filesystem for pyarrow that counts every byte read from disk.

pandas.read_parquet(..., filesystem=fs) and pyarrow.dataset both read through it, so
the count is exactly the byte ranges the Parquet reader asked for (footer, column
chunks, and any small gaps the reader coalesces) -- what byte-billed storage charges.
"""
import pyarrow.fs as pafs


class _CountingFile:
    """Only read/seek/tell/size are exposed, so every byte goes through read()."""

    def __init__(self, f, counter):
        self._f, self._c = f, counter
        self.closed = False

    def read(self, n=-1):
        b = self._f.read(n)
        self._c.add(len(b))
        return b

    def seek(self, pos, whence=0):
        return self._f.seek(pos, whence)

    def tell(self):
        return self._f.tell()

    def size(self):
        return self._f.size()

    def readable(self):
        return True

    def seekable(self):
        return True

    def writable(self):
        return False

    def close(self):
        self.closed = True
        self._f.close()


class Counter:
    def __init__(self):
        self.bytes = 0
        self.calls = 0

    def add(self, n):
        self.bytes += n
        self.calls += 1

    def reset(self):
        self.bytes = self.calls = 0


class _Handler(pafs.FileSystemHandler):
    def __init__(self, counter):
        self.fs = pafs.LocalFileSystem()
        self.counter = counter

    def __eq__(self, other):
        return isinstance(other, _Handler) and other.counter is self.counter

    def __ne__(self, other):
        return not self == other

    def get_type_name(self):
        return "counting-local"

    def normalize_path(self, path):
        return self.fs.normalize_path(path)

    def get_file_info(self, paths):
        return self.fs.get_file_info(paths)

    def get_file_info_selector(self, selector):
        return self.fs.get_file_info(selector)

    def open_input_file(self, path):
        return _wrap(self.fs.open_input_file(path), self.counter)

    def open_input_stream(self, path):
        return _wrap(self.fs.open_input_stream(path), self.counter)

    # read-only: everything else is refused
    def _ro(self, *a, **k):
        raise PermissionError("counting filesystem is read-only")

    create_dir = delete_dir = delete_dir_contents = delete_root_dir_contents = _ro
    delete_file = move = copy_file = open_output_stream = open_append_stream = _ro


def _wrap(f, counter):
    import pyarrow as pa

    return pa.PythonFile(_CountingFile(f, counter), mode="r")


def counting_fs():
    c = Counter()
    return pafs.PyFileSystem(_Handler(c)), c
