"""UX-1857: the minted pool's books hold under every fault (design §4, J1-J4; the walk beside UX-1510's).

A FIFO vault of 3 (pool 4) and a ledger; make 4.3 (it mints a pipe, the vault an fd pair) or 4.4.1 (a fifo,
the vault `fifo:`) runs 8 jobs of 0.25 s at a forced -j8 under this tree's `jsgate.so`, traced from exec
(`tests/minted_fault.py`). Each seed is one cell: make SIGKILLed or held stopped 1.5 s after the spawn, between
seed bytes, mid-feed or inside the stop handshake, or SIGINTed there (4.4.1); the relay SIGKILLed between a parent
read and its row, or at a copy during the seed (one "is gone" line: UX-1926); the relay held STALL_S before the
stop byte, at its read, at its first read of the pool after it, or at its first write home (UX-1798: the line "did
not answer the stop" iff it was held past ANSWER_S before done closed); EFBIG on one ledger append; a remade
makefile (make re-execs); a nested mint. Seeds mix `ceiling` and `adaptive`. Every gate fd is closed once per open.
At quiescence (every descendant reaped):
- J1: the jobs' peak is at most the pool;
- J2: vault + open rows = the seed, less one for a SIGKILL between a read and its row; only a SIGKILLed relay
  or a refused release leaves a row open;
- J3: no `INTERNAL` line, make not killed ends 0 with every job run, and no plain job holds the vault or a pool past
  fd 2, less L (UX-2054);
- J4: each stop handshake ends within one tick plus make's own stall inside it (every stop the tracer held it
  in) plus the tree's run-queue wait (UX-2002), within ANSWER_S plus a tick when the relay was held; a spawn, a fork
  and the relay's exec, within EXEC_S.
UX-1910: a vault sampler (FIONREAD every 5 ms) holds running + free <= POOL at every sample, in every cell and in
the new ones: the relay sent TERM, INT or HUP mid-feed or at the stop byte (jobs log their end on a signal); the
nested shape's top or sub-make SIGKILLed; `wrap`, `relay 4 --` between the top make and its sub-make, clean, top or
sub-make SIGKILLed, and at a hard limit of 761 where the gate's L lands on fd 700 (UX-1942). relay_main's hand-off
to a detached holder under the capture's leak audit, killed in each window (breaker pass 4): the vault never past its
seed; a daemon holding L never holds the outer recipe, `| cat` included; the holder holds fds 0-5 alone.
UX-1911: `chain` (4.4.1 top > 4.3 mid > 4.4.1 inner) and `chain-wrap` (`relay 8 --` above mid), clean, with mid,
top or the wrapper SIGKILLed, and the race: R2 or R1 SIGSTOPped across mid's SIGKILL, continued before R1's stop or
after R1 left: J1 at every sample, no INTERNAL, the books whole. UX-2059: nested 4.2.1 (the gate alone, a pair auth)
and 4.3 with fds {0,1} or {0,1,2} closed, the sub relay SIGSTOPped across the top's stop: J2 holds.
"""

import array
import bisect
import contextlib
import fcntl
import itertools
import json
import os
import pathlib
import platform
import re
import resource
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import termios
import threading
import time

import minted_fault
import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.jobserver import controller
from tools.native_trace import prebuilt

pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(platform.machine() != "x86_64", reason="the ptrace fault walk reads x86_64 registers"),
]
SEED = b"abc"
MAKE_421 = nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"]
POOL = len(SEED) + 1
TICK_S = 0.010  # token.c's TICK_NS
EXEC_S = 0.5  # a fork and an exec, not a tick: 12.5 ms at most under 2x CPU overload
ANSWER_S = 1.0  # jsgate.c's ANSWER_MS
SLACK_S = 1.0  # UX-1859: make's start and its 8 serial jobs' shells over their 0.25 s each
LATE_S = 0.75  # the 8 jobs (0.25 s) and make's start, over the deadline: 0.5 s measured
END = 'echo "$$(date +%s.%N) -1" >> $(LOG)'  # UX-1910: a job a signal ends logs its end, so it never reads as running
FDS = "ls -l /proc/$$$$/fd > fds.$$$$ 2>/dev/null"  # UX-2054: every fd a plain job holds, by target
JOB = f'{FDS}; trap \'{END}; exit 1\' TERM INT HUP; echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.25 & wait $$!; {END}'
#: UX-3068: the top job ends first. A dead `+` line's orphans run on its slot, which the top make has back: one job over,
#: plain make's own, while a top job runs too
T0_FIRST = "sub: | t0\n"
SUB_KILL_S = 0.5  # a sub-make SIGKILLed with its 1 s jobs running
HELD_S = 3.0  # UX-2040: a stopped relay held past 2 * ANSWER_S while a recipe's orphan moves the pool
#: the orphan: a byte out of make's pool for 50 ms in each 100 for MOVE_S, past make's exit and the relay's hold
MOVE_S = 6.0
MOVER = f"""import os, re, time
auth = re.search(r"--jobserver-auth=(\\S+)", os.environ["MAKEFLAGS"]).group(1)
path = auth[5:] if auth.startswith("fifo:") else f"/proc/self/fd/{{auth.split(',')[1]}}"
pool = os.open(path, os.O_RDWR | os.O_NONBLOCK)
end, moved = time.monotonic() + {MOVE_S}, 0
while time.monotonic() < end:
    try:
        held = os.read(pool, 1)
    except BlockingIOError:
        held = b""
    time.sleep(0.05)
    moved += os.write(pool, held)
    time.sleep(0.05)
open("moved", "w").write(str(moved))
"""
KILLS = ({"sub": "in2.mk", "top": "-f in.mk"}, {"sub": "-f mid.mk", "top": "-f in.mk", "wrapper": "relay 8 --"})

MAKE_SITES = [
    ("after the spawn", ("send ctl +", 0)),
    ("between seed bytes 1", ("send ctl +", 1)),
    ("between seed bytes 4", ("send ctl +", 4)),
    ("between seed bytes 6", ("send ctl +", 6)),
    ("mid-feed 0", ("read pipe", 0)),
    ("mid-feed 2", ("read pipe", 2)),
    ("inside the stop", ("read done", 0)),
]
RELAY_SIGNALS = [  # UX-1910: the relay's tail feeds nothing and holds each token until its copy or L comes back
    *((f"{sig} mid-feed", ("read vault", 2), sig) for sig in ("SIGTERM", "SIGINT", "SIGHUP")),
    *((f"{sig} at the stop byte", ("read ctl .", 0), sig) for sig in ("SIGTERM", "SIGINT", "SIGHUP")),
]
RELAY_CELLS = [
    *((f"read-row {n}", ("write ledger acquire", n), "SIGKILL") for n in (0, 2)),
    *((f"copy {n}", ("write pool", n), "SIGKILL") for n in range(3)),  # UX-1926: a relay gone after its `r`
    ("held at the stop's read", ("read ctl .", 0), "stall"),  # UX-1798: make answers itself after ANSWER_S
    ("held reading its copies back", ("stop read pool", 0), "stall"),
    ("held at its first write home", ("stop write vault", 0), "stall"),  # done already closed: no wait
    *((f"EFBIG append {n}", ("write ledger ", n), "fsize") for n in range(6)),
    ("EFBIG on the attached append", ("write ledger attached", 0), "fsize"),  # UX-1856: J2 refused,
    ("SIGKILL before the attached row", ("write ledger attached", 0), "SIGKILL"),  # or never written
    ("SIGKILL before its r", ("write done", 0), "SIGKILL"),  # UX-1859: make on its own slot, the gate closed
    ("SIGKILL after r, copies idle", ("read ctl .", 0), "SIGKILL"),  # the count is the gate's, not the pool's
    ("SIGKILL inside the stop", ("stop read pool", 0), "SIGKILL"),
]
CELLS = [
    *(("plain", "make", name, site, kind) for name, site in MAKE_SITES for kind in ("SIGKILL", "stall")),
    *(("plain", "relay", name, site, kind) for name, site, kind in RELAY_CELLS),
    ("plain", "make", "relay held before the stop byte", ("send ctl .", 0), "relaystop"),
    ("mover", "make", "relay held 3 s while the pool moves", ("send ctl .", 0), f"relaystop {HELD_S}"),
    ("plain", None, "clean", None, None),
    ("remade", None, "remade", None, None),
    ("remade", "make", "remade, the second seed", ("send ctl +", 9), "stall"),
    ("remade", "make", "remade, inside the first stop", ("read done", 0), "SIGKILL"),
    ("nested", None, "nested", None, None),
    ("nested", "relay", "nested, read-row 1", ("write ledger acquire", 1), "SIGKILL"),
    ("nested", "make", "nested, top mid-feed", ("read pipe", 2), "SIGKILL"),
    ("nested", "sub", "nested, its sub-make", None, "SIGKILL"),
    *(("plain", "relay", name, site, kind) for name, site, kind in RELAY_SIGNALS),
    ("wrap", None, "wrap", None, None),  # UX-1910: `relay 4 --` between the top make and its sub-make
    ("wrap", "make", "wrap, top mid-feed", ("read pipe", 2), "SIGKILL"),
    ("wrap", "sub", "wrap, its sub-make", None, "SIGKILL"),
    ("wrap", "top", "wrap at soft 761, top", None, "SIGKILL"),  # UX-1942: the gate's fds below 900, L on 700
]
SEEDS = [(version, *cell) for cell in CELLS for version in ("4.3", "4.4.1")]
SEEDS += [("4.4.1", "plain", "make", "inside the stop", ("read done", 0), "SIGINT")]  # its handler closes the pool
#: UX-1911: 4.4.1 top -j8 > `+` line (`chain-wrap`: `$BGA_TOKEN relay 8 --`) > 4.3 mid by path -j8 > 4.4.1 inner by
#: path, mid's relay R2 fed from P1 or relay_main's pipe; mid, top or the wrapper SIGKILLed with inner's jobs running
SEEDS += [
    ("4.4.1", "chain-wrap", w, f"chain-wrap{f', {w} SIGKILLed' if w else ''}", None, w and "SIGKILL")
    for w in (None, "sub", "top", "wrapper")
]
SEEDS += [
    ("4.4.1", "chain", w, f"chain{f', {w} SIGKILLed' if w else ''}", None, w and "SIGKILL")
    for w in (None, "sub", "top")  # no `wrapper`: the plain chain runs no `relay 8 --` above mid
]
#: the race (Motivation): R2 (`1:`, the second attach relay) or R1 (`0:`) SIGSTOPped at 0.4 s, mid SIGKILLed at
#: 0.45 s, the relay continued at 0.7 s (before R1's stop) or 4 s (2 s and more after R1 left)
STOPPED = {
    "R2 held past R1's exit": ("1:relay --attach", 4.0),
    "R2 continued before R1's stop": ("1:relay --attach", 0.7),
    "R1 held across top's stop": ("0:relay --attach", 3.0),
}
SEEDS += [
    ("4.4.1", shape, "sub", f"{shape}, {held}", None, "SIGKILL")
    for shape in ("chain", "chain-wrap")
    for held in STOPPED
]

