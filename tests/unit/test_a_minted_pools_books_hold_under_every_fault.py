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
- J3: no `INTERNAL` line, and make not killed ends 0 with every job run;
- J4: each stop handshake ends within one tick plus make's own stall inside it (every stop the tracer held it
  in) plus the tree's run-queue wait (UX-2002), within ANSWER_S plus a tick when the relay was held; a spawn, a fork
  and the relay's exec, within EXEC_S.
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
import time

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
ANSWER_S = 1.0  # jsgate.c's ANSWER_MS
LATE_S = 0.75  # the 8 jobs (0.25 s) and make's start, over the deadline: 0.5 s measured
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
    *((f"copy {n}", ("write pool", n), "SIGKILL") for n in range(3)),  # UX-1926: a relay gone after its `r`
    ("held at the stop's read", ("read ctl .", 0), "stall"),  # UX-1798: make answers itself after ANSWER_S
    ("held reading its copies back", ("stop read pool", 0), "stall"),
    ("held at its first write home", ("stop write vault", 0), "stall"),  # done already closed: no wait
    *((f"EFBIG append {n}", ("write ledger ", n), "fsize") for n in range(6)),
    ("EFBIG on the attached append", ("write ledger attached", 0), "fsize"),  # UX-1856: J2 refused,
    ("SIGKILL before the attached row", ("write ledger attached", 0), "SIGKILL"),  # or never written
    ("SIGKILL before its r", ("write done", 0), "SIGKILL"),  # UX-2040: make runs its own seed, ungated
    ("SIGKILL after r, copies idle", ("read ctl .", 0), "SIGKILL"),  # the count is the gate's, not the pool's
    ("SIGKILL inside the stop", ("stop read pool", 0), "SIGKILL"),
]
CELLS = [
    *(("plain", "make", name, site, kind) for name, site in MAKE_SITES for kind in ("SIGKILL", "stall")),
    *(("plain", "relay", name, site, kind) for name, site, kind in RELAY_CELLS),
    ("plain", "make", "relay held before the stop byte", ("send ctl .", 0), "relaystop"),
    ("plain", None, "clean", None, None),
    ("remade", None, "remade", None, None),
    ("remade", "make", "remade, the second seed", ("send ctl +", 9), "stall"),
    ("remade", "make", "remade, inside the first stop", ("read done", 0), "SIGKILL"),
    ("nested", None, "nested", None, None),
    ("nested", "relay", "nested, read-row 1", ("write ledger acquire", 1), "SIGKILL"),
]
SEEDS = [(version, *cell) for cell in CELLS for version in ("4.3", "4.4.1")]
SEEDS += [("4.4.1", "plain", "make", "inside the stop", ("read done", 0), "SIGINT")]  # its handler closes the pool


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
    if shape == "orphan":  # UX-2040: a `+` recipe leaves `sleep 4 &` holding both pool ends
        (work / "in.mk").write_text("all: ; +@(sleep 4 </dev/null >/dev/null 2>&1 &)\n.PHONY: all\n")
        return log, 0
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


def run_cell(tmp_path, makes, helper, preload, version, shape, whom, site, kind, mode, direct=None):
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
        if direct:  # UX-2040: make untraced; `token` the relay's stand-in, `width` its -j, `noproc`, `pair` its auth
            body = {
                "refused": 'echo "bga: make-relay: cannot attach to x" >&2; exit 2',
                "late": f'sleep 1.5; exec {helper} "$@"',
            }
            if direct.get("token"):
                env["BGA_TOKEN"] = str(tmp_path / "token")
                (tmp_path / "token").write_text(f"#!/bin/sh\n{body[direct['token']]}\n")
                (tmp_path / "token").chmod(0o755)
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
            "argv": [
                str(makes[version] / "make"),
                "-f",
                "in.mk",
                "--no-print-directory",
                f"-j{(direct or {}).get('width', 8)}",
            ],
            "env": env,
            "cwd": str(work),
            "vault": str(vault_path),
            "pair": (direct or {}).get("pair", version == "4.3"),
            "direct": bool(direct),
            "noproc": (direct or {}).get("noproc", False),
            **({"limit": 150} if direct else {}),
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


