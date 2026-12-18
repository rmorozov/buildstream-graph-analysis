"""UX-2063: a make with stdout or stderr closed never gets its pool on fds 0-2, on the gated route or the relay's.

Real makes 4.2.1, 4.3 and 4.4.1 behind the wrappers under a FIFO pool of 4 (three bytes): a top `-j8 -Orecurse`
runs two `+` sub-makes `-j8` of six 0.4 s jobs each, fds 1, 2 or both closed. Gated (jsgate.so preloaded) with a dead
`fifo:` auth word ahead of ours, and ungated (the relay alone, make 4.4 open()s a `fifo:` auth onto its lowest free
fd): each peaks at most 4 and the vault gets its three bytes back. A dead last word that names a closed stdio
(`fifo:/dev/stdout`) is no pool once filled: 4.4.1 runs on its own slot as plain make does, without spinning on
/dev/null's EOF. A recipe's `echo x` with stdout closed still ends make rc 2.
"""

import os
import resource
import subprocess
import time

import pytest

from tests import jobserver_peak
from tests.unit import test_a_make_that_mints_its_own_pool_is_fed_from_ours as minted
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401

pytestmark = pytest.mark.timeout(240)
CLEAN = " --jobserver-auth=fifo:{vault}"
DEAD = " --jobserver-auth=fifo:/nonexistent/GMfifo1 --jobserver-auth=fifo:{vault}"
VERSIONS = ["4.2.1", "4.3", "4.4.1"]
CLOSED = [(1,), (2,), (1, 2)]


def _pool(tmp_path):
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+++")
    return vault


def _env(tmp_path, make_dir, helper, gate, flags):  # noqa: F811
    env = minted._env(make_dir, helper, gate, flags.format(vault=tmp_path / "vault"))
    env["PATH"] = f"{jobserver_peak.WRAPPERS}:{env['PATH']}"
    return env


def _closing(close):
    return lambda: [os.close(fd) for fd in close]


def _sync_cell(tmp_path, make_dir, helper, gate, flags, close):  # noqa: F811
    """(rc, peak, jobs run, vault bytes back, stderr) of the two `+` sub-makes under an -Orecurse top."""
    minted._jobs(tmp_path / "in.mk", 6, f"LOG := {tmp_path / 'jobs.log'}\n")
    (tmp_path / "o.mk").write_text("all: s0 s1\ns0 s1: ; +@make --no-print-directory -f in.mk -j8\n")
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "o.mk", "-j8", "-Orecurse"], cwd=tmp_path, capture_output=True, text=True, timeout=120,
            env=_env(tmp_path, make_dir, helper, gate, flags), preexec_fn=_closing(close),
        )  # fmt: skip
        minted._quiet(tmp_path / "vault")
        time.sleep(0.2)
        try:
            back = os.read(vault, 64)
        except BlockingIOError:
            back = b""
    finally:
        os.close(vault)
    peak, ran, running = minted._peak(tmp_path / "jobs.log")
    assert running == 0, proc.stderr
    return proc.returncode, peak, ran, sorted(back), proc.stderr


@pytest.mark.parametrize("close", CLOSED, ids=lambda c: "fds " + "+".join(map(str, c)))
@pytest.mark.parametrize("version", VERSIONS)
def test_a_gated_make_past_a_dead_auth_word_keeps_its_pools_width(tmp_path, makes, helper, gate, version, close):  # noqa: F811
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, gate, DEAD, close)
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and peak <= 4, (rc, peak, ran, back, err)


#: UX-2290: a relayed 4.2.1 or 4.3 (auth, no -j) with fds 1 and 2 closed under -O segfaults in make itself (plain `make -O`
#: too, unwrapped); that pair of cells is the open row's, not this one's.
RELAYED = [(v, c) for v in VERSIONS for c in CLOSED if v == "4.4.1" or c != (1, 2)]


@pytest.mark.parametrize(
    "version,close", RELAYED, ids=lambda x: x if isinstance(x, str) else "fds " + "+".join(map(str, x))
)
def test_a_relayed_make_with_stdio_closed_keeps_its_pools_width(tmp_path, makes, helper, version, close):  # noqa: F811
    rc, peak, ran, back, err = _sync_cell(tmp_path, makes(version), helper, None, CLEAN, close)
    assert (rc, ran, back) == (0, 12, sorted(b"+++")) and peak <= 4, (rc, peak, ran, back, err)


@pytest.mark.parametrize(
    "word,close",
    [("/dev/stdout", (1,)), ("/proc/self/fd/2", (2,)), ("/dev/stdin", (0,))],
    ids=["stdout", "fd 2", "stdin"],
)
def test_a_dead_last_word_naming_a_closed_stdio_is_no_pool_once_filled(tmp_path, makes, helper, gate, word, close):  # noqa: F811
    (tmp_path / "M").write_text("J := a b c d e f g h\nall: $(J)\n$(J): ; @sleep 0.2\n")
    env = minted._env(makes("4.4.1"), helper, gate, f" --jobserver-auth=fifo:{word}")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    proc = subprocess.run(
        ["make", "-f", "M"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
        preexec_fn=_closing(close),
    )  # fmt: skip
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
    assert proc.returncode == 0 and cpu < 0.5, f"rc {proc.returncode}, {cpu:.2f} s CPU\n{proc.stderr}"


@pytest.mark.parametrize("close", [(1,), (1, 2)], ids=["fd 1", "fds 1+2"])
@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("route", ["gated, dead word", "relay"])
def test_a_recipe_writing_to_a_closed_stdout_still_fails(tmp_path, makes, helper, gate, version, close, route):  # noqa: F811
    (tmp_path / "M").write_text("all: ; @echo x\n")
    preload, flags = (gate, DEAD) if route.startswith("gated") else (None, CLEAN)
    vault = _pool(tmp_path)
    try:
        proc = subprocess.run(
            ["make", "-f", "M", "-j4"], cwd=tmp_path, env=_env(tmp_path, makes(version), helper, preload, flags),
            capture_output=True, text=True, timeout=60, preexec_fn=_closing(close),
        )  # fmt: skip
    finally:
        os.close(vault)
    assert proc.returncode == 2, (proc.returncode, proc.stderr)
