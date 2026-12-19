"""DSEAI · tools · test_instrument.py — a child process that never exits must not hang a lesson's instrument.

    python -m pytest -q tools/test_instrument.py        # offline, about five minutes; trace() needs strace (Linux)

Every lesson's lib/lesson_tools.py runs child processes (the AI trial runs' own code, DuckDB in a fresh process). One of
those was seen to hang at its exit about 3 times in 100. Each instrument therefore waits through run_child(): a
time limit ($DSEAI_CHILD_TIMEOUT seconds), ONE retry that is PRINTED, then a stop in words. These tests give every
lesson's instrument a child that never exits, and one that hangs once.
"""
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LESSONS = sorted(REPO.glob("C*-*/M*-*/L*-*/lib/lesson_tools.py"))   # a lesson's own modules are in its lib/
LIMIT = 3          # seconds a child may take in these tests (1 s was too short under strace on a hosted runner: the child had not yet written its pid)

# run inside a fresh Python, in the lesson's lib/: argv = function, kind of child, a scratch folder
DRIVER = textwrap.dedent('''
    import os, sys, time
    import lesson_tools as lt
    what, kind, scratch = sys.argv[1:4]
    mark = os.path.join(scratch, "ran-once")
    forever = [sys.executable, "-c",
               f"import os, time; open({os.path.join(scratch, 'pid')!r}, 'a').write(str(os.getpid()) + chr(10)); time.sleep(100000)"]
    once = [sys.executable, "-c",
            f"import os, time; p = {mark!r}; first = not os.path.exists(p); open(p, 'a').close(); "
            f"time.sleep(100000 if first else 0); print('the child answered')"]
    cmd = forever if kind == "forever" else once
    t0 = time.time()
    if what == "_run":
        out = lt._run(cmd, scratch).stdout
    elif what == "trace":
        out = lt.trace(cmd, scratch)[0].stdout
    elif what == "seconds":
        out = str(lt.seconds(cmd, scratch, runs=1))
    elif what == "timed":
        out = str(lt.timed(cmd, scratch, runs=1))
    print("RETURNED", round(time.time() - t0, 1), out.strip())
''')


def cases():
    for tools in LESSONS:
        text = tools.read_text()
        for what in ("_run", "trace", "seconds", "timed"):
            if f"\ndef {what}(" in text:
                yield pytest.param(tools, what, id=f"{tools.parent.parent.name[:3]}-{what}")


def drive(tools, what, kind, tmp_path):
    if what == "trace" and shutil.which("strace") is None:
        pytest.skip("trace() needs strace")
    env = dict(os.environ, DSEAI_CHILD_TIMEOUT=str(LIMIT), DSEAI_MODE="sample", DSEAI_WORK=str(tmp_path / "work"),
               PYTHONDONTWRITEBYTECODE="1")
    try:    # the instrument must come back by itself; this outer limit is only the test's own safety
        return subprocess.run([sys.executable, "-c", DRIVER, what, kind, str(tmp_path)], cwd=tools.parent, env=env,
                              capture_output=True, text=True, timeout=20 * LIMIT)
    except subprocess.TimeoutExpired:
        subprocess.run(["pkill", "-f", f"{tmp_path}"], capture_output=True)
        pytest.fail(f"{tools.parent.parent.name}: {what}() was still waiting for a child that never exits after "
                    f"{20 * LIMIT} s (its limit was {LIMIT} s)")


def test_there_are_instruments():
    assert LESSONS, "no lib/lesson_tools.py found"
    for tools in LESSONS:
        text = tools.read_text()
        assert "subprocess.run(" not in text, f"{tools.parent.parent.name}: a child is waited on without run_child()"
        assert "def run_child(" in text


@pytest.mark.parametrize("tools, what", list(cases()))
def test_a_child_that_never_exits_stops_the_instrument_in_words(tools, what, tmp_path):
    done = drive(tools, what, "forever", tmp_path)
    said = done.stdout + done.stderr
    assert done.returncode != 0 and "RETURNED" not in said, said[-600:]
    assert said.count("retried: the child did not exit") == 1, said[-600:]      # ONE retry, and it is printed
    assert "did not exit" in said.splitlines()[-1] and "twice" in said.splitlines()[-1], said[-600:]
    pids = [int(x) for x in (tmp_path / "pid").read_text().split()]
    assert len(pids) == 2                                                       # it was started twice, no more
    assert not [p for p in pids if Path(f"/proc/{p}").exists()], "a hung child was left running"


@pytest.mark.parametrize("tools, what", list(cases()))
def test_a_child_that_hangs_once_is_run_again_and_said(tools, what, tmp_path):
    done = drive(tools, what, "once", tmp_path)
    said = done.stdout + done.stderr
    assert done.returncode == 0 and "RETURNED" in said, said[-600:]
    assert said.count("retried: the child did not exit") == 1, said[-600:]      # never silently
    if what in ("_run", "trace"):
        assert "the child answered" in said                                     # the second run's own output