def _closed_twice(events):
    """Each fd at 900 and up a close found already closed: once per open is none."""
    state, twice = {}, []
    for label, _, _, ret, *_ in events:
        if label == "dupfd" and ret is not None and ret >= minted_fault.FD_FLOOR:
            state[ret] = "open"
        elif label.startswith("close "):
            fd = int(label.split()[1])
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
    included; the run queue is the driver tree's, the scheduler's share of the wait (UX-2002)."""
    out, opened = [], None
    for label, t0, _, _, held0, _, q0, _ in events:
        if label == "socketpair":
            opened = ("spawn", t0, held0)
        elif label == "send ctl +" and opened and opened[0] == "spawn":
            out.append((opened[0], t0 - opened[1], held0 - opened[2], 0.0))
            opened = None
        elif label == "send ctl .":
            opened = ("stop", t0, held0, q0)
        elif label.startswith("close ") and opened and opened[0] == "stop":  # the wait over, ctl closes
            out.append((opened[0], t0 - opened[1], held0 - opened[2], _queued(opened[3], q0, relay)))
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
    ungated = whom == "relay" and site == ("write done", 0)  # UX-2040: make's own seed, one line, peak past the pool
    assert (peak > POOL) if ungated else (peak <= POOL), (
        f"{cell}: J1, the jobs peaked at {peak} under a pool of {POOL}\n{err}"
    )
    assert not ungated or err.count("bga: jsgate:") == 1, f"{cell}: the gate said {err}"
    lost = int(whom == "relay" and kind == "SIGKILL" and site[0] == "write ledger acquire")  # read, no row yet
    assert vault + open_rows == len(SEED) - lost, f"{cell}: J2, vault {vault} + open rows {open_rows}\n{err}"
    if not (whom == "relay" and kind in ("SIGKILL", "fsize")):
        assert open_rows == 0, f"{cell}: J2, a relay that ran to its end left {open_rows} rows open\n{err}"
    assert "INTERNAL" not in err, f"{cell}: J3\n{err}"
    killed = whom == "make" and kind in ("SIGKILL", "SIGINT")
    if not killed:
        assert (result["rc"], len(ran)) == (0, jobs), f"{cell}: J3, rc {result['rc']}, {len(ran)} of {jobs} jobs\n{err}"
    gone = err.count(" is gone; make ")
    if whom == "relay" and site[0] == "write pool":
        assert gone == 1, f"{cell}: the relay's death said {gone} times\n{err}"
    assert gone <= (whom == "relay" and kind == "SIGKILL"), f"{cell}: a live relay was said gone\n{err}"
    assert not _closed_twice(result["events"]), f"{cell}: a gate fd closed twice: {_closed_twice(result['events'])}"
    unanswered = kind == "relaystop" or (whom == "relay" and kind == "stall" and site[0] != "stop write vault")
    said = err.count("did not answer the stop in 1000 ms")
    assert said == unanswered, f"{cell}: 'did not answer' said {said} times\n{err}"
    attached = [r for r in rows if r["event"] == "attached"]
    if whom is None:
        assert len(attached) == ATTACHED[shape] and {r["width"] for r in attached} == {8}, f"{cell}: {attached}"
        if version != "4.3":  # under the hook (4.4.1): every make the gate fed is inside its relay's pool
            escapes = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"), str(tmp_path / "ledger.jsonl"))
            assert escapes == {}, f"{cell}: J5, {escapes}"
    windows = _windows(result["events"], relay)
    if not killed and kind != "SIGKILL":
        assert "stop" in [w[0] for w in windows], f"{cell}: J4, no stop handshake was seen: {result['events'][:8]}"
    for what, waited, held, queued in windows:
        bound = (ANSWER_S + TICK_S if unanswered else TICK_S) if what == "stop" else EXEC_S
        assert waited - held - queued <= bound, (
            f"{cell}: J4, make waited {waited:.4f} s in the {what}, {held:.4f} s its own stall, "
            f"{queued:.4f} s its tree on a run queue"
        )


# UX-2040: make's exit count is its seed past the pipe's 65536, and a make whose relay never attached runs its own
WIDTHS = [(f"-j{w}", "plain", {"width": w}) for w in (65537, 65538, 70000, 4194304)]
UNGATED = [
    ("no /proc, fifo:", "plain", {"noproc": True, "pair": False}),
    ("no /proc, N,N: the gate stays out", "plain", {"noproc": True, "pair": True, "said": 0}),  # plain make's seed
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
        "adaptive", direct,
    )  # fmt: skip
    cell = f"{version} {name}"
    peak, ran, running = jobserver_peak.peak(log) if log.exists() else (0, [], 0)
    assert not (result["hung"] or result["watchdog"]), f"{cell}: never quiesced: {result['hung']}\n{err}"
    assert "INTERNAL" not in err and result["rc"] == 0, f"{cell}: rc {result['rc']}\n{err}"
    assert (len(ran), running) == (jobs, 0), f"{cell}: {len(ran)} of {jobs} jobs, {running} unended\n{err}"
    open_rows = _open_rows(rows)
    assert (vault, open_rows) == (len(SEED), 0), f"{cell}: vault {vault}, open rows {open_rows}\n{err}"
    said = err.count("bga: jsgate:")
    if (version, name, shape, direct) in FAILED:
        assert said == direct.get("said", 1) and peak > POOL, (
            f"{cell}: said {said}, peak {peak} (make's own seed is 8)\n{err}"
        )
        late = direct.get("token") == "late"  # a refusal is answered at once; only a late `r` costs the deadline
        bound = ANSWER_S + LATE_S if late else ANSWER_S
        assert result["elapsed"] < bound, f"{cell}: make took {result['elapsed']:.2f} s, bound {bound}"
        assert direct.get("said", 1) or not rows, f"{cell}: a relay ran: {rows}"
    elif shape == "orphan":
        assert result["elapsed"] < 3, f"{cell}: make waited {result['elapsed']:.2f} s for an orphan (plain 4.3: 4 s)"
    else:
        attached = [r for r in rows if r["event"] == "attached"]
        assert said == 0 and peak <= POOL, f"{cell}: said {said}, peak {peak}\n{err}"
        full = min(direct["width"], 999999)  # token.c: 1 + make's N-1 seed bytes, capped at CAP_MAX
        assert [r["width"] for r in attached] == [full], f"{cell}: the relay's width, a full seed {full}: {attached}"


@pytest.mark.parametrize("vault", ["booked", "reopen failed", "a name not the gate's", "no `+` read"])
def test_an_attached_row_says_a_vault_fed_the_pool(tmp_path, helper, vault):
    """UX-1856 (breaker pass 1 #4): with no vault the relay lets make's own seed through, so it names no make.
    UX-1926: a relay that read no `+` was never accepted by the gate, so it names none either."""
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
    fed = vault != "no `+` read"
    relay = subprocess.Popen(argv, env=env, pass_fds=(pool_r, pool_w, theirs.fileno(), done_w), stderr=subprocess.PIPE)
    try:
        theirs.close()
        os.close(done_w)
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
    fifo = tmp_path / "vault"
    os.mkfifo(fifo)
    held = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(held, SEED)
    env = {
        "PATH": os.environ["PATH"], "MAKEFLAGS": f" --jobserver-auth=fifo:{fifo}", "BGA_JSGATE_MAKE": "41:5000:7000000000",
        "BST_TRACE_JOBSERVER_LEDGER": str(tmp_path / "ledger.jsonl"), "BST_TRACE_INVOCATION": "7211",
    }  # fmt: skip
    argv = [helper, "relay", "--attach", f"{pool_r},{pool_w}", "--ctl", str(theirs.fileno()), "--done", str(done_w)]
    relay = subprocess.Popen(argv, env=env, pass_fds=(pool_r, pool_w, theirs.fileno(), done_w), stderr=subprocess.PIPE)
    try:
        theirs.close()
        os.close(done_w)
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