#: UX-2059 J2: stdio closed, the nested sub-make's relay (`1:`) SIGSTOPped at 0.4 s and continued past the top's stop
HELD_SUB = "the sub relay held across the top's stop"
SEEDS += [
    (version, "nested", "sub", f"nested, {closed} closed, {HELD_SUB}", None, "SIGSTOP")
    for version in ("4.2.1", "4.3")
    for closed in ("0,1", "0,1,2")
]


def _closed(name):
    """The stdio fds a seed's make starts with closed."""
    found = re.search(r"([0-9,]+) closed", name)
    return tuple(int(fd) for fd in found[1].split(",")) if found else ()


def _timed(shape, whom, name):
    """The driver's timed kills: a STOPPED cell's stop, mid's SIGKILL and the continue, or one SIGKILL."""
    if name.endswith(HELD_SUB):
        return [["1:relay --attach", 0.4, "SIGSTOP"], ["1:relay --attach", 4.0, "SIGCONT"]]
    if whom == "R1":
        return [["0:relay --attach", SUB_KILL_S]]
    held = next((STOPPED[h] for h in STOPPED if name.endswith(h)), None)
    if held:
        relay, cont = held
        return [[relay, 0.4, "SIGSTOP"], ["-f mid.mk", 0.45], [relay, cont, "SIGCONT"]]
    # UX-3065: the top make is up long before its sub-make's recipe has run; a SIGCONT is a wait and nothing more.
    sub = [["in2.mk", SUB_KILL_S, "SIGCONT"]] if whom == "top" and shape in ("nested", "wrap") else []
    return [*sub, [KILLS[shape.startswith("chain")][whom], SUB_KILL_S]] if whom in ("sub", "top", "wrapper") else []


@pytest.fixture(scope="module")
def gate(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("jsgate") / "jsgate.so"
    built = subprocess.run(prebuilt.jsgate_argv(cc, str(out)), capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out)


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    """UX-1856: the gate runs after the hook, as the shim loads them; the 4.3 pin's glibc 2.34 refuses a hook built
    here (GLIBC_2.38), so 4.3 runs the gate alone."""
    out = tmp_path_factory.mktemp("hook")
    tracer.compile_hook(str(out))
    return str(out / "hook.so")


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module")
def makes(tmp_path_factory):
    """{version: a directory whose `make` is that version}: each a staged pin's shim, argv[0] `make`."""
    dirs = {}
    for version, store in (
        ("4.2.1", MAKE_421),
        ("4.3", jobserver_peak.MAKE_43),
        ("4.4.1", compat_clients.PINS["make"][0]),
    ):
        shim = pathlib.Path(jobserver_peak.pinned_make(store))
        assert store in shim.read_text(), shim
        dirs[version] = tmp_path_factory.mktemp(f"make-{version}")
        (dirs[version] / "make").write_text(shim.read_text().replace('--argv0 "$0"', "--argv0 make"))
        (dirs[version] / "make").chmod(0o755)
    return dirs


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf)
    return buf[0]


def _rows(ledger):
    """The relay rows that landed whole."""
    rows = []
    for line in ledger.read_text().splitlines() if ledger.exists() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return [r for r in rows if r.get("tool") == "make-relay"]


def _open_rows(rows):
    """acquire less release."""
    return sum(r["tokens"] * {"acquire": 1, "release": -1}.get(r["event"], 0) for r in rows)


#: UX-1856: a relay that ran to its end names its make once: the remade make's two images; the nested mint's two
#: makes, the sub-make's relay fed from the top make's pool (a copy, whose token rows stay off the ledger)
ATTACHED = {
    "plain": 1,
    "remade": 2,
    "nested": 2,
    "wrap": 1,
    "chain-wrap": 1,
    "chain": 2,
}  # relay_main books nothing for its copy; the plain chain's R2 names its make (UX-1856)


def _chain(work, log, makes, wrap):
    """UX-1911's chain: top `sub t0`, mid `inner m0` forcing -j8, inner 6 jobs of 1 s; 8 jobs."""
    job = JOB.replace("sleep 0.25", "sleep 1")
    inner = " ".join(f"s{i}" for i in range(6))
    (work / "in2.mk").write_text(f"LOG := {log}\nall: {inner}\n{inner}: ; @{job}\n.PHONY: all {inner}\n")
    run = f"{makes['4.4.1'] / 'make'} -f in2.mk --no-print-directory"
    (work / "mid.mk").write_text(f"LOG := {log}\nall: inner m0\nm0: ; @{JOB}\ninner: ; +@{run}\n.PHONY: all inner m0\n")
    mid = f"{'$$BGA_TOKEN relay 8 -- ' if wrap else ''}{makes['4.3'] / 'make'} -f mid.mk --no-print-directory -j8"
    (work / "in.mk").write_text(f"LOG := {log}\nall: sub t0\nt0: ; @{JOB}\nsub: ; +@{mid}\n.PHONY: all sub t0\n")
    return log, 8


def _makefiles(work, shape, killed=False, fifo=False):
    """The shape's makefiles; `killed`, its sub-make first, its jobs 1 s and one top job, so SUB_KILL_S finds the
    sub-make's jobs running on the top pool's copies;
    `fifo`, the wrap's relay offers fd 700 (UX-1942), exec'd so no shell holds L past it."""
    log = work / "jobs.log"
    if shape == "orphan":  # UX-2040: a `+` recipe leaves `sleep 4 &` holding both pool ends
        (work / "in.mk").write_text("all: ; +@(sleep 4 </dev/null >/dev/null 2>&1 &)\n.PHONY: all\n")
        return log, 0
    names = " ".join(f"t{i}" for i in range(1 if killed else 8))
    top, tail, extra, first = "", "", "", ""
    if shape == "mover":
        (work / "mover.py").write_text(MOVER)
        extra, tail = " mover", f"mover: ; +@({sys.executable} mover.py </dev/null >/dev/null 2>&1 &)\n"
    if shape == "remade":
        top, tail = "include inc.mk\n", "inc.mk: ; @echo 'X := 1' > $@\n"
    if shape in ("nested", "wrap"):
        extra, first = ("", "sub ") if killed else (" sub", "")
        run = "$(MAKE) -f in2.mk --no-print-directory" + (" -j8" if shape == "nested" else "")
        wrap = "readlink /proc/self/fd/700 > at700; exec $$BGA_TOKEN relay 4 --style fifo -- " if fifo else ""
        wrap = wrap or "$$BGA_TOKEN relay 4 -- "
        tail = f"sub: ; +@{wrap if shape == 'wrap' else ''}{run}\n"
        sub = " ".join(f"s{i}" for i in range(6))
        job = JOB.replace("sleep 0.25", "sleep 1") if killed else JOB
        (work / "in2.mk").write_text(f"LOG := {log}\nall: {sub}\n{sub}: ; @{job}\n.PHONY: all {sub}\n")
    (work / "in.mk").write_text(
        f"{top}LOG := {log}\nall: {first}{names}{extra}\n{names}: ; @{JOB}\n.PHONY: all {names}\n{tail}"
    )
    return log, (1 if killed else 8) + (6 if shape in ("nested", "wrap") else 0)


class Sampler:
    """UX-1910: the vault's FIONREAD every 5 ms, stamped before and after; `worst(log)` is max(running + free) over
    the samples, running the fewest jobs at any instant of the read: one that starts or ends inside it may hold the
    token the read saw (UX-3068)."""

    def __init__(self, fd):
        self.fd, self.samples, self.stop = fd, [], threading.Event()
        self.thread = threading.Thread(target=self.run)

    def run(self):
        while not self.stop.is_set():
            before, free = time.time(), _readable(self.fd)
            self.samples.append((before, time.time(), free))
            time.sleep(0.005)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()

    def worst(self, log):
        events = sorted(
            (float(a), int(b))
            for a, b in (line.split() for line in (log.read_text().splitlines() if log.exists() else []))
        )
        times, running = [t for t, _ in events], [0, *itertools.accumulate(d for _, d in events)]
        return max(
            (
                min(running[bisect.bisect_right(times, before) : bisect.bisect_right(times, after) + 1]) + free
                for before, after, free in self.samples
            ),
            default=0,
        )


def _no_disk():
    """A tmpfs for what a handshake reads or writes, its FIFOs, ledger and stderr: UX-2697, UX-4183, one byte through a
    FIFO waited 119 ms on a busy disk, which is no wait on the relay. None where this host has no writable one."""
    return "/dev/shm" if os.access("/dev/shm", os.W_OK | os.X_OK) else None


