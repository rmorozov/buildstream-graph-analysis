"""UX-1487 (PR #361, third review): a wrapper's argument handling is linear in
the argument count. Counted first: the bytes of its `sh -x` trace, which print
every word each command expanded, at 250 and 1000 objects under dash and bash
(a rebuilt-per-arg argv is 15.6x, linear 3.8x). Then the child's CPU time at
1000 and 4000, best of three, against a bound twice the linear ratio.
"""

import os
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
SHELLS = [s for s in ("dash", "bash") if shutil.which(s)]
MAX_RATIO = 8  # linear is 4x the work for 4x the objects; a quadratic loop is 16x
pytestmark = pytest.mark.timeout(300)


def _stub(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "ld.lld").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "ld.lld").chmod(0o755)
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}


def _args(kind, n):
    objs = [f"obj/dir/file{i}.o" for i in range(n)]
    return {
        "plain": objs,
        "a recipe width": ["--threads=8", *objs],
        "a double dash": [*objs[: n // 2], "--", *objs[n // 2 :]],
    }[kind]


KINDS = ["plain", "a recipe width", "a double dash"]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("kind", KINDS)
def test_the_trace_grows_linearly_with_the_objects(tmp_path, shell, kind):
    env = _stub(tmp_path)
    sizes = []
    for n in (250, 1000):
        log = tmp_path / f"trace{n}"
        with log.open("w") as err:
            done = subprocess.run(
                [shell, "-x", str(WRAPPERS / "ld.lld"), *_args(kind, n)], env=env, stderr=err, timeout=240
            )
        assert done.returncode == 0, log.read_text()[-2000:]
        sizes.append(log.stat().st_size)
    assert sizes[1] < MAX_RATIO * sizes[0], f"{shell} {kind}: trace {sizes[0]} -> {sizes[1]} bytes for 4x the objects"


def _cpu(cmd, env):
    """Best of three: the child's user+sys seconds."""
    best = float("inf")
    for _ in range(3):
        before = os.times()
        done = subprocess.run(cmd, env=env, capture_output=True, timeout=240)
        after = os.times()
        assert done.returncode == 0, done.stderr
        best = min(
            best, (after.children_user - before.children_user) + (after.children_system - before.children_system)
        )
    return max(best, 1e-3)


@pytest.mark.parametrize("shell", SHELLS)
def test_the_cpu_grows_linearly_with_the_objects(tmp_path, shell):
    """The rebuild path (a recipe width to drop): its cost is not only words expanded, but bash's `${N}` lookups."""
    env = _stub(tmp_path)
    small, large = (_cpu([shell, str(WRAPPERS / "ld.lld"), *_args("a recipe width", n)], env) for n in (1000, 4000))
    assert large < MAX_RATIO * small, f"{shell}: {small * 1000:.0f}ms -> {large * 1000:.0f}ms for 4x the objects"
