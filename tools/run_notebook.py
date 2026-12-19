"""DSEAI · tools · run_notebook.py — execute one notebook whole, top to bottom, in its own folder.

    python tools/run_notebook.py PATH.ipynb [--out EXECUTED.ipynb] [--timeout SECONDS]

The source notebook is not changed (the course keeps notebooks without outputs); the executed copy goes to --out
(default: <name>.executed.ipynb beside it, git-ignored). Exits 1 if any cell raised.
"""
import argparse
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient
from nbclient.exceptions import CellExecutionError


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("notebook", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--timeout", type=int, default=7200)
    a = ap.parse_args()
    path = a.notebook.resolve()
    out = a.out or path.with_name(path.stem + ".executed.ipynb")
    nb = nbformat.read(path, as_version=4)
    t0 = time.time()
    client = NotebookClient(nb, timeout=a.timeout, kernel_name="python3",
                            resources={"metadata": {"path": str(path.parent)}})
    try:
        client.execute()
        ok = True
    except CellExecutionError as e:
        print(str(e)[-3000:], file=sys.stderr)
        ok = False
    nbformat.write(nb, out)
    print(f"{'RAN WHOLE' if ok else 'FAILED'}: {path.name} in {time.time() - t0:.0f} s -> {out}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
