"""UX-1857: the minted pool's books hold under every fault (design §4, J1-J4; the walk beside UX-1510's).

A FIFO vault of 3 (pool 4) and a ledger; make 4.3 (it mints a pipe, the vault an fd pair) or 4.4.1 (a fifo,
the vault `fifo:`) runs 8 jobs of 0.25 s at a forced -j8 under this tree's `jsgate.so`, traced from exec
(`tests/minted_fault.py`). Each seed is one cell: make SIGKILLed or held stopped 1.5 s after the spawn, between
seed bytes, mid-feed or inside the stop handshake; the relay SIGKILLed between a parent read and its row or
mid-refill; EFBIG on one ledger append; a remade makefile (make re-execs); a nested mint. Seeds mix `ceiling`
and `adaptive`. At quiescence (every descendant reaped):
- J1: the jobs' peak is at most the pool;
- J2: vault + open rows = the seed, less one for a SIGKILL between a read and its row; only a SIGKILLed relay
  or a refused release leaves a row open;
- J3: no `INTERNAL` line, and make not killed ends 0 with every job run;
- J4: each stop handshake ends within one tick plus make's own stall inside it (every stop the tracer held it
  in); a spawn, a fork and the relay's exec, within EXEC_S.
"""

import array
import fcntl
import json
import os
import pathlib
import platform
import socket
import subprocess
import termios

import minted_fault
import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients
from tools.native_trace import prebuilt

pytestmark = [
    pytest.mark.timeout(600),
    pytest.mark.skipif(platform.machine() != "x86_64", reason="the ptrace fault walk reads x86_64 registers"),
]
SEED = b"abc"
POOL = len(SEED) + 1
TICK_S = 0.010  # token.c's TICK_NS
EXEC_S = 0.5  # a fork and an exec, not a tick: 12.5 ms at most under 2x CPU overload
JOB = 'echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.25; echo "$$(date +%s.%N) -1" >> $(LOG)'

MAKE_SITES = [
    ("after the spawn", ("send ctl +", 0)),
    ("between seed bytes 1", ("send ctl +", 1)),
    ("between seed bytes 4", ("send ctl +", 4)),
    ("between seed bytes 6", ("send ctl +", 6)),
    ("mid-feed 0", ("read pipe", 0)),
    ("mid-feed 2", ("read pipe", 2)),
    ("inside the stop", ("read done", 0)),
]
RELAY_CELLS = [
    *((f"read-row {n}", ("write ledger acquire", n), "SIGKILL") for n in (0, 2)),
    ("mid-refill", ("write pool refill", 0), "midrefill"),
    *((f"EFBIG append {n}", ("write ledger ", n), "fsize") for n in range(6)),
    ("EFBIG on the attached append", ("write ledger attached", 0), "fsize"),  # UX-1856: J2 refused,
    ("SIGKILL before the attached row", ("write ledger attached", 0), "SIGKILL"),  # or never written
]
CELLS = [
    *(("plain", "make", name, site, kind) for name, site in MAKE_SITES for kind in ("SIGKILL", "stall")),
    *(("plain", "relay", name, site, kind) for name, site, kind in RELAY_CELLS),
    ("plain", None, "clean", None, None),
    ("remade", None, "remade", None, None),
    ("remade", "make", "remade, the second seed", ("send ctl +", 9), "stall"),
    ("remade", "make", "remade, inside the first stop", ("read done", 0), "SIGKILL"),
    ("nested", None, "nested", None, None),
    ("nested", "relay", "nested, read-row 1", ("write ledger acquire", 1), "SIGKILL"),
]
SEEDS = [(version, *cell) for cell in CELLS for version in ("4.3", "4.4.1")]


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
    for version, store in (("4.3", jobserver_peak.MAKE_43), ("4.4.1", compat_clients.PINS["make"][0])):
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
ATTACHED = {"plain": 1, "remade": 2, "nested": 2}


