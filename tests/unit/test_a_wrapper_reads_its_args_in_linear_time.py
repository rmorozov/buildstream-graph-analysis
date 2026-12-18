"""UX-1487 (PR #361, third review): a wrapper's argument handling is linear in
the argument count. Counted first: the bytes of its `sh -x` trace, which print
every word each command expanded, at 250 and 1000 objects under dash and bash
(a rebuilt-per-arg argv is 15.6x, linear 3.8x). Then the child's CPU time at
1000 and 4000, best of three, against a bound twice the linear ratio. Codex:
lld no longer scans, so gold (which finds its `--` and rebuilds) is measured.
Codex 3: a quoted @file holding a `--`, read and inlined, is measured too.
UX-1927: so is MAKEFLAGS' head, 3000 and 12000 words, a fifo auth rewritten to a pair or refused, with and without a
` -- ` tail of an escaped blank (3 runs averaged; per-word tail stripping is 11.7x dash and 12.1x bash, linear 2.3x
and 3.6x; at 1000 and 4000 it read 3.9x and 5.7x, under the bound).
"""

import os
import resource
import shutil
import subprocess

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
SHELLS = [s for s in ("dash", "bash") if shutil.which(s)]
MAX_RATIO = 8  # linear is 4x the work for 4x the objects; a quadratic loop is 16x
TOOL = "ld.gold"  # the linker whose wrapper still scans its argv and rebuilds it at a `--`
pytestmark = pytest.mark.timeout(300)


def _stub(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / TOOL).write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / TOOL).chmod(0o755)
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}


def _args(kind, n, tmp_path):
    objs = [f"obj/dir/file{i}.o" for i in range(n)]
    # Codex 3: a quoted @file holding a `--` is read word by word and inlined, ours before its `--`.
    rsp = tmp_path / f"objs{n}.rsp"
    rsp.write_text(" ".join(f'"{o}"' for o in [*objs[: n // 2], "--", *objs[n // 2 :]]) + "\n")
    return {
        "plain": objs,
        "a recipe width": ["--threads=8", *objs],
        "a double dash": [*objs[: n // 2], "--", *objs[n // 2 :]],
        "a quoted @file with a double dash": [f"@{rsp}"],
    }[kind]


KINDS = ["plain", "a recipe width", "a double dash", "a quoted @file with a double dash"]


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("kind", KINDS)
def test_the_trace_grows_linearly_with_the_objects(tmp_path, shell, kind):
    env = _stub(tmp_path)
    sizes = []
    for n in (250, 1000):
        log = tmp_path / f"trace{n}"
        with log.open("w") as err:
            done = subprocess.run(
                [shell, "-x", str(WRAPPERS / TOOL), *_args(kind, n, tmp_path)], env=env, stderr=err, timeout=240
            )
        assert done.returncode == 0, log.read_text()[-2000:]
        sizes.append(log.stat().st_size)
    assert sizes[1] < MAX_RATIO * sizes[0], f"{shell} {kind}: trace {sizes[0]} -> {sizes[1]} bytes for 4x the objects"


def _cpu(cmd, env):
    """Best of three: the child's user+sys seconds, from rusage (`os.times` counts 10ms ticks)."""
    best = float("inf")
    for _ in range(3):
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        done = subprocess.run(cmd, env=env, capture_output=True, timeout=240)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        assert done.returncode == 0, done.stderr
        best = min(best, (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime))
    return max(best, 1e-3)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("kind", ["a double dash", "a quoted @file with a double dash"])
def test_the_cpu_grows_linearly_with_the_objects(tmp_path, shell, kind):
    """The rebuild path (a `--` to put the width before): its cost is not only words expanded, but `${N}` lookups."""
    env = _stub(tmp_path)
    small, large = (_cpu([shell, str(WRAPPERS / TOOL), *_args(kind, n, tmp_path)], env) for n in (1000, 4000))
    assert large < MAX_RATIO * small, f"{shell} {kind}: {small * 1000:.0f}ms -> {large * 1000:.0f}ms for 4x the objects"


MF_KINDS = ["fifo pair", "fifo pair with a tail", "refused auth", "refused auth with a tail"]


def _mf_cpu(shell, env, n, tmp_path):
    """Mean of three: the wrapper's user+sys seconds for a MAKEFLAGS head of `n` words (the stub make is its exec)."""
    total = 0.0
    for _ in range(3):
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        done = subprocess.run([shell, str(WRAPPERS / "make")], env=env, capture_output=True, timeout=240, cwd=tmp_path)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        assert done.returncode == 0, done.stderr
        total += (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
    return max(total / 3, 1e-3)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("kind", MF_KINDS)
def test_the_makeflags_head_is_read_in_linear_time(tmp_path, shell, kind):
    """A fifo auth after the head's words becomes a pair (a make before 4.4) or is refused: both split the head."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "make").write_text("#!/bin/sh\nexit 0\n")
    (tmp_path / "bin" / "make").chmod(0o755)
    fifo = tmp_path / "pool"
    if kind.startswith("fifo"):
        os.mkfifo(fifo)
    tail = " -- V=x\\ y" if kind.endswith("tail") else ""

    def cpu(n):
        words = " ".join(f"-W{i}" for i in range(n))
        env = {
            **jobserver_peak.clean_env([WRAPPERS, tmp_path / "bin"]),
            "MAKEFLAGS": f" {words} --jobserver-auth=fifo:{fifo}{tail}",
        }
        return _mf_cpu(shell, env, n, tmp_path)

    small, large = cpu(3000), cpu(12000)
    assert large < MAX_RATIO * small, f"{shell} {kind}: {small * 1000:.0f}ms -> {large * 1000:.0f}ms for 4x the words"