def run_cell(tmp_path, makes, helper, preload, version, shape, whom, site, kind, mode, name="", direct=None):
    """One seed to quiescence: (driver result, relay log, jobs log, jobs expected, vault bytes, ledger rows, stderr);
    `whom` "R1", audited for leaks too, the vault bytes those once the sandbox is gone."""
    work = tmp_path / "work"
    work.mkdir()
    quick = pathlib.Path(tempfile.mkdtemp(prefix="bga-minted-", dir=_no_disk()))
    vault_path = quick / "fifos" / "vault"
    vault_path.parent.mkdir()
    os.mkfifo(vault_path)
    (tmp_path / "vault").symlink_to(vault_path)  # the name outlives the FIFO: `_held_pool` reads it
    ledger = quick / "ledger.jsonl"
    vault = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(vault, SEED)
        st = os.fstat(vault)
        if shape.startswith("chain"):
            log, jobs = _chain(work, work / "jobs.log", makes, shape == "chain-wrap")
        else:
            log, jobs = _makefiles(work, shape, whom in ("sub", "top"), "761" in name)
        if whom in ("sub", "wrapper") and kind == "SIGKILL":
            with (work / "in.mk").open("a") as makefile:
                makefile.write(T0_FIRST)
        relay_log = tmp_path / "relay.json"
        env = jobserver_peak.clean_env((direct or {}).get("path") or [makes[version]])
        for var in [n for n in env if n.startswith(("BST_TRACE_", "BGA_")) or n == "LD_PRELOAD"]:
            env.pop(var)
        env.update(
            LD_PRELOAD=preload,
            BST_TRACE_LOG=str(tmp_path / "plane2.log"),
            BST_TRACE_INVOCATION="7211",
            BGA_TOKEN=helper,
            BST_TRACE_JOBSERVER_LEDGER=str(ledger),
            BST_TRACE_JOBSERVER_AUDITED="1",
            BST_TRACE_JOBSERVER_POOL=f"{st.st_dev}:{st.st_ino}",
            BST_TRACE_JOBSERVER_SUBPOOL=mode,
            TMPDIR=str(vault_path.parent),  # make's own FIFO is made there
            MAKE_TMPDIR=str(vault_path.parent),  # make reads it before TMPDIR
        )
        if direct:  # UX-2040: make untraced; `token` the relay's stand-in, `width` its -j, `noproc`, `pair` its auth
            body = {
                "refused": 'echo "bga: make-relay: cannot attach to x" >&2; exit 2',
                "late": f'sleep 1.5; exec {helper} "$@"',
                "slow": f'case " $* " in *" --attach "*) sleep 1.5 ;; esac; exec {helper} "$@"',  # UX-1859
                "emfile": f'[ "$1" != gate ] || ulimit -n 3; exec {helper} "$@"',  # the probe's pipe2
            }
            if direct.get("token"):
                env["BGA_TOKEN"] = str(tmp_path / "token")
                (tmp_path / "token").write_text(f"#!/bin/sh\n{body[direct['token']]}\n")
                (tmp_path / "token").chmod(0o755)
        for var, value in (direct or {}).get("env", {}).items():  # UX-1859: None unsets
            env.pop(var) if value is None else env.__setitem__(var, value)
        if whom == "relay":  # the relay through ptrace: a python start before its exec
            env.update(BGA_TOKEN=minted_fault.relay_script(str(tmp_path / "bga-token")), BGA_WALK_HELPER=helper)
            env["BGA_WALK_RELAY"] = json.dumps(
                {
                    "site": site,
                    "kind": kind,
                    "claim": str(tmp_path / "claim"),
                    "log": str(relay_log),
                    "ledger": str(ledger),
                }
            )
        spec = {
            "argv": (direct or {}).get("argv")
            or [
                str(makes[version] / "make"),
                "-f",
                "in.mk",
                "--no-print-directory",
                f"-j{(direct or {}).get('width', 8)}",
            ],
            "flags": (direct or {}).get("flags"),
            "env": env,
            "cwd": str(work),
            "vault": str(vault_path),
            "pair": (direct or {}).get("pair", version in ("4.2.1", "4.3")),
            "shut": _closed(name),
            "direct": bool(direct),
            "noproc": (direct or {}).get("noproc", False),
            "noexec": (direct or {}).get("noexec"),
            **({"limit": 150} if direct else {}),
            "stderr": str(quick / "stderr"),
            "site": site if whom == "make" else None,
            "kind": kind if whom == "make" else None,
            "kills": _timed(shape, whom, name),
            "nofile": 761 if "761" in name else (direct or {}).get("nofile"),
        }
        with contextlib.ExitStack() as stack:
            if whom == "R1":
                audit = stack.enter_context(Audit(ledger, vault, tmp_path / "no-psi"))
                env["BST_TRACE_INVOCATION"] = str(audit.sandbox.pid)
            sampler = stack.enter_context(Sampler(vault))
            result = minted_fault.drive(spec)
        back = audit.after if whom == "R1" else _readable(vault)
        result["worst"] = sampler.worst(log)
    finally:
        os.close(vault)
        shutil.copytree(quick, tmp_path, dirs_exist_ok=True, ignore=lambda *_: ["fifos"])  # where the clauses read them
        shutil.rmtree(quick)
    relay = json.loads(relay_log.read_text()) if relay_log.exists() else None
    rows, err = _rows(tmp_path / "ledger.jsonl"), (tmp_path / "stderr").read_text(errors="replace")
    return result, relay, log, jobs, back, rows, err


def test_no_file_that_a_handshake_waits_on_is_on_a_disk(tmp_path, makes, helper, hook, gate, monkeypatch):
    """UX-4183: J4's bound is 10 ms, and a disk's journal may hold one read of a FIFO for longer."""
    asked, drive = [], minted_fault.drive
    monkeypatch.setattr(minted_fault, "drive", lambda spec: asked.append(spec) or drive(spec))
    run_cell(tmp_path, makes, helper, f"{hook} {gate}", "4.4.1", "plain", None, None, None, "ceiling")
    (spec,) = asked
    env = spec["env"]
    waited = [spec["vault"], spec["stderr"], env["BST_TRACE_JOBSERVER_LEDGER"], env["TMPDIR"], env["MAKE_TMPDIR"]]
    assert [path for path in waited if not path.startswith(f"{_no_disk() or tempfile.gettempdir()}/bga-minted-")] == []
    (tmp_path / "work" / "fds.0").write_text(f"l-wx 1 root root 64 Jan 1 00:00 7 -> {spec['vault']}\n")
    held = _held_pool(tmp_path / "work", tmp_path / "vault", [])
    assert held == {"fds.0": [(7, spec["vault"])]}, "a job that holds the moved vault is not seen"


def _held_pool(work, vault, rows, pipes=True):
    """{job: fds} of each plain job's fds past 2 naming the vault, a pool a relay row names (`subpool`, make's pipe;
    not when `pipes` is off) or a GNU make FIFO; L, the gate's one inheritable fd (UX-1910), is none of them."""
    pools = {
        os.path.realpath(vault),
        *(f"pipe:[{r['subpool'].split(':')[1]}]" for r in rows if pipes and r.get("subpool")),
    }
    out = {}
    for rec in sorted(work.glob("fds.*")):
        links = re.finditer(r" (\d+) -> (.*)", rec.read_text(errors="replace"))
        held = [(int(m[1]), m[2]) for m in links if int(m[1]) > 2 and (m[2] in pools or "GMfifo" in m[2])]
        if held:
            out[rec.name] = held
    return out


def _closed_twice(events):
    """Each fd at 900 and up a close found already closed: once per open is none."""
    state, twice = {}, []
    for label, _, _, ret, *_ in events:
        if label == "dupfd" and ret is not None and ret >= minted_fault.FD_FLOOR:
            state[ret] = "open"
        elif label.startswith("close "):
            fd = int(label.split()[1])
            if fd == 0xFFFFFFFF:  # -1, which the hook asks of a filter before its own close: no descriptor
                continue
            if state.get(fd) == "shut" or ret == -9:  # EBADF
                twice.append(fd)
            state[fd] = "shut"
    return twice


def _queued(before, after, relay):
    """The tree's run-queue seconds between two readings, plus a traced relay's own when it was reaped between."""
    late = relay and relay.get("queued") is not None and str(relay["pid"]) in before and str(relay["pid"]) not in after
    return minted_fault.share(before, after) + (relay["queued"] - before[str(relay["pid"])] if late else 0.0)


def _windows(events, relay=None):
    """(name, seconds waited, seconds make was held, run-queue seconds) of each gate wait: socketpair to the first
    ctl `+`, ctl `.` to the close that follows its wait; held is every stop the tracer kept make in, a stall
    included; the run queue is the driver tree's, the scheduler's share of either wait (UX-2002, UX-2184)."""
    out, opened = [], None
    for label, t0, _, _, held0, _, q0, _ in events:
        if label == "socketpair":
            opened = ("spawn", t0, held0, q0)
        elif label == "send ctl +" and opened and opened[0] == "spawn":  # UX-2184: the spawn's run queue too
            out.append((opened[0], t0 - opened[1], held0 - opened[2], _queued(opened[3], q0, relay)))
            opened = None
        elif label == "send ctl .":
            opened = ("stop", t0, held0, q0)
        elif label.startswith("close ") and opened and opened[0] == "stop":  # the wait over, ctl closes
            out.append((opened[0], t0 - opened[1], held0 - opened[2], _queued(opened[3], q0, relay)))
            opened = None
    return out


def _slow(result, what):
    """UX-2697, UX-3295: make's own calls over `SLOW_S` from the first `what` window on, and what each relay was in
    for as long while make waited."""
    opener = "send ctl ." if what == "stop" else "socketpair"
    since = next(event[1] for event in result["events"] if event[0] == opener)
    calls = [(call, round(t1 - t0, 4)) for call, t0, t1 in result["slow"] if t0 >= since][:12]
    relays = [(*row[:2], round(row[3] - row[2], 4)) for row in result["relays"] if row[2] >= since]
    relays = [row for row in relays if row[2] >= minted_fault.SLOW_S][:12]
    return f"its calls over 15 ms from there: {calls}; its relays' states as long, while it waited: {relays}"


