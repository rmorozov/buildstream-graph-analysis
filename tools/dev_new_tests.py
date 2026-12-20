#!/usr/bin/env python3
"""UX-2410: the test files a pull request adds or changes, run again beside load.

    git diff --name-only --diff-filter=d HEAD^1 | python3 tools/dev_new_tests.py --list
    git diff --name-only --diff-filter=d HEAD^1 | python3 tools/dev_new_tests.py --run \
        [--repeats N] [--deadline MIN] [--burners K]

The selection is `dev_touching.select(changed, census=False)` over the
diff's `tests/*.py` paths alone: the test files the diff adds or changes,
plus those importing a changed `tests/` helper. A diff that changes a
module names no test here - the whole suite is the pull request's other
job. The shared-harness `"*"` key (`conftest.py`, `tiers.py`) falls back
to the directly changed test files, never the fan-out.

`--run` is sequential `python -m pytest FILES -n auto` sessions beside
K `while True` burners (default ceil(1.5 x cpu_count), reaped in a
`finally`), up to N times (default 10), stopping at the first red or
once D minutes (default 20) have passed - never before the first run -
and prints the runs it managed. `-m "not lab_root"` as `make test` has it.
`test_a_pull_requests_new_tests_meet_load_and_the_floor.py` holds it.
"""

import argparse
import math
import os
import pathlib
import signal
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import dev_touching

REPEATS = 10
DEADLINE_MIN = 20


def burner_count() -> int:
    return math.ceil(1.5 * (os.cpu_count() or 1))


def selection(paths) -> list[str]:
    """The test files this diff adds or changes, plus the importers of a changed `tests/` helper."""
    changed = [p for p in (p.strip() for p in paths) if p.startswith("tests/") and p.endswith(".py")]
    chosen, why = dev_touching.select(changed, census=False)
    if "*" in why:
        return sorted(p for p in changed if pathlib.Path(p).name.startswith("test_") and (REPO / p).exists())
    return sorted(chosen)


def _session(files) -> int:
    # Files in argv, never PYTEST_ADDOPTS: a selected test's nested pytest would inherit them.
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-n", "auto", "-p", "no:cacheprovider", "-m", "not lab_root", *files],
        cwd=REPO,
    ).returncode


def _burn(count, into):
    # Appends as it spawns, so a signal mid-spawn leaves every started burner reapable.
    for _ in range(count):
        into.append(subprocess.Popen([sys.executable, "-c", "while True: pass"]))


def _reap(burners):
    for one in burners:
        one.terminate()
    for one in burners:
        try:
            one.wait(timeout=5)
        except subprocess.TimeoutExpired:
            one.kill()
            one.wait()


def run(files, repeats=REPEATS, deadline_min=DEADLINE_MIN, burners=None) -> int:
    """The runs managed, stopped at the first red or the deadline; the red's exit code, else 0."""
    count = burner_count() if burners is None else burners
    started, managed, code = time.monotonic(), 0, 0
    before = signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    procs: list = []
    try:
        _burn(count, procs)
        while managed < repeats:
            code = _session(files)
            managed += 1
            print(f"dev_new_tests: run {managed}/{repeats} {'green' if code == 0 else f'RED ({code})'}", flush=True)
            if code != 0 or time.monotonic() - started > deadline_min * 60:
                break
    finally:
        _reap(procs)
        signal.signal(signal.SIGTERM, before)
    wall = time.monotonic() - started
    print(f"dev_new_tests: {managed} of {repeats} run(s) managed, {len(files)} file(s), {count} burner(s), {wall:.0f}s")
    return code


def main(argv=None, stdin=None) -> int:
    parser = argparse.ArgumentParser(description="a pull request's new tests, repeated beside load")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--run", action="store_true")
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--deadline", type=float, default=DEADLINE_MIN, help="minutes")
    parser.add_argument("--burners", type=int, default=None)
    args = parser.parse_args(argv)
    chosen = selection((stdin or sys.stdin).read().splitlines())
    if args.list:
        print("\n".join(chosen))
        return 0
    if not chosen:
        print("dev_new_tests: no test file in this diff", file=sys.stderr)
        return 0
    return run(chosen, args.repeats, args.deadline, args.burners)


if __name__ == "__main__":
    sys.exit(main())
