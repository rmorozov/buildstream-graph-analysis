"""UX-1849: a make the wrapper reads as `-j1` runs one job, whatever it appends to MAKEFLAGS.

make resets on `-j1`, then its own `MAKEFLAGS+=` read the inherited auth again with no limit: 24 of 24 at once. A make
before 4.4 stopped on the `fifo:` a `MAKEFLAGS=-j1` left there. Each cell is 8 jobs beside a pool of 4 through the
wrapper, with and without the gate: one job at a time, rc 0, the caller's `k` still set, the vault's bytes untouched.
Below it a `$(MAKE)` and a ninja are as serial, one that sets a width of its own runs it inside the pool, not beside it,
and a value that spells a switch (`--eval=X=run\\ -j4`) reaches make as written.
"""

import os
import subprocess
import time

import pytest

from tests import jobserver_peak
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401

pytestmark = pytest.mark.timeout(120)
NAMES = " ".join(f"t{i}" for i in range(8))
JOB = '@echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.1; echo "$$(date +%s.%N) -1" >> $(LOG)'
PINS = {
    "-j1, append": ["-j1", "MAKEFLAGS+=-k"],
    "-j1, append -j8": ["-j1", "MAKEFLAGS+=-k -j8"],
    "-j1, both appends": ["-j1", "GNUMAKEFLAGS+=-k", "MAKEFLAGS+=-k"],
    "MAKEFLAGS=-j1": ["MAKEFLAGS=-k -j1"],
    "MAKEFLAGS=-j1, append": ["MAKEFLAGS=-j1", "MAKEFLAGS+=-k"],
    "MAKEFLAGS+=-j1": ["MAKEFLAGS+=-k -j1"],
}