def _j4(cell, result, relay, unanswered):
    """Every wait of make's in the gate is short: its own stalls and the tree's run queue taken off."""
    for what, waited, held, queued in _windows(result["events"], relay):
        bound = (ANSWER_S + TICK_S if unanswered else TICK_S) if what == "stop" else EXEC_S
        assert waited - held - queued <= bound, (
            f"{cell}: J4, make waited {waited:.4f} s in the {what}, {held:.4f} s its own stall, "
            f"{queued:.4f} s its tree on a run queue; {_slow(result, what)}"
        )


@pytest.mark.parametrize("seed", range(len(SEEDS)), ids=[f"{s[0]}-{s[3]}-{s[5] or ''}".rstrip("-") for s in SEEDS])
def test_a_seeded_fault_leaves_the_minted_pools_books_whole(tmp_path, makes, helper, hook, gate, seed):
    version, shape, whom, name, site, kind = SEEDS[seed]
    mode = ("ceiling", "adaptive")[(seed + seed // 4) % 2]
    result, relay, log, jobs, vault, rows, err = run_cell(
        tmp_path,
        makes,
        helper,
        gate if version in ("4.2.1", "4.3") or shape.startswith("chain") else f"{hook} {gate}",
        version,
        shape,
        whom,
        site,
        kind,
        mode,
        name,
    )
    if "761" in name:  # the gate's one inheritable fd, high() past 697-699
        at700 = (tmp_path / "work" / "at700").read_text().strip()
        assert at700.startswith("pipe:["), f"{name}: fd 700 in the `+` line is {at700!r}, not L"
    open_rows = _open_rows(rows)
    cell = f"{version} {name} {kind or ''} ({mode})"
    assert not (result["hung"] or result["watchdog"]), f"{cell}: never quiesced: {result['hung']}\n{err}"
    scheduled = _timed(shape, whom, name)  # UX-1911: every timed kill and the SIGCONT matched a process
    landed = [kill[2] for kill in result.get("killed", [])]
    applied = result["fault"] if whom == "make" else relay and relay["fault"]
    applied = (len(landed) == len(scheduled) and all(landed)) if whom in ("sub", "top", "wrapper") else applied
    assert whom is None or applied, f"{cell}: the fault never landed; sites {(relay or result)['sites']}"
    peak, ran, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    assert running == 0, f"{cell}: a job never ended"
    closed = whom == "relay" and site == ("write done", 0)  # UX-1859: the gate fails closed, make on its own slot
    assert (peak == 1) if closed else (peak <= POOL), (
        f"{cell}: J1, the jobs peaked at {peak} under a pool of {POOL}\n{err}"
    )
    assert not closed or err.count("runs on its own slot") == 1, f"{cell}: the gate said {err}"
    if whom in ("sub", "wrapper") and kind == "SIGKILL":
        first = [line.split()[1] for line in log.read_text().splitlines()[:2]]
        assert first == ["+1", "-1"], f"{cell}: the top job ran on beside its sub-make"
    assert result["worst"] <= POOL, f"{cell}: J1, running + free reached {result['worst']} under {POOL}\n{err}"
    lost = int(whom == "relay" and kind == "SIGKILL" and site[0] == "write ledger acquire")  # read, no row yet
    assert vault + open_rows == len(SEED) - lost, f"{cell}: J2, vault {vault} + open rows {open_rows}\n{err}"
    if not (whom == "relay" and kind in ("SIGKILL", "fsize")):
        assert open_rows == 0, f"{cell}: J2, a relay that ran to its end left {open_rows} rows open\n{err}"
    assert "INTERNAL" not in err, f"{cell}: J3\n{err}"
    relayed = shape == "wrap" and version == "4.3"  # residual: `relay 4 --` hands its child 4.3's own pipe, unnamed
    held = _held_pool(tmp_path / "work", tmp_path / "vault", rows, pipes=not relayed)
    assert not held, f"{cell}: J3, a plain job holds the pool: {held}"
    killed = whom in ("make", "sub", "top", "wrapper") and kind in ("SIGKILL", "SIGINT")
    if not killed:
        assert (result["rc"], len(ran)) == (0, jobs), f"{cell}: J3, rc {result['rc']}, {len(ran)} of {jobs} jobs\n{err}"
    gone = err.count(" is gone; make ")
    if whom == "relay" and site[0] == "write pool":
        assert gone == 1, f"{cell}: the relay's death said {gone} times\n{err}"
    signalled = whom == "relay" and kind in ("SIGTERM", "SIGINT", "SIGHUP")  # out at held 0, make running on
    assert gone <= (whom == "relay" and (kind == "SIGKILL" or signalled)), f"{cell}: a live relay was said gone\n{err}"
    assert not _closed_twice(result["events"]), f"{cell}: a gate fd closed twice: {_closed_twice(result['events'])}"
    unanswered = (kind or "").startswith("relaystop") or (
        whom == "relay" and kind == "stall" and site[0] != "stop write vault"
    )
    unanswered = unanswered or name.endswith("R1 held across top's stop")
    unanswered = unanswered or (name.endswith(HELD_SUB) and 2 not in _closed(name))  # the sub-make's line, on fd 2
    if signalled:  # at the stop byte the stop is read first, and the signal is the re-raise alone
        said = err.count(f"bga: make-relay: signal {getattr(signal, kind).value}: feeding stops; ")
        assert said == (site[0] == "read vault"), f"{cell}: the caught signal said {said} times\n{err}"
    if shape == "mover":  # the pool moved through the relay's hold: 2 * ANSWER_S at one byte per 100 ms
        moved = int((tmp_path / "work" / "moved").read_text())
        assert moved > 2 * ANSWER_S / 0.1, f"{cell}: the orphan moved the pool {moved} times\n{err}"
    said = err.count("did not answer the stop in 1000 ms")
    assert said == unanswered, f"{cell}: 'did not answer' said {said} times\n{err}"
    attached = [r for r in rows if r["event"] == "attached"]
    if whom is None:
        assert len(attached) == ATTACHED[shape] and {r["width"] for r in attached} == {8}, f"{cell}: {attached}"
        if version != "4.3" and not shape.startswith(
            "chain"
        ):  # under the hook (4.4.1): each make the gate fed is inside
            escapes = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"), str(tmp_path / "ledger.jsonl"))
            assert escapes == {}, f"{cell}: J5, {escapes}"
    windows = _windows(result["events"], relay)
    if not killed and kind != "SIGKILL" and not gone:  # a relay gone is sent no stop byte
        assert "stop" in [w[0] for w in windows], f"{cell}: J4, no stop handshake was seen: {result['events'][:8]}"
    _j4(cell, result, relay, unanswered)


@pytest.mark.parametrize(
    "whom, site, kind, state",
    [("relay", "stop read pool", "stall 0.3", "t in read"), ("make", "send ctl .", "relaystop 0.3", "T")],
    ids=["one call", "stopped"],
)
def test_a_red_stop_bound_names_what_the_relay_was_in(tmp_path, makes, helper, hook, gate, whom, site, kind, state):
    """UX-3295: the relay held inside the stop, make with no slow call of its own: the message says where it was, for
    the whole stall but what the driver says it did not see and one unnamed gap under `SLOW_S` at either end."""
    preload = f"{hook} {gate}"
    result, relay, *_ = run_cell(tmp_path, makes, helper, preload, "4.4.1", "plain", whom, (site, 0), kind, "ceiling")
    with pytest.raises(AssertionError, match=r"J4, make waited .* in the stop") as red:
        _j4("held", result, relay, unanswered=False)
    held = re.search(rf"\('relay [0-9]+', '{state}[^']*', ([0-9.]+)\)", str(red.value))
    blind = sum(float(s) for s in re.findall(r"\('the driver', 'did not run', ([0-9.]+)\)", str(red.value)))
    assert held and float(held[1]) + blind >= 0.3 - 2 * minted_fault.SLOW_S, str(red.value)


@pytest.mark.parametrize("shape", ["chain", "chain-wrap"])
def test_a_dead_relays_tokens_wait_for_its_sandbox(tmp_path, makes, helper, gate, shape):
    """UX-2043: the top's relay SIGKILLed with the inner make's jobs on its copies: the audit pays it, whole, once the
    sandbox is gone, never beside them."""
    result, _, log, _, vault, rows, err = run_cell(
        tmp_path, makes, helper, gate, "4.4.1", shape, "R1", None, "SIGKILL", "ceiling", f"{shape}, R1 SIGKILLed"
    )
    assert not (result["hung"] or result["watchdog"]) and result["killed"][0][2] == 1, f"{shape}: {result}\n{err}"
    assert result["worst"] <= POOL, f"{shape}: J1, running + free reached {result['worst']} under {POOL}\n{err}"
    leaked = [r["tokens"] for r in rows if r["event"] == "leaked"]
    assert sum(leaked) == _open_rows(rows) > 0, f"{shape}: the relay died holding nothing, or was not paid: {rows}"
    assert vault == len(SEED), f"{shape}: the vault holds {vault} once the sandbox is gone\n{err}"
    ended = max(float(line.split()[0]) for line in log.read_text().splitlines() if line.endswith("-1"))
    assert min(r["t"] for r in rows if r["event"] == "leaked") > ended, f"{shape}: paid while a job ran: {rows}"


# UX-2040: make's exit count is its seed past the pipe's 65536, and a make whose relay never attached runs its own
WIDTHS = [(f"-j{w}", "plain", {"width": w}) for w in (65537, 65538, 70000, 4194304)]
UNGATED = [
    ("no /proc, fifo:", "plain", {"noproc": True, "pair": False}),
    ("no /proc, N,N: no relay, no line, make's own seed", "plain", {"noproc": True, "pair": True, "said": 0}),
    ("refused at attach", "plain", {"token": "refused"}),
    ("r held 1.5 s, alive past the deadline", "plain", {"token": "late"}),
]
ORPHAN = ("a recipe's orphan holds both pool ends", "orphan", {})
WHOLE = [(v, *c) for c in WIDTHS for v in ("4.3", "4.4.1")] + [("4.3", *ORPHAN)]
FAILED = [(v, *c) for c in UNGATED for v in ("4.3", "4.4.1") if not (v == "4.3" and c[2].get("pair") is False)]


@pytest.mark.parametrize("version, name, shape, direct", WHOLE + FAILED, ids=[f"{c[0]}-{c[1]}" for c in WHOLE + FAILED])
def test_a_pool_past_the_pipes_capacity_or_never_attached_counts_its_seed(
    tmp_path, makes, helper, hook, gate, version, name, shape, direct
):
    result, relay, log, jobs, vault, rows, err = run_cell(
        tmp_path, makes, helper, gate if version == "4.3" else f"{hook} {gate}", version, shape, None, None, None,
        "adaptive", direct=direct,
    )  # fmt: skip
    cell = f"{version} {name}"
    peak, ran, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    assert not (result["hung"] or result["watchdog"]), f"{cell}: never quiesced: {result['hung']}\n{err}"
    assert "INTERNAL" not in err and result["rc"] == 0, f"{cell}: rc {result['rc']}\n{err}"
    assert (len(ran), running) == (jobs, 0), f"{cell}: {len(ran)} of {jobs} jobs, {running} unended\n{err}"
    open_rows = _open_rows(rows)
    assert (vault, open_rows) == (len(SEED), 0), f"{cell}: vault {vault}, open rows {open_rows}\n{err}"
    said = err.count("bga: jsgate:")
    if (version, name, shape, direct) in FAILED:  # UX-1859: past identity the gate fails closed, make on its own slot
        closed = direct.get("said", 1)
        assert said == closed and (peak == 1 if closed else peak > POOL), (
            f"{cell}: said {said}, peak {peak} (closed: make's own slot; the gate out: make's own seed of 8)\n{err}"
        )
        late = direct.get("token") == "late"  # a refusal is answered at once; only a late `r` costs the deadline
        bound = (ANSWER_S + LATE_S if late else ANSWER_S) + (jobs * 0.25 + SLACK_S if closed else 0)
        assert result["elapsed"] < bound, f"{cell}: make took {result['elapsed']:.2f} s, bound {bound}"
        assert direct.get("said", 1) or not rows, f"{cell}: a relay ran: {rows}"
    elif shape == "orphan":
        assert result["elapsed"] < 3, f"{cell}: make waited {result['elapsed']:.2f} s for an orphan (plain 4.3: 4 s)"
    else:
        attached = [r for r in rows if r["event"] == "attached"]
        assert said == 0 and peak <= POOL, f"{cell}: said {said}, peak {peak}\n{err}"
        full = min(direct["width"], 999999)  # token.c: 1 + make's N-1 seed bytes, capped at CAP_MAX
        assert [r["width"] for r in attached] == [full], f"{cell}: the relay's width, a full seed {full}: {attached}"


class Audit:
    """The capture's own leak audit (`PoolController.audit_leaks`) every 20 ms; `sandbox` is the pid its relays name
    as their invocation, ended with every client of the cell; `after` is what the vault holds once it is gone."""

    def __init__(self, ledger, vault, psi):
        paths = {"cpu": str(psi), "memory": str(psi), "seed": len(SEED)}
        self.pool = controller.PoolController(vault, POOL, POOL, str(ledger), paths)
        self.vault, self.after, self.stop = vault, None, threading.Event()
        self.thread = threading.Thread(target=self.run)

    def run(self):
        while not self.stop.wait(0.02):
            self.pool.audit_leaks()

    def __enter__(self):
        self.sandbox = subprocess.Popen(["sleep", "600"])
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        self.pool.audit_leaks()  # one pass more with the sandbox up: it pays no relay
        self.sandbox.kill()
        self.sandbox.wait()
        self.pool.audit_leaks()
        self.after = _readable(self.vault)


def relay_main_cell(tmp_path, helper, make, recipe="", mode="drive", extra_env=None, **spec):
    """`relay 4 -- make` (4.4.1, 8 jobs of 1.2 s and `recipe` beside them) on a vault of 3, audited and audited for
    leaks, make SIGKILLed at 0.4 s unless `spec` says: (driver result, max(running + free), max vault, vault once
    the sandbox is gone, ledger rows)."""
    work, vault_path, ledger = tmp_path / "work", tmp_path / "vault", tmp_path / "ledger.jsonl"
    work.mkdir()
    log = work / "jobs.log"
    names = " ".join(f"t{i}" for i in range(8))
    job = JOB.replace("sleep 0.25", "sleep 1.2")
    first, extra = ("d ", f"d: ; @{recipe}\n") if recipe else ("", "")
    (work / "in.mk").write_text(f"LOG := {log}\nall: {first}{names}\n{names}: ; @{job}\n{extra}.PHONY: all d {names}\n")
    os.mkfifo(vault_path)
    vault = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, SEED)
    st = os.fstat(vault)
    env = jobserver_peak.clean_env([])
    for name in [n for n in env if n.startswith(("BST_TRACE_", "BGA_")) or n == "LD_PRELOAD"]:
        env.pop(name)
    env.update(
        BST_TRACE_JOBSERVER_LEDGER=str(ledger),
        BST_TRACE_JOBSERVER_AUDITED="1",
        BST_TRACE_JOBSERVER_POOL=f"{st.st_dev}:{st.st_ino}",
        MAKEFLAGS=f" -j4 --jobserver-auth=fifo:{vault_path}",
        **(extra_env or {}),
    )
    argv = [helper, "relay", "4", "--", str(make), "-f", "in.mk", "--no-print-directory"]
    base = {"argv": argv, "env": env, "cwd": str(work), "vault": str(vault_path), "stderr": str(tmp_path / "stderr")}
    base.update(hand=True, ledger=str(ledger), kills=[["in.mk", 0.4]])
    try:
        with Audit(ledger, vault, tmp_path / "no-psi") as audit, Sampler(vault) as sampler:
            env["BST_TRACE_INVOCATION"] = str(audit.sandbox.pid)
            result = minted_fault.drive({**base, **spec}, mode=mode)
        end = audit.after
    finally:
        os.close(vault)
    return result, sampler.worst(log), max(free for *_, free in sampler.samples), end, _rows(ledger)


def test_a_timed_kill_waits_for_a_target_a_loaded_host_starts_late(tmp_path):
    """The schedule moves with the target, its spacing kept: the kills of a loaded host landed on nothing."""
    name = "sleep 7.25"
    kills = [[name, 0.4, "SIGSTOP"], [name, 0.6, "SIGCONT"], [name, 0.7]]
    spec = {"argv": ["sh", "-c", f"sleep 1; exec {name}"], "env": dict(os.environ), "cwd": str(tmp_path)}
    result = minted_fault.drive({**spec, "kills": kills}, mode="reap")
    assert [kill[2] for kill in result["killed"]] == [1, 1, 1] and result["rc"] == -signal.SIGKILL, result
    assert result["late"] >= 1 - minted_fault.SETTLED_S, result
    assert all(at >= kill[1] for (_, at, _), kill in zip(result["killed"], kills, strict=True)), result
    assert 0 <= result["ended"] - result["killed"][-1][1] < result["late"], result


@pytest.mark.parametrize(
    "lines, worst",
    [
        ("1.01 +1", POOL),
        ("0.99 +1", POOL + 1),
        ("1.01 -1", POOL - 1),
        ("0.99 +1\n1.01 +1\n1.02 -1", POOL + 1),
    ],
    ids=[
        "a job started inside the read took the byte",
        "one started before it did not",
        "one ended inside it gave it",
        "one started and ended inside it hides no job beside it",
    ],
)
def test_a_job_that_moves_a_token_inside_a_read_is_counted_once(tmp_path, lines, worst):
    """UX-3068: a sampler preempted between its read and its stamp paired an old count with a new job."""
    (tmp_path / "log").write_text("0.5 +1\n" * (POOL - 1) + lines + "\n")
    sampler = Sampler(None)
    sampler.samples = [(1.0, 1.03, 1)]
    assert sampler.worst(tmp_path / "log") == worst


#: (window, relay_main's site, kind): breaker pass 4's table. A kill before the release, or of the holder after its
#: acquire, leaves rows open while the orphans run: the audit pays them once the sandbox is gone (UX-2043).
HAND_CELLS = [
    ("no kill", None, None),
    ("before its release", ("hand write ledger release", 0), "SIGKILL"),
    ("before its release, both", ("hand write ledger release", 0), "both SIGKILL"),
    ("release to g", ("hand write g", 0), "SIGKILL"),
    ("release to g, both", ("hand write g", 0), "both SIGKILL"),
    ("g to acquire", ("hand write g", 0), "holder later"),
    ("the holder dead before g", ("hand write g", 0), "holder SIGKILL"),
    ("after the acquire", ("hand write g", 0), "holder acquired"),
    ("EFBIG on the holder's acquire", ("hand write g", 0), "holder fsize"),
]


@pytest.mark.parametrize("cell", HAND_CELLS, ids=[c[0] for c in HAND_CELLS])
def test_relay_mains_hand_off_never_mints(tmp_path, makes, helper, cell):
    """UX-1910: relay_main's held tokens move to a detached holder in the lose-not-mint order: its release, `g`,
    then the holder's acquire under its own start. The vault never reads past its seed; a kill loses at most
    `held` (until the sandbox_exit refund); relay_main ends with make's status."""
    name, site, kind = cell
    result, worst, top, end, rows = relay_main_cell(tmp_path, helper, makes["4.4.1"] / "make", site=site, kind=kind)
    err = (tmp_path / "stderr").read_text()
    assert result["killed"][0][2] == 1 and (site is None or result["fault"]), f"{name}: {result.get('sites')}"
    opened = _open_rows(rows) - sum(r["tokens"] for r in rows if r["event"] == "leaked")
    assert top <= len(SEED) and end + opened <= len(SEED), f"{name}: a mint: vault {top} at most, {end} + {opened}"
    assert worst <= POOL, f"{name}: J1, running + free reached {worst} under {POOL}\n{err}"
    if kind not in ("SIGKILL", "both SIGKILL"):
        assert result["rc"] == 128 + signal.SIGKILL, f"{name}: relay_main's status is make's: {result['rc']}\n{err}"
        assert result["ended"] < 1.0, f"{name}: relay_main ended {result['ended']:.2f} s after its start"
    mine = [r for r in rows if r["pid"] in result.get("holders", ()) and r["event"] != "leaked"]
    if name.startswith(("before its release", "after the acquire")):  # the rows a kill left open, paid whole
        assert end == len(SEED) and opened == 0, f"{name}: vault {end}, {opened} open once the sandbox is gone"
    if kind is None:
        assert end == len(SEED) and opened == 0 and not any(r["event"] == "leaked" for r in rows), (end, rows)
    if kind == "holder SIGKILL":  # `g` met EPIPE, and SIGPIPE stayed the write's
        assert "bga: make-relay: the holder is gone; " in err, f"{name}: no EPIPE on `g`\n{err}"
    if kind == "holder fsize":
        assert mine == [] and end == len(SEED), f"{name}: a refused acquire is followed by rows: {mine}"
    if kind in ("holder acquired", None):  # one acquire, under the holder's own start
        acquires = [r for r in mine if r["event"] == "acquire"]
        assert len(acquires) == 1 and acquires[0].get("start", 0) > 0, f"{name}: no acquire with its own start: {mine}"


#: (cell, recipe beside the jobs, kills, how fast relay_main ends): a daemon holding L never holds the outer recipe.
DAEMON_CELLS = [
    ("(sleep 20 &), make SIGKILLed", "(sleep 20 &)", [["in.mk", 0.4]], 1.0),
    ("sleep infinity &, make SIGTERMed", "sleep infinity &", [["in.mk", 0.4, "SIGTERM"]], 1.0),
    ("(sleep 6 &), a clean stop", "(sleep 6 &)", [], 3.5),  # 9 jobs at width 4: three rounds of 1.2 s
]


@pytest.mark.parametrize("cell", DAEMON_CELLS, ids=[c[0] for c in DAEMON_CELLS])
def test_a_daemon_holding_the_lifeline_never_holds_the_outer_recipe(tmp_path, makes, helper, cell):
    """UX-1910: relay_main ends within a tick of its reap (or at held 0 on a clean stop) whatever holds L."""
    name, recipe, kills, bound = cell
    result, worst, top, end, rows = relay_main_cell(
        tmp_path, helper, makes["4.4.1"] / "make", recipe, mode="reap", kills=kills, linger=2.0
    )
    assert result["ended"] < bound, f"{name}: relay_main ended at {result['ended']:.2f} s"
    assert worst <= POOL and top <= len(SEED), f"{name}: running + free {worst}, vault {top}"


def test_a_quiet_daemon_under_a_piped_relay_never_holds_the_pipe(tmp_path, makes, helper):
    """UX-1910: `relay 4 -- make 2>&1 | cat` ends when make's jobs do: the holder's stdio is /dev/null."""
    make = makes["4.4.1"] / "make"
    recipe = "sleep 20 </dev/null >/dev/null 2>&1 &"
    line = f"{helper} relay 4 -- {make} -f in.mk --no-print-directory 2>&1 | cat"
    result, worst, *_ = relay_main_cell(tmp_path, helper, make, recipe, mode="reap", argv=["sh", "-c", line])
    assert result["ended"] < 3.0, f"the pipeline ended at {result['ended']:.2f} s, held by the holder"
    assert worst <= POOL


@pytest.mark.parametrize("sig", ["SIGKILL", "SIGTERM"])
def test_an_attached_relay_in_its_tail_never_holds_makes_pipe(tmp_path, makes, helper, gate, sig):
    """UX-1910 (verifier hold #1): `make -j8 2>&1 | cat`, the gate's relay waiting on L for a quiet daemon after make
    dies, ends when make's jobs do: the relay's stdio is /dev/null from its tail on."""
    make = makes["4.4.1"] / "make"
    recipe = "sleep 20 </dev/null >/dev/null 2>&1 &"
    line = f"{make} -f in.mk --no-print-directory -j8 2>&1 | cat"
    result, worst, *_ = relay_main_cell(
        tmp_path, helper, make, recipe, mode="reap", argv=["sh", "-c", line], kills=[["in.mk", 0.4, sig]],
        extra_env={"LD_PRELOAD": gate, "BGA_TOKEN": helper},
    )  # fmt: skip
    assert result.get("killed", [[0, 0, 0]])[0][2] == 1, result
    assert result["ended"] < 3.0, f"{sig}: the pipeline ended at {result['ended']:.2f} s, held by the relay"
    assert worst <= POOL


def test_the_holder_keeps_only_its_vault_pool_and_lifeline(tmp_path, makes, helper):
    """UX-1910: an fd 1500 relay_main inherited is closed in the holder: it holds 0-2 on /dev/null and 3-5."""
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (min(4096, hard), hard))
    r, w = os.pipe()
    try:
        os.dup2(w, 1500)
        result, *_ = relay_main_cell(
            tmp_path, helper, makes["4.4.1"] / "make", "(sleep 3 &)", mode="reap", fds=[1500], linger=1.5, peek="relay"
        )
    finally:
        for fd in (r, w, 1500):
            os.close(fd)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    assert list(result["peeked"].values()) == [[0, 1, 2, 3, 4, 5]], result["peeked"]