def _makefiles(work, shape):
    log = work / "jobs.log"
    names = " ".join(f"t{i}" for i in range(8))
    top, tail, extra = "", "", ""
    if shape == "remade":
        top, tail = "include inc.mk\n", "inc.mk: ; @echo 'X := 1' > $@\n"
    if shape == "nested":
        extra = " sub"
        tail = "sub: ; +@$(MAKE) -f in2.mk --no-print-directory -j8\n"
        sub = " ".join(f"s{i}" for i in range(6))
        (work / "in2.mk").write_text(f"LOG := {log}\nall: {sub}\n{sub}: ; @{JOB}\n.PHONY: all {sub}\n")
    (work / "in.mk").write_text(
        f"{top}LOG := {log}\nall: {names}{extra}\n{names}: ; @{JOB}\n.PHONY: all {names}\n{tail}"
    )
    return log, 8 + (6 if shape == "nested" else 0)


def run_cell(tmp_path, makes, helper, preload, version, shape, whom, site, kind, mode):
    """One seed to quiescence: (driver result, relay log, jobs log, jobs expected, vault bytes, ledger rows, stderr)."""
    work = tmp_path / "work"
    work.mkdir()
    vault_path, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault_path)
    vault = os.open(vault_path, os.O_RDWR | os.O_NONBLOCK)
    try:
        os.write(vault, SEED)
        st = os.fstat(vault)
        log, jobs = _makefiles(work, shape)
        relay_log = tmp_path / "relay.json"
        env = jobserver_peak.clean_env([makes[version]])
        for name in [n for n in env if n.startswith(("BST_TRACE_", "BGA_")) or n == "LD_PRELOAD"]:
            env.pop(name)
        env.update(
            LD_PRELOAD=preload,
            BST_TRACE_LOG=str(tmp_path / "plane2.log"),
            BST_TRACE_INVOCATION="7211",
            BGA_TOKEN=helper,
            BST_TRACE_JOBSERVER_LEDGER=str(ledger),
            BST_TRACE_JOBSERVER_AUDITED="1",
            BST_TRACE_JOBSERVER_POOL=f"{st.st_dev}:{st.st_ino}",
            BST_TRACE_JOBSERVER_SUBPOOL=mode,
            TMPDIR=str(work),
        )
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
            "argv": [str(makes[version] / "make"), "-f", "in.mk", "--no-print-directory", "-j8"],
            "env": env,
            "cwd": str(work),
            "vault": str(vault_path),
            "pair": version == "4.3",
            "stderr": str(tmp_path / "stderr"),
            "site": site if whom == "make" else None,
            "kind": kind if whom == "make" else None,
        }
        result = minted_fault.drive(spec)
        back = _readable(vault)
    finally:
        os.close(vault)
    relay = json.loads(relay_log.read_text()) if relay_log.exists() else None
    return result, relay, log, jobs, back, _rows(ledger), (tmp_path / "stderr").read_text(errors="replace")


def _windows(events):
    """(name, seconds waited, seconds make was held) of each gate wait: socketpair to the first ctl `+`, ctl `.` to
    done's EOF; held is every stop the tracer kept make in, a stall included."""
    out, opened = [], None
    for label, t0, t1, ret, held0, held1 in events:
        if label == "socketpair":
            opened = ("spawn", t0, held0)
        elif label == "send ctl +" and opened and opened[0] == "spawn":
            out.append((opened[0], t0 - opened[1], held0 - opened[2]))
            opened = None
        elif label == "send ctl .":
            opened = ("stop", t0, held0)
        elif label == "read done" and ret == 0 and opened and opened[0] == "stop":
            out.append((opened[0], t1 - opened[1], held1 - opened[2]))
            opened = None
    return out