def _run(tmp_path, make_dir, helper, args, flags="", refused="", **extra):  # noqa: F811
    """(peak, jobs run, flags a recipe saw, vault, proc) of `make ARGS` through the wrapper beside a pool of 4."""
    (tmp_path / "Makefile").write_text(f"all: {NAMES}\n\t@echo $$MAKEFLAGS > flags\n{NAMES}:\n\t{JOB}\n")
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, make_dir])
    env.update(BGA_TOKEN=helper, LOG=str(tmp_path / "log"), **extra)
    env["MAKEFLAGS"] = f" {flags}" + (refused or f"--jobserver-auth=fifo:{tmp_path / 'vault'}")
    try:
        proc = subprocess.run(["make", *args], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
        vault = os.read(fd, 9)
    finally:
        os.close(fd)
    assert proc.returncode == 0, proc.stderr
    peak, widths, running = jobserver_peak.peak(tmp_path / "log")
    return peak, len(widths) - running, (tmp_path / "flags").read_text(), vault


@pytest.mark.parametrize("arm", ["relayed", "gated"])
@pytest.mark.parametrize("cell", PINS)
@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_every_spelling_of_the_pin_runs_one_job(tmp_path, makes, helper, gate, version, cell, arm):  # noqa: F811
    extra = {"LD_PRELOAD": gate} if arm == "gated" else {}
    peak, ran, flags, vault = _run(tmp_path, makes(version), helper, PINS[cell], **extra)
    assert (peak, ran, sorted(vault)) == (1, 8, sorted(b"abc")), flags
    assert {"k", "-k"} & set(flags.split()) and "jobserver" not in flags, flags


@pytest.mark.parametrize("mode", ["ceiling", "adaptive", "widen", "off"])
def test_the_pin_holds_under_every_policy(tmp_path, makes, helper, mode):  # noqa: F811
    args = ["-j1", "MAKEFLAGS+=-k"]
    peak, ran, _, vault = _run(tmp_path, makes("4.4.1"), helper, args, BST_TRACE_JOBSERVER_SUBPOOL=mode)
    assert (peak, ran, sorted(vault)) == (1, 8, sorted(b"abc"))


def _below(tmp_path, recipe):
    """`Top.mk`: one recipe, and beside it the 8 jobs its sub-make may run."""
    top = f"ifndef SUB\nall: ; +@{recipe} && echo $$MAKEFLAGS > flags\nelse\n"
    (tmp_path / "Top.mk").write_text(f"{top}all: {NAMES}\n{NAMES}: ; {JOB}\nendif\n")
    return ["-f", "Top.mk"]


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("pin", [["-j1"], ["-j1", "MAKEFLAGS+=-k"]], ids=["-j1", "append"])
def test_a_make_below_the_pin_is_as_serial_or_a_ceiling_inside_the_pool(tmp_path, makes, helper, version, pin):  # noqa: F811
    """The caller's `-j4` stood beside the auth. With the auth gone, neither it nor `$(MAKE) -j16` mints a pool of its own."""
    for name, width, low, high in (("bare", "", 1, 1), ("wide", "-j16", 2, 4)):
        work = tmp_path / name
        work.mkdir()
        args = _below(work, f"$(MAKE) {width} -f Top.mk SUB=1")
        peak, ran, _, vault = _run(work, makes(version), helper, [*args, *pin], flags="-j4 ")
        assert low <= peak <= high and (ran, sorted(vault)) == (8, sorted(b"abc")), (name, peak)


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_an_assignment_below_the_pin_takes_the_pools_width(tmp_path, makes, helper, gate, version):  # noqa: F811
    """UX-2042: with the pool not named to it again, the gate had none to feed its 16 from."""
    args = [*_below(tmp_path, "$(MAKE) MAKEFLAGS=-j16 -f Top.mk SUB=1"), "-j1"]
    peak, ran, _, vault = _run(tmp_path, makes(version), helper, args, LD_PRELOAD=gate)
    assert 2 <= peak <= 4 and (ran, len(vault)) == (8, 3), peak  # 4.2.1 writes its own bytes home


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize("mode, append", [("adaptive", "-j8"), ("off", "-k")])
def test_a_ninja_below_the_pin_runs_one_job(tmp_path, makes, helper, version, mode, append):  # noqa: F811
    jobserver_peak.ninja_jobs(tmp_path, tmp_path / "log", sleep=0.1)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/ninja").symlink_to(jobserver_peak.client("ninja"))
    args = [*_below(tmp_path, "ninja"), "-j1", f"MAKEFLAGS+={append}"]
    peak, ran, _, vault = _run(
        tmp_path, f"{makes(version)}:{tmp_path}/bin", helper, args, "-j4 ", BST_TRACE_JOBSERVER_SUBPOOL=mode
    )
    assert (peak, ran, sorted(vault)) == (1, 8, sorted(b"abc"))


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
@pytest.mark.parametrize(
    "value", ["run -j4", "a -- -j3", "a\tb  c", "r --jobserver-auth=3,4 z", "1\\ -j2", "q\\", "1\nY=2"]
)
def test_a_value_that_spells_a_switch_is_the_callers(tmp_path, makes, helper, version, value):  # noqa: F811
    told = "".join("\\" + c if c in "\\ \t" else c for c in f"--eval=X={value}")
    text = JOB + "; printf '%s|%s' \"$$X\" \"$$Y\" > said"
    (tmp_path / "v.mk").write_text(f"export X Y\nall: ; {text}; echo \"$$MAKEFLAGS\" > flags\n")
    _, _, flags, _ = _run(tmp_path, makes(version), helper, ["-f", "v.mk", "-j1", "MAKEFLAGS+=-k"], f"-j4 {told} ")
    assert "fifo:" not in flags, flags
    got = (tmp_path / "said").read_text()
    assert got == ("1|2" if "\n" in value else f"{value}|")


#: MAKEFLAGS a recipe below the pin sets, and whether a make reads a width past 1 in it.
WIDTHS = {
    "-j 1": 0,
    "-j8 -j 1": 0,
    "-j01": 0,
    "-W -j8": 0,
    "-Ofoo -I/x/f -j8": 1,
    "X=a\\ -j8": 0,
    "X=1 -- Y=1 -j8": 0,
    "--eval=A=1\n-j8": 0,
    "-j 8": 1,
    "kj8": 1,
    "--jobs=8": 1,
    "-j": 1,
    " \tkj8": 1,
    "-j8 -j0": 1,
    "--old-file -j8": 0,
    "-j-1": 0,
}


@pytest.mark.parametrize("flags", WIDTHS)
def test_the_width_below_the_pin_is_the_one_make_reads(tmp_path, helper, flags):  # noqa: F811
    """The pool is named to a make that sets a width, never to one make itself runs serial."""
    assert ("jobserver" in _joined(tmp_path, helper, flags)) == bool(WIDTHS[flags])


@pytest.mark.parametrize("version", ["4.2.1", "4.3", "4.4.1"])
def test_a_joined_make_keeps_its_bundle_of_letters(tmp_path, makes, helper, version):  # noqa: F811
    """`MAKEFLAGS="$EXTRA nj4"`: a dry run stays one, with the pool's word behind the letters and not before them."""
    args = [*_below(tmp_path, "MAKEFLAGS=' nj4' $(MAKE) -f Top.mk SUB=1"), "-j1"]
    (tmp_path / "log").touch()
    assert _run(tmp_path, makes(version), helper, args)[1] == 0


def test_no_pool_that_is_gone_or_switched_off_is_named(tmp_path, helper):  # noqa: F811
    assert "jobserver" not in _joined(tmp_path, helper, "-j8", BGA_PIN_AUTH=f"fifo:{tmp_path}/gone")
    for mode, named in (("off", ""), ("ceiling", f"fifo:{tmp_path / 'vault'}")):
        _joined(tmp_path, helper, "", ["-j1"], pin=False, BST_TRACE_JOBSERVER_SUBPOOL=mode)
        assert (tmp_path / "pin").read_text() == named


def test_only_an_auth_word_is_dropped(tmp_path, helper):  # noqa: F811
    flags = "--jobserver-auth X=a\\ --jobserver-auth=3,4"
    assert _joined(tmp_path, helper, flags, ["-j1"], pin=False) == f"{flags} -j1"


def _joined(tmp_path, helper, flags, args=(), pin=True, **extra):  # noqa: F811
    """The MAKEFLAGS the wrapper hands a stand-in make; `pin` holds the BGA_PIN_AUTH beside it."""
    if not (tmp_path / "vault").exists():
        os.mkfifo(tmp_path / "vault")
        (tmp_path / "bin").mkdir()
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    said = f'printf %s "$MAKEFLAGS" > {tmp_path}/flags; printf %s "$BGA_PIN_AUTH" > {tmp_path}/pin'
    (tmp_path / "bin/make").write_text(f"#!/bin/sh\n{said}\n")
    (tmp_path / "bin/make").chmod(0o755)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, str(tmp_path / "bin")])
    auth = f"fifo:{tmp_path / 'vault'}"
    env.update(BGA_TOKEN=helper, MAKELEVEL="1", MAKEFLAGS=flags if pin else f"{flags} --jobserver-auth={auth}")
    if pin:
        env["BGA_PIN_AUTH"] = auth
    env.update(extra)
    try:
        subprocess.run(["make", *args], cwd=tmp_path, env=env, check=True, timeout=60)
    finally:
        os.close(fd)
    return (tmp_path / "flags").read_text()


def test_a_long_makeflags_costs_the_pin_one_pass(tmp_path, helper):  # noqa: F811
    """120 KB before the auth word took 6 s in dash and 13 s in bash while each cut re-read its head."""
    words = "-I/usr/include/foo " * (120 * 1024 // 19)
    start = time.monotonic()
    assert _joined(tmp_path, helper, words.strip(), ["-j1"], pin=False) == words + "-j1"
    assert time.monotonic() - start < 2