@pytest.mark.parametrize("vault", ["booked", "reopen failed", "a name not the gate's", "no `+` read"])
def test_an_attached_row_says_a_vault_fed_the_pool(tmp_path, helper, vault):
    """UX-1856 (breaker pass 1 #4): with no vault the relay lets make's own seed through, so it names no make.
    UX-1926: a relay that read no `+` was never accepted by the gate, so it names none either."""
    pool_r, pool_w = os.pipe()
    ctl, theirs = socket.socketpair()
    done_r, done_w = os.pipe()
    life_r, life_w = os.pipe()
    fifo = tmp_path / "vault"
    os.mkfifo(fifo)
    held = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(held, SEED)
    auth = f"fifo:{tmp_path / 'gone'}" if vault == "reopen failed" else f"fifo:{fifo}"
    name = "41:5000:7000000000:3,4" + ("x" if vault == "a name not the gate's" else "")
    env = {
        "PATH": os.environ["PATH"], "MAKEFLAGS": f" --jobserver-auth={auth}", "BGA_JSGATE_MAKE": name,
        "BST_TRACE_JOBSERVER_LEDGER": str(tmp_path / "ledger.jsonl"), "BST_TRACE_INVOCATION": "7211",
    }  # fmt: skip
    argv = [helper, "relay", "--attach", f"{pool_r},{pool_w}", "--ctl", str(theirs.fileno()), "--done", str(done_w)]
    fed = vault != "no `+` read"
    fds = (pool_r, pool_w, theirs.fileno(), done_w, life_r)
    relay = subprocess.Popen([*argv, "--life", str(life_r)], env=env, pass_fds=fds, stderr=subprocess.PIPE)
    try:
        theirs.close()
        for fd in (done_w, life_r, life_w):
            os.close(fd)
        ctl.sendall(b"+++" if fed else b"")
        ctl.sendall(b".")
        assert os.read(done_r, 1) == b"r", "UX-1926: the relay answers `r` once its refusals pass"
        assert os.read(done_r, 1) == b"" and relay.wait(timeout=30) in (0, 1), relay.stderr.read()
    finally:
        for fd in (pool_r, pool_w, done_r, held):
            os.close(fd)
        ctl.close()
    rows = _rows(tmp_path / "ledger.jsonl")
    attached = [(r["make"], r["width"], r["tokens"]) for r in rows if r["event"] == "attached"]
    assert attached == ([("41:5000:7000000000:3,4", 4, 0)] if vault == "booked" else []), rows
    assert ("unavailable" in [r["event"] for r in rows]) == (vault == "reopen failed"), rows


