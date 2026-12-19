"""DSEAI · tools · check_repo.py — what CI runs, and what to run before a push.

    python tools/check_repo.py            # sample mode: every notebook runs whole; every lab's tests FAIL on the
                                          # starting lab and PASS on the solution
    python tools/check_repo.py --only C01-data-systems-first-principles/M1-where-the-bytes-are/L02-inside-the-file
    python tools/check_repo.py --clean    # as CI runs it: a lesson's work/ folders are removed once the lesson has
                                          # passed, so the disk holds one lesson's work at a time (a lesson that
                                          # failed keeps its folders, to be looked at)

Needs: `python data/get_data.py --sample --csv` done (or it is done here), strace, requirements.txt installed.
A lesson with a sample of its own (data/DATA.md) downloads it from its notebook's first code cell during the check.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PY = sys.executable


def run(cmd, cwd=REPO, env=None):
    print("$", " ".join(str(c) for c in cmd), flush=True)
    return subprocess.run(cmd, cwd=cwd, env=env).returncode


def clean(lesson):
    """Remove what the lesson's notebooks built: <lesson>/work, lab/work, solutions/work. Nothing else."""
    freed = 0
    for work in (lesson / "work", lesson / "lab" / "work", lesson / "solutions" / "work"):
        if work.is_dir() and not work.is_symlink():
            freed += sum(f.lstat().st_size for f in work.rglob("*") if f.is_file() and not f.is_symlink())
            shutil.rmtree(work)
    print(f"cleaned: {lesson.relative_to(REPO)} passed, its work/ folders are removed ({freed / 1e9:.2f} GB of files)",
          flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one lesson folder")
    ap.add_argument("--clean", action="store_true",
                    help="remove a lesson's work/ folders (what its notebooks built) once that lesson has passed")
    a = ap.parse_args()
    env = dict(os.environ)
    env.setdefault("DSEAI_MODE", "sample")
    failures = []
    if run([PY, "data/get_data.py", "--csv"] + (["--sample"] if env["DSEAI_MODE"] == "sample" else []), env=env):
        sys.exit("data could not be fetched")
    lessons = sorted(p for p in REPO.glob("C*-*/M*-*/L*-*") if p.is_dir())
    if a.only:
        lessons = [REPO / a.only]
    for lesson in lessons:
        before = len(failures)
        for nb in [*sorted(lesson.glob("dseai-*.ipynb")), *sorted((lesson / "lab").glob("dseai-*.ipynb")),
                   *sorted((lesson / "solutions").glob("dseai-*.ipynb"))]:
            if nb.name.endswith(".executed.ipynb"):
                continue
            if run([PY, "tools/run_notebook.py", str(nb)], env=env):
                failures.append(f"notebook did not run whole: {nb.relative_to(REPO)}")
        tests = lesson / "lab" / "tests"
        for system, want in ((lesson / "solutions" / "my_system", 0), (lesson / "lab" / "my_system", 1)) if tests.is_dir() else ():
            e = dict(env, DSEAI_LAB_SYSTEM=str(system))
            code = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(tests)], env=e)
            if (code == 0) != (want == 0):
                failures.append(f"lab tests on {system.relative_to(REPO)}: exit {code}, expected "
                                f"{'PASS' if want == 0 else 'FAIL'}")
            else:
                print(f"OK: the lab's tests {'PASS' if want == 0 else 'FAIL'} on {system.relative_to(REPO)}")
        if a.clean and len(failures) == before:
            clean(lesson)
    print("\n".join(failures) if failures else "ALL CHECKS PASSED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