@pytest.mark.parametrize("seed", range(len(SEEDS)), ids=[f"{s[0]}-{s[3]}-{s[5] or ''}".rstrip("-") for s in SEEDS])
def test_a_seeded_fault_leaves_the_minted_pools_books_whole(tmp_path, makes, helper, hook, gate, seed):
    version, shape, whom, name, site, kind = SEEDS[seed]
    mode = ("ceiling", "adaptive")[(seed + seed // 4) % 2]
    result, relay, log, jobs, vault, rows, err = run_cell(
        tmp_path, makes, helper, gate if version == "4.3" else f"{hook} {gate}", version, shape, whom, site, kind, mode
    )
    open_rows = _open_rows(rows)
    cell = f"{version} {name} {kind or ''} ({mode})"
    assert not (result["hung"] or result["watchdog"]), f"{cell}: never quiesced: {result['hung']}\n{err}"
    applied = result["fault"] if whom == "make" else relay and relay["fault"]
    assert whom is None or applied, f"{cell}: the fault never landed; sites {(relay or result)['sites']}"
    peak, ran, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    assert running == 0, f"{cell}: a job never ended"
    assert peak <= POOL, f"{cell}: J1, the jobs peaked at {peak} under a pool of {POOL}\n{err}"
    lost = int(whom == "relay" and kind == "SIGKILL" and "attached" not in site[0])  # a token read, its row not written
    assert vault + open_rows == len(SEED) - lost, f"{cell}: J2, vault {vault} + open rows {open_rows}\n{err}"
    if not (whom == "relay" and kind in ("SIGKILL", "fsize")):
        assert open_rows == 0, f"{cell}: J2, a relay that ran to its end left {open_rows} rows open\n{err}"
    assert "INTERNAL" not in err, f"{cell}: J3\n{err}"
    if not (whom == "make" and kind == "SIGKILL"):
        assert (result["rc"], len(ran)) == (0, jobs), f"{cell}: J3, rc {result['rc']}, {len(ran)} of {jobs} jobs\n{err}"
    attached = [r for r in rows if r["event"] == "attached"]
    if whom is None:
        assert len(attached) == ATTACHED[shape] and {r["width"] for r in attached} == {8}, f"{cell}: {attached}"
        if version != "4.3":  # under the hook (4.4.1): every make the gate fed is inside its relay's pool
            escapes = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"), str(tmp_path / "ledger.jsonl"))
            assert escapes == {}, f"{cell}: J5, {escapes}"
    windows = _windows(result["events"])
    if kind != "SIGKILL":
        assert "stop" in [w[0] for w in windows], f"{cell}: J4, no stop handshake was seen: {result['events'][:8]}"
    for what, waited, held in windows:
        assert waited - held <= (TICK_S if what == "stop" else EXEC_S), (
            f"{cell}: J4, make waited {waited:.4f} s in the {what}, {held:.4f} s its own stall"
        )


@pytest.mark.parametrize("vault", ["booked", "reopen failed", "a name not the gate's"])
def test_an_attached_row_says_a_vault_fed_the_pool(tmp_path, helper, vault):
    """UX-1856 (breaker pass 1 #4): with no vault the relay lets make's own seed through, so it names no make."""
    pool_r, pool_w = os.pipe()
    ctl, theirs = socket.socketpair()
    done_r, done_w = os.pipe()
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
    relay = subprocess.Popen(argv, env=env, pass_fds=(pool_r, pool_w, theirs.fileno(), done_w), stderr=subprocess.PIPE)
    try:
        theirs.close()
        os.close(done_w)
        ctl.sendall(b"+++")
        ctl.sendall(b".")
        assert os.read(done_r, 1) == b"" and relay.wait(timeout=30) in (0, 1), relay.stderr.read()
    finally:
        for fd in (pool_r, pool_w, done_r, held):
            os.close(fd)
        ctl.close()
    rows = _rows(tmp_path / "ledger.jsonl")
    attached = [(r["make"], r["width"], r["tokens"]) for r in rows if r["event"] == "attached"]
    assert attached == ([("41:5000:7000000000:3,4", 4, 0)] if vault == "booked" else []), rows
    assert ("unavailable" in [r["event"] for r in rows]) == (vault == "reopen failed"), rows