@pytest.mark.parametrize("fed", [0, 3])
def test_a_relay_reads_back_only_the_copies_it_fed(tmp_path, helper, fed):
    """UX-2040 (breaker pass 2 H2): make's own seed in the pool stays when the relay held nothing, and by `fed`
    copies when it did: the read-back stops at what the relay holds, the pool's other bytes are make's."""
    pool_r, pool_w = os.pipe()
    os.write(pool_w, SEED)  # make's own seed, in the pool: the gate gave up on this relay or sent it no `+`
    ctl, theirs = socket.socketpair()
    done_r, done_w = os.pipe()
    life_r, life_w = os.pipe()
    fifo = tmp_path / "vault"
    os.mkfifo(fifo)
    held = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(held, SEED)
    env = {
        "PATH": os.environ["PATH"], "MAKEFLAGS": f" --jobserver-auth=fifo:{fifo}", "BGA_JSGATE_MAKE": "41:5000:7000000000",
        "BST_TRACE_JOBSERVER_LEDGER": str(tmp_path / "ledger.jsonl"), "BST_TRACE_INVOCATION": "7211",
    }  # fmt: skip
    argv = [helper, "relay", "--attach", f"{pool_r},{pool_w}", "--ctl", str(theirs.fileno()), "--done", str(done_w)]
    fds = (pool_r, pool_w, theirs.fileno(), done_w, life_r)
    relay = subprocess.Popen([*argv, "--life", str(life_r)], env=env, pass_fds=fds, stderr=subprocess.PIPE)
    try:
        theirs.close()
        for fd in (done_w, life_r, life_w):
            os.close(fd)
        assert os.read(done_r, 1) == b"r", "the relay answers `r` once its refusals pass"
        ctl.sendall(b"+" * fed)
        time.sleep(0.2 if fed else 0)  # the relay's copies are in the pool before the stop
        ctl.sendall(b".")
        assert os.read(done_r, 1) == b"" and relay.wait(timeout=30) in (0, 1), relay.stderr.read()
        assert (_readable(pool_r), _readable(held)) == (len(SEED), len(SEED)), "make's seed, and the vault's"
    finally:
        for fd in (pool_r, pool_w, done_r, held):
            os.close(fd)
        ctl.close()


# A make by name whose SIGALRM handler (SA_RESTART, returning) closes its pool's write end while the gate's stop runs.
REENTRANT = r"""
#define _GNU_SOURCE
#include <signal.h>
#include <stdio.h>
#include <sys/time.h>
#include <unistd.h>
static int p[2];
static volatile sig_atomic_t armed;
static void h(int s) { (void)s; if (armed == 1) { armed = 2; close(p[1]); } }
int main(void)
{
    char b;
    long n = 0;
    if (pipe(p)) return 2;
    for (int i = 0; i < 3; i++) if (write(p[1], "+", 1) != 1) return 2;
    if (read(p[0], &b, 1) != 1 || write(p[1], "+", 1) != 1) return 2;
    struct sigaction sa = {.sa_handler = h, .sa_flags = SA_RESTART};
    sigaction(SIGALRM, &sa, NULL);
    struct itimerval it = {{0, 200}, {0, 200}}, off = {{0, 0}, {0, 0}};
    setitimer(ITIMER_REAL, &it, NULL);
    armed = 1;
    close(p[1]);
    setitimer(ITIMER_REAL, &off, NULL);
    while (read(p[0], &b, 1) == 1) n++;
    fprintf(stderr, "fired %d counted %ld\n", (int)armed, n);
    return 0;
}
"""


@pytest.fixture(scope="module")
def reentrant(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("reentrant")
    (out / "make.c").write_text(REENTRANT)
    built = subprocess.run([*cc, "-O0", "-o", str(out / "make"), str(out / "make.c")], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out / "make")


def test_a_handler_that_closes_the_pool_inside_the_stop_closes_each_gate_fd_once(tmp_path, helper, gate, reentrant):
    """UX-1926: a stop re-entered from a handler that returns: ctl and done are each taken once, by one closer."""
    fired, twice = 0, []
    for run in range(10):
        work = tmp_path / str(run)
        work.mkdir()
        vault_path = work / "vault"
        os.mkfifo(vault_path)
        vault = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
        try:
            os.write(vault, SEED)
            env = {"PATH": os.environ["PATH"], "BGA_TOKEN": helper, "LD_PRELOAD": gate}
            spec = {"argv": [reentrant], "env": env, "cwd": str(work), "vault": str(vault_path), "pair": False}
            result = minted_fault.drive({**spec, "stderr": str(work / "stderr")})
        finally:
            os.close(vault)
        err = (work / "stderr").read_text()
        assert result["rc"] == 0 and "counted 3" in err, err
        fired += "fired 2" in err
        twice += _closed_twice(result["events"])
    assert fired, "the handler never ran inside the gate's close: the cell holds nothing"
    assert not twice, f"gate fds closed twice: {twice} over 10 runs, {fired} with the handler inside the stop"


#: UX-1859: `wrapped` - the `make` wrapper over the plain shape, the caller's args after `-f in.mk`: (name, args,
#: the attach width plain make mints at). A make the probe proves gated is handed them whole, -jN kept.
WRAPPED = [
    ("-j8", ["-j8"], 8),
    ("H4", ["-j4", "MAKEFLAGS=-j8"], 4),  # the option wins in plain make: J5' reads 4, a dropped -j4 reads 8
    ("M5", ["--jobs=8", "MAKEFLAGS=-j1"], 8),
    ("UX-1919 (b)", ["MAKEFLAGS+=-j8 $(E)"], 8),
]
WHOLE_ARGS = ["-f", "in.mk", "--no-print-directory"]
#: the probe answers no, or never: (name, the cell's `direct` less argv and path, the row the relay path leaves)
UNPROVED = [
    ("no jsgate.so", {"preload": "gone"}, "acquire"),
    ("a wrong-class jsgate.so", {"preload": (4, b"\x01")}, "acquire"),  # ELFCLASS32
    ("a wrong-machine jsgate.so", {"preload": (18, (183).to_bytes(2, "little"))}, "acquire"),  # EM_AARCH64
    ("EI_OSABI 0x61", {"preload": (7, b"\x61")}, "acquire"),
    ("ET_EXEC", {"preload": (16, (2).to_bytes(2, "little"))}, "acquire"),
    ("a noexec jsgate.so", {"preload": "noexec"}, "acquire"),
    ("an AT_SECURE make", {"make": "setgid"}, "acquire"),
    ("a launcher that strips LD_PRELOAD", {"make": "launcher"}, "acquire"),
    ("no /proc", {"noproc": True, "pair": True}, "unavailable"),
    ("BST_TRACE_JSGATE=off", {"env": {"BST_TRACE_JSGATE": "off"}}, "acquire"),
    ("BGA_TOKEN unset", {"env": {"BGA_TOKEN": None}}, "no token helper"),  # the wrapper's own line, no relay
    ("BGA_TOKEN not executable", {"env": {"BGA_TOKEN": "plain"}}, "no token helper"),
    ("SIGKILL before the probe's g", {"probe": "before"}, "acquire"),
    ("EMFILE at the probe's pipe2", {"token": "emfile"}, "acquire"),
]
LAUNCHER = r"""
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv)
{
    (void)argc;
    unsetenv("LD_PRELOAD");
    execv("/usr/bin/make", argv);
    return 127;
}
"""
#: a preload that SIGKILLs the probe before jsgate's constructor (listed after it, it runs first) or at its exit
KILLER = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
static int probed(void)
{
    char buf[256] = "";
    FILE *f = fopen("/proc/self/cmdline", "r");
    size_t n = f ? fread(buf, 1, sizeof buf - 1, f) : 0;
    if (f)
        fclose(f);
    return n > strlen(buf) + 1 && !strcmp(buf + strlen(buf) + 1, "--bga-jsgate-probe");
}
#ifdef BEFORE
__attribute__((constructor)) static void before(void)
{
    if (probed())
        raise(SIGKILL);
}
#else
void exit(int code)
{
    if (probed())
        raise(SIGKILL);
    ((void (*)(int))dlsym(RTLD_NEXT, "exit"))(code);
    __builtin_unreachable();
}
#endif
"""


def _pin_runs(store):
    """A pin's real binary runs here when its PT_INTERP does: then it is an ELF make of the walk's too."""
    real = pathlib.Path(store) / "bin" / "make"
    head = real.read_bytes()[:4096] if real.is_file() else b""
    at = head.find(b"/nix/store/")
    return at >= 0 and os.path.exists(head[at : head.index(b"\0", at)].decode())


@pytest.fixture(scope="module")
def elf_makes(tmp_path_factory):
    """{label: a directory whose `make` is an ELF make}: the host's, and each pin whose loader is here."""
    found = {"host": "/usr/bin/make"}
    pins = (("4.2.1", MAKE_421), ("4.3", jobserver_peak.MAKE_43), ("4.4.1", compat_clients.PINS["make"][0]))
    found.update({v: f"{s}/bin/make" for v, s in pins if _pin_runs(s)})
    assert os.path.isfile(found["host"]), "no /usr/bin/make: the hand-off has no ELF make to run on"
    dirs = {}
    for label, real in found.items():
        dirs[label] = tmp_path_factory.mktemp(f"elf-{label}")
        (dirs[label] / "make").symlink_to(real)
    return dirs


def _built(tmp_path, name, source, *flags):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    (tmp_path / f"{name}.c").write_text(source)
    out = tmp_path / name
    built = subprocess.run([*cc, *flags, "-o", str(out), str(tmp_path / f"{name}.c")], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out)


def _wrapped_cell(tmp_path, makes, helper, preload, version, make_dir, args, **direct):
    """The plain shape behind the `make` wrapper, untraced, to quiescence: J1, J2 and J3' held; (peak, rows, err)."""
    argv = [str(jobserver_peak.WRAPPERS / "make"), *WHOLE_ARGS, *args]
    if direct.get("env", {}).get("BGA_TOKEN") == "plain":
        (tmp_path / "plain").write_text("#!/bin/sh\n")
        direct["env"]["BGA_TOKEN"] = str(tmp_path / "plain")
    direct = {"argv": argv, "path": [jobserver_peak.WRAPPERS, make_dir], "pair": version in ("4.2.1", "4.3"), **direct}
    result, _, log, jobs, vault, rows, err = run_cell(
        tmp_path, makes, helper, preload, "4.4.1", "plain", None, None, None, "ceiling", direct=direct
    )
    peak, ran, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    cell = f"{version} {' '.join(args)[:60]}"
    assert not (result["hung"] or result["watchdog"]), f"{cell}: never quiesced: {result['hung']}\n{err}"
    assert "INTERNAL" not in err and result["rc"] == 0, f"{cell}: J3', rc {result['rc']}\n{err[-2000:]}"
    assert (len(ran), running) == (jobs, 0), f"{cell}: J3', {len(ran)} of {jobs} jobs, {running} unended\n{err}"
    assert peak <= POOL and result["worst"] <= POOL, f"{cell}: J1, peak {peak}, worst {result['worst']}\n{err}"
    assert (vault, _open_rows(rows)) == (len(SEED), 0), f"{cell}: J2, vault {vault}, rows {_open_rows(rows)}\n{err}"
    return peak, rows, err


def _handed(tmp_path, label, name, width, rows, err):
    """J5': one attach at plain make's width; the gated probe exits in jsgate's constructor, before any START."""
    attached = [r["width"] for r in rows if r["event"] == "attached"]
    assert attached == ([] if width is None else [width]), (
        f"{label} {name}: J5', the attach width is plain make's {width}: {attached}\n{err}"
    )
    log = tmp_path / "plane2.log"
    probes = [
        ln for ln in (log.read_text(errors="replace").splitlines() if log.exists() else []) if "bga-jsgate-probe" in ln
    ]
    assert not probes, f"{label} {name}: the probe left trace lines: {probes[:2]}"


@pytest.mark.parametrize("name, args, width", WRAPPED, ids=[c[0] for c in WRAPPED])
def test_a_wrapped_make_the_probe_proves_gated_is_handed_its_own_width(
    tmp_path, makes, helper, hook, gate, elf_makes, name, args, width
):
    """The host's ELF make and each `#!` pin (its make, not its shell, answers the probe)."""
    for label, make_dir in [*elf_makes.items(), *((f"{v} pin", makes[v]) for v in ("4.2.1", "4.3", "4.4.1"))]:
        run = tmp_path / label.replace(" ", "-")
        run.mkdir()
        preload = f"{hook} {gate}" if label == "host" else gate
        _, rows, err = _wrapped_cell(run, makes, helper, preload, label.split()[0], make_dir, args)
        pooled = label == "4.2.1 pin" and name == "UX-1919 (b)"  # 4.2.1 keeps an assignment's -jN in the pool
        _handed(run, label, name, None if pooled else width, rows, err)


@pytest.mark.parametrize(
    "name, direct",
    [
        ("a stray BGA_JSGATE_PROBE in the caller's env", {"env": {"BGA_JSGATE_PROBE": "1:1"}}),
        ("SIGKILL after the probe's g", {"probe": "after"}),
        ("RLIMIT_NOFILE 512: the probe's fd below 900", {"nofile": 512}),
    ],
)
def test_a_probe_that_said_g_hands_off_whatever_follows(tmp_path, makes, helper, hook, gate, elf_makes, name, direct):
    preload = f"{hook} {gate}"
    if direct.pop("probe", None):
        preload = f"{hook} {_built(tmp_path, 'killer.so', KILLER, '-shared', '-fPIC', '-ldl')} {gate}"
    _, rows, err = _wrapped_cell(tmp_path, makes, helper, preload, "host", elf_makes["host"], ["-j8"], **direct)
    _handed(tmp_path, "host", name, 8, rows, err)


def _unproved(tmp_path, gate, cell):
    """The cell's preload and make dir for one UNPROVED row; a skip where the host cannot build it."""
    preload, make_dir = gate, None
    kind = cell.pop("preload", None)
    if kind == "gone":
        preload = str(tmp_path / "gone" / "jsgate.so")
    elif kind == "noexec":
        refused = subprocess.run(["unshare", *(["-Urm"] if os.geteuid() else ["-m"]), "true"], capture_output=True)
        if refused.returncode:
            pytest.skip("this host refuses an unprivileged user namespace (unshare -Urm)")
        (tmp_path / "noexec").mkdir()
        cell["noexec"] = [str(tmp_path / "noexec"), gate]
        preload = str(tmp_path / "noexec" / "jsgate.so")
    elif kind:
        at, value = kind
        data = bytearray(pathlib.Path(gate).read_bytes())
        data[at : at + len(value)] = value
        (tmp_path / "patched").mkdir()
        (tmp_path / "patched" / "jsgate.so").write_bytes(data)
        preload = str(tmp_path / "patched" / "jsgate.so")
    if cell.pop("probe", None):  # listed after jsgate.so, its constructor runs first
        killer = _built(tmp_path, "killer.so", "#define BEFORE\n" + KILLER, "-shared", "-fPIC", "-ldl")
        preload = f"{gate} {killer}"
    made = cell.pop("make", None)
    if made:
        make_dir = tmp_path / "made"
        make_dir.mkdir()
    if made == "launcher":
        os.rename(_built(tmp_path, "launcher", LAUNCHER), make_dir / "make")
    elif made == "setgid":  # egid 1 beside a real gid of 0: ld.so runs it AT_SECURE and skips a preload by path
        if os.geteuid():
            pytest.skip("chown to a second uid needs root")
        shutil.copy("/usr/bin/make", make_dir / "make")
        os.chown(make_dir / "make", 0, 1)
        os.chmod(make_dir / "make", 0o2755)
    return preload, make_dir


@pytest.mark.parametrize("name, cell, kind", UNPROVED, ids=[c[0] for c in UNPROVED])
def test_a_make_the_probe_cannot_prove_gated_relays_and_is_held(
    tmp_path, makes, helper, hook, gate, elf_makes, name, cell, kind
):
    preload, make_dir = _unproved(tmp_path, gate, cell)
    peak, rows, err = _wrapped_cell(
        tmp_path, makes, helper, f"{hook} {preload}", "host", make_dir or elf_makes["host"], ["-j8"], **cell
    )
    events = {r["event"] for r in rows}
    relayed = kind in events or (" " in kind and kind in err)
    assert relayed and "attached" not in events, f"{name}: relayed as on base, not handed off: {rows}\n{err}"
    assert "forced in submake" not in err, f"{name}: make was handed its -j8\n{err}"


def test_a_wrapped_make_whose_relay_answers_late_runs_on_its_own_slot(tmp_path, makes, helper, hook, gate, elf_makes):
    """Handed off, its gate's relay late past ANSWER_S: the gate fails closed, make at 1 job, the books whole."""
    direct = {"token": "slow"}
    peak, rows, err = _wrapped_cell(
        tmp_path, makes, helper, f"{hook} {gate}", "host", elf_makes["host"], ["-j8"], **direct
    )
    said = err.count("bga: jsgate: the gate cannot start; make ")
    assert (peak, said) == (1, 1) and "make-relay" not in err, f"peak {peak}, said {said}\n{err}"


@pytest.mark.parametrize("path", ["hand-off", "relay"])
def test_a_wrapped_argv_of_six_tenths_of_arg_max_runs(tmp_path, makes, helper, hook, gate, elf_makes, path):
    """The caller's argv crosses one exec at a time: 0.6 x SC_ARG_MAX of goals, both paths, rc 0."""
    word = 200
    goals = [f"x{i:06d}" + "y" * (word - 7) for i in range(int(os.sysconf("SC_ARG_MAX") * 0.6) // (word + 1))]
    (tmp_path / "argv.mk").write_text("x%: ; @:\n")
    direct = {"env": {"BST_TRACE_JSGATE": "off"}} if path == "relay" else {}
    args = ["-j8", "-f", "../argv.mk", "all", *goals]
    _, rows, err = _wrapped_cell(tmp_path, makes, helper, f"{hook} {gate}", "host", elf_makes["host"], args, **direct)
    attached = [r for r in rows if r["event"] == "attached"]
    assert bool(attached) == (path == "hand-off"), f"{path}: {attached}\n{err[-500:]}"


def test_a_width_past_the_relays_cap_relays_and_is_never_handed_off(tmp_path, makes, helper, hook, gate, elf_makes):
    _, rows, err = _wrapped_cell(tmp_path, makes, helper, f"{hook} {gate}", "host", elf_makes["host"], ["-j1000000"])
    widths = {r["width"] for r in rows if r["event"] == "acquire"}
    assert widths == {999999} and "attached" not in {r["event"] for r in rows}, f"{rows}\n{err}"


@pytest.mark.parametrize(
    "name, var, argv, rc",
    [  # this process is make's parent: make's own argv, a probe's argv beside another pid, or a read-only FIFO
        ("the parent's pid on a plain make", "1:{pid}", ["-f", "in.mk", "all"], 0),
        ("another pid on a probe's argv", "1:1", ["--bga-jsgate-probe"], 2),
        ("a read-only FIFO", "0:{pid}", ["--bga-jsgate-probe"], 2),
    ],
)
def test_a_forged_probe_variable_is_never_answered(tmp_path, helper, gate, name, var, argv, rc):
    """make's stdout and stdin are pipes of this process, the variable naming one: rc and output are plain make's."""
    (tmp_path / "in.mk").write_text("all: ; @echo ran\n")
    os.mkfifo(tmp_path / "vault")
    vault = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, SEED)
    env = jobserver_peak.clean_env([])
    env.update(MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}", BGA_TOKEN=helper, LD_PRELOAD=gate)
    env["BGA_JSGATE_PROBE"] = var.format(pid=os.getpid())
    try:
        proc = subprocess.run(
            ["/usr/bin/make", *argv], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60,
            stdin=subprocess.PIPE,
        )  # fmt: skip
    finally:
        os.close(vault)
    assert (proc.returncode, proc.stdout) == (rc, "ran\n" if rc == 0 else ""), f"{name}: {proc}"


@pytest.mark.parametrize("auth, token, verdict", [(True, True, 0), (False, True, 1), (True, False, 1)])
def test_the_gate_verb_says_yes_only_where_jsgate_would_act(tmp_path, helper, gate, auth, token, verdict):
    os.mkfifo(tmp_path / "vault")
    env = jobserver_peak.clean_env([])
    env.update(LD_PRELOAD=gate, MAKEFLAGS=f" --jobserver-auth=fifo:{tmp_path / 'vault'}" if auth else " -j4")
    env.pop("BGA_TOKEN", None)
    if token:
        env["BGA_TOKEN"] = helper
    proc = subprocess.run([helper, "gate", "make", "--", "/usr/bin/make"], env=env, capture_output=True, timeout=30)
    assert proc.returncode == verdict, proc.stderr
