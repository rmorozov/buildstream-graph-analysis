"""UX-1543: a make's own `-jN` under an injected auth is a ceiling inside the pool.

Real makes (4.4.1, and 4.2.1 where staged; pins staged on first use) run behind the `make` wrapper and this
tree's static `bga-token` relay, under a pool of 4: three distinct bytes in a FIFO or pipe, one implicit slot.
Each job is a wrapped fake `ld.lld` logging its width; the peak is the summed widths over time. `-j8` peaks at
4 and `-j2` at 2 under `ceiling`, the vault gets its own bytes back, and every row is the relay's. An idle
relay holds at most one token; a SIGKILLed one leaves open rows the leak audit refunds. `adaptive` borrows
past N under an idle parent and a fresh green gate (or no gate: no controller), never with it red, stale or
missing, and sends borrowed tokens home first. Command-line variables after MAKEFLAGS' `--` keep the relay's
auth; a 20-deep `$(MAKE)` recursion runs. The hook's classifier reads the relay's pipe as inside the pool. A
seeded fault walk (`token_fault.relay_walk`) holds the books: bytes read from the parent == bytes given back +
tokens named by open acquire rows, less one for a SIGKILL inside its one-syscall window.
"""

import array
import fcntl
import json
import os
import platform
import re
import resource
import shutil
import signal
import subprocess
import termios
import threading
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.jobserver.controller import PoolController
from tools.jobserver.ledger import summarize_jobserver_holds
from tools.native_trace import bwrap_shim, pool_escapes

pytestmark = pytest.mark.timeout(300)
WRAPPERS = jobserver_peak.WRAPPERS
SEED = b"abc"
VERSIONS = {
    "4.4.1": lambda: compat_clients.PINS["make"][0],
    "4.2.1": lambda: nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
}


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


@pytest.fixture(scope="module", params=sorted(VERSIONS))
def real_make(request, tmp_path_factory):
    return _real_make(request.param, tmp_path_factory)


@pytest.fixture(scope="module")
def make44(tmp_path_factory):
    return _real_make("4.4.1", tmp_path_factory)


def _real_make(version, factory):
    """The pinned make's shim, its argv[0] `make` so `$(MAKE)` comes back through the wrapper on PATH."""
    saved = compat_clients.PINS["make"]
    compat_clients.PINS["make"] = (VERSIONS[version](), "bin/make")
    try:
        shim = jobserver_peak.client("make")
    finally:
        compat_clients.PINS["make"] = saved
    out = factory.mktemp(f"make-{version}")
    with open(shim) as handle:
        (out / "make").write_text(handle.read().replace('--argv0 "$0"', "--argv0 make"))
    (out / "make").chmod(0o755)
    return out


def _readable(fd):
    buf = array.array("i", [0])
    fcntl.ioctl(fd, termios.FIONREAD, buf)
    return buf[0]


def _pool(tmp_path, style):
    """`fifo:PATH` or an `R,W` pipe holding SEED; the test's own fd reads the vault's count and its bytes."""
    if style == "fifo":
        os.mkfifo(tmp_path / "vault")
        fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
        os.write(fd, SEED)
        return fd, f"fifo:{tmp_path / 'vault'}", ()
    r, w = os.pipe()
    os.write(w, SEED)
    os.close(w)
    fd = os.open(f"/proc/self/fd/{r}", os.O_RDWR | os.O_NONBLOCK)
    return fd, f"{r},{r}", (r,)


def _makefile(work, jobs=16, recipe="+ld.lld", top=""):
    names = " ".join(f"t{i}" for i in range(jobs))
    (work / "Makefile").write_text(f"all: {names}\n{top}{names}:\n\t{recipe}\n.PHONY: all {names}\n")


class _Gate:
    """The controller's gate file: `green`/`red` rewritten every 0.2 s, `stale` green from 2 s ago, `missing`
    named and never written, None no gate named at all (no controller: `--jobserver-pool fixed`)."""

    def __init__(self, path, state):
        self.path, self.state, self.stop = path, state, threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while True:
            self.path.write_text(f"{self.state}\n")
            if self.stop.wait(0.2):
                return

    def __enter__(self):
        if self.state == "stale":
            self.path.write_text("green\n")
            os.utime(self.path, (time.time() - 2, time.time() - 2))
        elif self.state in ("green", "red"):
            self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join()


def _env(tmp_path, helper, make_dir, auth, mode, gate=None, flags=" --jobserver-auth={auth}"):
    bin_dir = tmp_path / "bin"
    # 0.6 s: long beside a job's start on a loaded host, so the peak is the overlap
    jobserver_peak.fake_tool(bin_dir, "ld.lld", tmp_path / "widths.log", sleep=0.6)
    env = jobserver_peak.clean_env([WRAPPERS, make_dir, bin_dir])
    env.update(
        MAKEFLAGS=flags.format(auth=auth),
        BGA_TOKEN=helper,
        BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "ledger.jsonl"),
        BST_TRACE_JOBSERVER_AUDITED="1",
    )
    if mode is not None:
        env["BST_TRACE_JOBSERVER_SUBPOOL"] = mode
    if gate is not None:
        env["BST_TRACE_JOBSERVER_GATE"] = str(tmp_path / "gate")
    return env


def _build(
    tmp_path, helper, make_dir, jargs, mode="ceiling", gate=None, style="fifo", flags=None, acquire_ms=None, **makefile
):
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, **makefile)
    fd, auth, fds = _pool(tmp_path, style)
    env = _env(tmp_path, helper, make_dir, auth, mode, gate, *([flags] if flags else []))
    if acquire_ms is not None:
        env["BGA_WRAPPER_ACQUIRE_MS"] = str(acquire_ms)
    with _Gate(tmp_path / "gate", gate):
        proc = subprocess.run(
            ["make", *jargs], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True, timeout=120
        )
    for extra in fds:
        os.close(extra)
    assert proc.returncode == 0, proc.stderr
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    vault = os.read(fd, 64) if _readable(fd) else b""
    os.close(fd)
    peak, widths, running = jobserver_peak.peak(tmp_path / "widths.log")
    assert running == 0 and len(widths) == makefile.get("jobs", 16)
    return peak, vault, _rows(tmp_path / "ledger.jsonl"), proc.stderr


def _rows(ledger):
    rows = []
    for line in ledger.read_text().splitlines() if ledger.exists() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue  # a row cut short: refused, never read
    return rows


def _relayed(rows):
    """No relay: make itself joins the parent (and writes back `+`, not the byte it read), its tools' rows its own."""
    return [r for r in rows if r["tool"] == "make-relay"]


def _open(rows):
    """The tokens named by open relay acquire rows."""
    return sum(r["tokens"] if r["event"] == "acquire" else -r["tokens"] for r in rows if r["tool"] == "make-relay")


def _held_top(rows):
    """The most tokens the relay held at once, by its own rows."""
    held = top = 0
    for r in _relayed(rows):
        held += r["tokens"] if r["event"] == "acquire" else -r["tokens"]
        top = max(top, held)
    return top


def _balanced(rows, vault, width):
    assert sorted(vault) == sorted(SEED), f"the vault's own bytes, back: {vault!r}"
    assert rows and {r["tool"] for r in rows} == {"make-relay"}, f"only the relay writes: {rows}"
    assert {r["width"] for r in rows} == {width} and all(r["subpool"] for r in rows), rows
    assert _open(rows) == 0, rows


@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_pool_of_four_holds_make_j8_to_four_and_the_books_balance(tmp_path, helper, real_make, style):
    # The wrappers' own 50 ms: at the meter's 2 s two jobs' wrappers waited out a third's token in their make
    # slots, peak 3 in 4 of 12 runs alone (round 184); 48 of 48 reached 4 at 50 ms.
    peak, vault, rows, stderr = _build(tmp_path, helper, real_make, ["-j8"], style=style, acquire_ms=50)
    assert peak == 4, f"{peak} at once under a pool of 4"
    assert "forced in submake" not in stderr, stderr
    _balanced(rows, vault, 8)


def test_j2_peaks_at_two_under_ceiling(tmp_path, helper, real_make):
    peak, vault, rows, _ = _build(tmp_path, helper, real_make, ["-j2"])
    assert peak == 2, f"{peak} at once under -j2"
    _balanced(rows, vault, 2)


def test_an_idle_relay_strands_at_most_one_token(tmp_path, helper, make44):
    """One long job runs on make's implicit slot: the relay's lookahead is all it may hold."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=1, recipe="sleep 1.5")
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    proc = subprocess.Popen(["make", "-j8"], cwd=work, env=env, stderr=subprocess.PIPE, text=True)
    held = []
    for _ in range(5):
        time.sleep(0.25)
        held.append((_open(_rows(tmp_path / "ledger.jsonl")), len(SEED) - _readable(fd)))
    assert proc.wait(timeout=30) == 0, proc.stderr.read()
    os.close(fd)
    assert max(rows for rows, _ in held) == 1 and max(out for _, out in held) == 1, f"(rows, out) {held}"


def test_a_sigkilled_relay_leaves_open_rows_the_audit_refunds(tmp_path, helper, make44):
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=8, recipe="sleep 2")
    fd, auth, _ = _pool(tmp_path, "fifo")
    ledger = tmp_path / "ledger.jsonl"
    audit = PoolController(os.dup(fd), ceiling=4, ledger_path=str(ledger))  # truncates the ledger: before the run
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    env["BST_TRACE_INVOCATION"] = "inv-1"  # a sandbox's holder: one key, its tokens counted row by row
    proc = subprocess.Popen(["make", "-j8"], cwd=work, env=env, start_new_session=True, stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 10
        while _open(_rows(ledger)) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        assert _open(_rows(ledger)) == 3, _rows(ledger)
        assert {r["pid"] for r in _rows(ledger)} == {proc.pid}, "the wrapper execs the relay in its own pid"
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        rows = _rows(ledger)
        assert len(SEED) - _readable(fd) == _open(rows) == 3, "read == given back + open acquire rows"
        refunded = audit.audit_leaks()
        assert [(r["tool"], r["tokens"]) for r in refunded] == [("make-relay", 3)], refunded
        assert _readable(fd) == len(SEED) and audit.audit_leaks() == [], "refunded once"
        held = summarize_jobserver_holds(_rows(ledger))["by_tool"]["make-relay"]
        assert (held["audited"], held["open"]) == (3, 0), "one leaked row closes the relay's three holds"
    finally:
        os.killpg(proc.pid, signal.SIGKILL)
        os.close(fd)


@pytest.mark.parametrize("gate", ["green", None])
def test_adaptive_borrows_past_n_under_an_idle_parent_and_a_fresh_green_gate_or_none(tmp_path, helper, make44, gate):
    """No gate named is no controller (`--jobserver-pool fixed`): the pool alone caps, idle tokens are borrowed.
    UX-1666: read from the relay's rows - the width peak can stay 2 with all three borrowed, one job's wrapper
    taking make's second slot as its own thread."""
    _, vault, rows, _ = _build(tmp_path, helper, make44, ["-j2"], mode="adaptive", gate=gate)
    assert _held_top(rows) > 1, f"adaptive held -j2's one token with three idle and the gate {gate}: {rows}"
    _balanced(rows, vault, 2)


@pytest.mark.parametrize("gate", ["red", "stale", "missing"])
def test_adaptive_holds_n_while_a_named_gate_is_not_fresh_and_green(tmp_path, helper, make44, gate):
    peak, vault, rows, _ = _build(tmp_path, helper, make44, ["-j2"], mode="adaptive", gate=gate)
    assert peak == 2, f"{peak} at once under -j2 with the gate {gate}"
    assert _held_top(rows) == 1, f"the relay borrowed with the gate {gate}: {rows}"
    _balanced(rows, vault, 2)


def test_adaptive_is_the_default_of_the_wrapper_and_the_switch(tmp_path, helper, make44, monkeypatch):
    """No policy in the sandbox's env reads adaptive; `capture run` with no switch sets adaptive."""
    peak, vault, rows, _ = _build(tmp_path, helper, make44, ["-j2"], mode=None)
    assert peak > 2, f"{peak}: no policy set held -j2 under an idle pool"
    _balanced(rows, vault, 2)

    class Parsed(Exception):
        pass

    def stop(self, args=None, namespace=None):
        raise Parsed(original(self, args, namespace))

    original = tracer.argparse.ArgumentParser.parse_args
    monkeypatch.setattr(tracer.argparse.ArgumentParser, "parse_args", stop)
    with pytest.raises(Parsed) as parsed:
        tracer.main(["run", "--jobserver", "4", str(tmp_path), str(tmp_path / "r.json"), "--", "bst", "build", "a.bst"])
    assert parsed.value.args[0].jobserver_subpool == "adaptive"


def test_an_unknown_policy_is_said_and_read_as_adaptive(tmp_path, helper, make44):
    peak, _, rows, stderr = _build(tmp_path, helper, make44, ["-j2"], mode="cieling")
    assert "BST_TRACE_JOBSERVER_SUBPOOL=cieling is none of off|ceiling|widen|adaptive" in stderr, stderr
    assert peak > 2 and _relayed(rows), (peak, rows)


def test_borrowed_tokens_go_home_first_once_the_parent_is_empty(tmp_path, helper, make44):
    """-j2 over three long jobs: the relay borrows the parent's last idle token for the lookahead, then, the vault
    empty, sends that lookahead home - one token back in the vault while make still runs, and no flapping."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=3, recipe="sleep 1.5")
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "adaptive")
    proc = subprocess.Popen(["make", "-j2"], cwd=work, env=env, stderr=subprocess.PIPE, text=True)
    seen = []
    for _ in range(4):
        time.sleep(0.25)
        seen.append((_readable(fd), _open(_rows(tmp_path / "ledger.jsonl"))))
    assert proc.wait(timeout=30) == 0, proc.stderr.read()
    rows = _rows(tmp_path / "ledger.jsonl")
    os.close(fd)
    assert seen[1:] == [(1, 2)] * 3, f"(vault, held) {seen}: the borrowed lookahead stayed out"
    assert sum(r["event"] == "acquire" for r in rows) <= 4, f"{len(rows)} rows: the relay flapped"


@pytest.mark.parametrize(
    "tail",
    ["-- CC=gcc", "--", r"-- A=1 B=x\ y", "-- X=--jobserver-auth=evil CC=gcc", "-- CC=gcc --jobserver-auth=fifo:/gone"],
    ids=["one-var", "bare", "spaced", "auth-valued", "auth-named"],
)
def test_command_line_variables_keep_the_relays_auth(tmp_path, helper, real_make, tail):
    """make exports `ks -j4 --jobserver-auth=... -- VARS`: the relay's auth goes before the `--`, the variables
    stay as they are, and nothing after the `--` is an auth - a value, or a word a pre-fix relay put there."""
    peak, vault, rows, stderr = _build(
        tmp_path,
        helper,
        real_make,
        ["-j8"],
        flags=f"ks -j4 --jobserver-auth={{auth}} {tail}",
        top='\t@echo "[$(CC)] [$(B)] [$(X)]" > vars.txt\n',
    )
    # Past 4 is a pool of its own, 1 serial; a loaded host can cost the last overlap, so 3 reads as the pool's.
    assert 2 < peak <= 4, f"{peak} at once under a pool of 4 with MAKEFLAGS ending {tail!r}"
    assert "forced in submake" not in stderr, stderr
    _balanced(rows, vault, 8)
    want = {"-- CC=gcc": "[gcc] [] []", "--": "[cc] [] []", r"-- A=1 B=x\ y": "[cc] [x y] []"}
    want["-- X=--jobserver-auth=evil CC=gcc"] = "[gcc] [] [--jobserver-auth=evil]"
    want["-- CC=gcc --jobserver-auth=fifo:/gone"] = "[gcc] [] []"  # a variable named like an auth: no auth
    assert (tmp_path / "work" / "vars.txt").read_text().strip() == want[tail]


def test_a_twenty_deep_make_recursion_runs_through_the_wrappers(tmp_path, helper, make44):
    work = tmp_path / "work"
    work.mkdir()
    (work / "Makefile").write_text(
        "all:\n\t+@if [ $(D) -lt 20 ]; then $(MAKE) -s D=$$(($(D) + 1)); else echo deep; fi\n"
    )
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    proc = subprocess.run(["make", "-s", "D=1"], cwd=work, env=env, capture_output=True, text=True, timeout=120)
    os.close(fd)
    assert (proc.returncode, proc.stdout.strip()) == (0, "deep"), proc.stderr[-600:]


def test_a_make_that_finds_the_wrapper_again_with_no_make_between_is_refused(tmp_path, helper):
    """A `make` script on PATH that runs `make`: no real make raises MAKELEVEL, so the 17th entry is refused."""
    loop = tmp_path / "loop"
    loop.mkdir()
    (loop / "make").write_text('#!/bin/sh\nmake "$@"\n')
    (loop / "make").chmod(0o755)
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, loop, auth, "ceiling")
    proc = subprocess.run(["make", "all"], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    os.close(fd)
    assert proc.returncode == 127 and "16 deep with no make between" in proc.stderr, proc.stderr[-400:]


def test_the_shim_hands_each_sandbox_the_policy_and_only_a_written_gate(monkeypatch):
    monkeypatch.setenv("BST_TRACE_JOBSERVER_SUBPOOL", "ceiling")
    monkeypatch.setenv("BST_TRACE_JOBSERVER_GATE", "/host/bind/jobserver_memory_gate")
    mount = bwrap_shim._wrapper_mount([], "/wrappers", "/bind")
    pairs = {mount[i + 1]: mount[i + 2] for i, word in enumerate(mount) if word == "--setenv"}
    assert pairs["BST_TRACE_JOBSERVER_SUBPOOL"] == "ceiling"
    assert pairs["BST_TRACE_JOBSERVER_GATE"] == "/bind/jobserver_memory_gate"
    monkeypatch.delenv("BST_TRACE_JOBSERVER_GATE")
    assert "BST_TRACE_JOBSERVER_GATE" not in bwrap_shim._wrapper_mount([], "/wrappers", "/bind")


def test_widen_drops_the_width_and_off_leaves_it(tmp_path, helper, make44):
    (tmp_path / "widen").mkdir()
    peak, vault, rows, stderr = _build(tmp_path / "widen", helper, make44, ["-j2"], mode="widen")
    assert (peak, _relayed(rows), len(vault)) == (4, [], 3) and "forced" not in stderr, (peak, rows, stderr)
    (tmp_path / "off").mkdir()
    _, _, rows, stderr = _build(tmp_path / "off", helper, make44, ["-j2"], mode="off")
    assert _relayed(rows) == [] and "-j2 forced in submake" in stderr, stderr


@pytest.mark.parametrize("jargs, top", [(["-j1"], 1), (["-j"], 4)])
def test_j1_stays_a_pin_and_a_bare_j_joins_the_parent(tmp_path, helper, make44, jargs, top):
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, jargs, jobs=8)
    assert _relayed(rows) == [] and len(vault) == len(SEED) and peak <= top, (peak, rows, stderr)
    assert ("forced in submake" in stderr) == (jargs == ["-j1"]), stderr


def test_a_recursive_make_comes_back_through_the_wrapper(tmp_path, helper, make44):
    """The top make has no -j: it runs by its name, so its recipe's `$(MAKE) -j2` finds the wrapper."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work)
    (work / "Top.mk").write_text("all:\n\t+$(MAKE) -j2 -f Makefile\n")
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    proc = subprocess.run(["make", "-f", "Top.mk"], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    peak, _, _ = jobserver_peak.peak(tmp_path / "widths.log")
    vault = os.read(fd, 64)
    os.close(fd)
    assert peak == 2, peak
    _balanced(_rows(tmp_path / "ledger.jsonl"), vault, 2)


SPELLINGS = {
    "-j 8 all": ("8", "all"),
    "-j8 all": ("8", "all"),
    "--jobs=8 all": ("8", "all"),
    "--jobs 8 all": ("8", "all"),
    "-kj8 all": ("8", "-k all"),
    "-kj 8 all": ("8", "-k all"),
    "-C d -j8 all": ("8", "-C d all"),
    "-j4 -C -j8": ("4", "-C -j8"),
    "-j4 -C dir -j8": ("8", "-C dir"),
    "-kj4 -f Inner.mk": ("4", "-k -f Inner.mk"),
    "-Cj8 all": ("", "-Cj8 all"),
    "-l 8 -j": ("unlimited", "-l 8"),
    "-j -k": ("unlimited", "-k"),
    "-j1 x": ("1", "x"),
    "-- -j8": ("", "-- -j8"),
    "V=-j8 all": ("", "V=-j8 all"),
    "-j04 all": ("4", "all"),
    "-j 04 all": ("4", "all"),
    "--jobs=04 all": ("4", "all"),
    "--jobs 004 all": ("4", "all"),
    "-kj04 all": ("4", "-k all"),
    "-j010 all": ("10", "all"),
    "-j00 all": ("0", "all"),
    "-j0 all": ("0", "all"),
    "-j+4 all": ("4", "all"),
    "--jobs=+04 all": ("4", "all"),
    "-kj+4 all": ("4", "-k all"),
    "-j+ all": ("+", "all"),
    "-j +4 all": ("unlimited", "+4 all"),
    "-j4294967297 all": ("1", "all"),
}


@pytest.mark.parametrize("words", SPELLINGS)
def test_the_wrapper_reads_every_spelling_of_the_width(words):
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; echo "$bga_mw|$*"'
    out = subprocess.run(["sh", "-c", script, "make", *words.split()], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "|".join(SPELLINGS[words]), out
    assert pool_escapes.jobs_word(words.split()) == SPELLINGS[words][0], "the classifier reads what the wrapper does"


#: UX-1632/1710: a command-line MAKEFLAGS or GNUMAKEFLAGS assignment's width, read off make 4.4.1's own parallelism
#: (12 jobs) or its recipes' MAKEFLAGS under an inherited auth, and the args the wrapper hands make with every -j
#: dropped from the assignment.
ASSIGNED = {
    ("MAKEFLAGS=-j8", "all"): ("8", "[MAKEFLAGS=][all]"),
    ("MAKEFLAGS+=-j8", "all"): ("8", "[MAKEFLAGS+=-][all]"),
    ("MAKEFLAGS=kj8",): ("8", "[MAKEFLAGS=-k]"),
    ("MAKEFLAGS=k -j8 X=1",): ("8", "[MAKEFLAGS=-k X=1]"),
    ("MAKEFLAGS=-j 8\t-k",): ("8", "[MAKEFLAGS=-k]"),
    ("MAKEFLAGS += -j8",): ("8", "[MAKEFLAGS+=-]"),
    ("--", "MAKEFLAGS+=-j8", "all"): ("8", "[--][MAKEFLAGS+=-][all]"),
    ("MAKEFLAGS:::=-j5",): ("5", "[MAKEFLAGS:::=]"),
    ("MAKEFLAGS=-j0 -j8",): ("8", "[MAKEFLAGS=-j0]"),
    ("MAKEFLAGS=-j8 -- -j3",): ("8", "[MAKEFLAGS=-- -j3]"),
    ("MAKEFLAGS=-j8", "MAKEFLAGS+=-k"): ("8", "[MAKEFLAGS=][MAKEFLAGS+=-k]"),
    ("MAKEFLAGS=-j",): ("unlimited", "[MAKEFLAGS=]"),
    ("-j3", "MAKEFLAGS=-j8"): ("3", "[MAKEFLAGS=]"),
    ("--", "MAKEFLAGS=-j8"): ("8", "[--][MAKEFLAGS=]"),
    ("MAKEFLAGS=X=1 j8",): ("", "[MAKEFLAGS=X=1 j8]"),
    ("MAKEFLAGS=-- -j8",): ("", "[MAKEFLAGS=-- -j8]"),
    ("MAKEFLAGS=-j8", "MAKEFLAGS=-k"): ("8", "[MAKEFLAGS=][MAKEFLAGS=-k]"),
    ("MAKEFLAGS=-I", "MAKEFLAGS+=-j8"): ("", "[MAKEFLAGS=-I][MAKEFLAGS+=-j8]"),
    ("MAKEFLAGS=-j8\n-k",): ("", "[MAKEFLAGS=-j8\n-k]"),
    ("-C", "MAKEFLAGS=-j8"): ("", "[-C][MAKEFLAGS=-j8]"),
    ("MAKEFLAGS?=-j8",): ("", "[MAKEFLAGS?=-j8]"),
    ("MAKEFLAGS=-j8 n", "all"): ("8", "[MAKEFLAGS=- n][all]"),
    ("MAKEFLAGS=-j8", "MAKEFLAGS+=n"): ("8", "[MAKEFLAGS=][MAKEFLAGS+=- n]"),
    ("MAKEFLAGS=", "MAKEFLAGS+=j8"): ("8", "[MAKEFLAGS=][MAKEFLAGS+=-]"),
    (" MAKEFLAGS=-j8",): ("8", "[MAKEFLAGS=]"),
    ("MAKEFLAGS=n -j8",): ("8", "[MAKEFLAGS=-n]"),
    ("MAKEFLAGS+=j8",): ("", "[MAKEFLAGS+=j8]"),
    ("MAKEFLAGS=-j -j0",): ("unlimited", "[MAKEFLAGS=-j0]"),
    ("MAKEFLAGS=-j2 -- k", "MAKEFLAGS+=-j3"): ("3", "[MAKEFLAGS=-- k][MAKEFLAGS+=-]"),
    ("GNUMAKEFLAGS=-j8",): ("8", "[GNUMAKEFLAGS=]"),
    ("GNUMAKEFLAGS=j8",): ("8", "[GNUMAKEFLAGS=]"),
    ("GNUMAKEFLAGS?=-j8",): ("8", "[GNUMAKEFLAGS?=]"),
    ("-j3", "GNUMAKEFLAGS=-j8"): ("3", "[GNUMAKEFLAGS=]"),
    ("GNUMAKEFLAGS=-j8", "MAKEFLAGS=-j5"): ("5", "[GNUMAKEFLAGS=][MAKEFLAGS=]"),
    ("GNUMAKEFLAGS=-j8", "MAKEFLAGS=-k"): ("8", "[GNUMAKEFLAGS=][MAKEFLAGS=-k]"),
    ("GNUMAKEFLAGS=-j8", "MAKEFLAGS=-j0"): ("8", "[GNUMAKEFLAGS=][MAKEFLAGS=-j0]"),
    ("GNUMAKEFLAGS=-j", "MAKEFLAGS=-k"): ("unlimited", "[GNUMAKEFLAGS=][MAKEFLAGS=-k]"),
    ("GNUMAKEFLAGS=-- -j8",): ("", "[GNUMAKEFLAGS=-- -j8]"),
    # Breaker, round 203: GNUMAKEFLAGS' `+=` reads on past `--`; any isspace leads. Fail closed (pass 2): `?=` sets,
    # and a -j dropped where the fold then reads none still relays.
    ("GNUMAKEFLAGS=-j8", "GNUMAKEFLAGS?=-k"): ("8", "[GNUMAKEFLAGS=][GNUMAKEFLAGS?=-k]"),
    ("GNUMAKEFLAGS?=-j8", "GNUMAKEFLAGS?=-j3"): ("3", "[GNUMAKEFLAGS?=][GNUMAKEFLAGS?=]"),
    ("GNUMAKEFLAGS=-j8 --", "GNUMAKEFLAGS+=-j3"): ("8", "[GNUMAKEFLAGS=--][GNUMAKEFLAGS+=-j3]"),
    ("\nMAKEFLAGS=-j8",): ("8", "[MAKEFLAGS=]"),
    ("\v\fGNUMAKEFLAGS=-j8",): ("8", "[GNUMAKEFLAGS=]"),
    ("MAKEFLAGS?=-j$(N)",): ("", "[MAKEFLAGS?=-j$(N)]"),
    # The breaker on that fix: isspace after the name and after the operator; `--` keeps a `+=` value's first word.
    ("MAKEFLAGS \v=-j8",): ("8", "[MAKEFLAGS=]"),
    ("MAKEFLAGS \n+=-j8",): ("8", "[MAKEFLAGS+=-]"),
    ("GNUMAKEFLAGS \r=-j8",): ("8", "[GNUMAKEFLAGS=]"),
    ("MAKEFLAGS+=\v-j8",): ("8", "[MAKEFLAGS+=-]"),
    ("GNUMAKEFLAGS=-k", "GNUMAKEFLAGS+=\n-j8"): ("8", "[GNUMAKEFLAGS=-k][GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS=-j3", "MAKEFLAGS=\v-- -j8"): ("3", "[GNUMAKEFLAGS=][MAKEFLAGS=\v-- -j8]"),
    ("MAKEFLAGS=--", "MAKEFLAGS+=j8"): ("", "[MAKEFLAGS=--][MAKEFLAGS+=j8]"),
    # The breaker on that: only a blank ends a name before isspace; an emptied append stays (make 4.4.1, measured).
    ("MAKEFLAGS=-j8", "MAKEFLAGS\v=-k"): ("8", "[MAKEFLAGS=][MAKEFLAGS\v=-k]"),
    ("GNUMAKEFLAGS\v=-k", "GNUMAKEFLAGS?=-j8"): ("8", "[GNUMAKEFLAGS\v=-k][GNUMAKEFLAGS?=]"),
    ("GNUMAKEFLAGS\f=-k", "GNUMAKEFLAGS+=j8"): ("8", "[GNUMAKEFLAGS\f=-k][GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS=-j8", "GNUMAKEFLAGS\v=-k"): ("8", "[GNUMAKEFLAGS=][GNUMAKEFLAGS\v=-k]"),
    ("MAKEFLAGS\n=-j8 -n",): ("", "[MAKEFLAGS\n=-j8 -n]"),
    ("GNUMAKEFLAGS+=-j2", "GNUMAKEFLAGS?=-j9"): ("9", "[GNUMAKEFLAGS+=][GNUMAKEFLAGS?=]"),
    ("MAKEFLAGS+=", "MAKEFLAGS+=-j8"): ("8", "[MAKEFLAGS+=][MAKEFLAGS+=-]"),
    # An emptied append stays as `MAKEFLAGS+=-`: the argv keeps an assignment where the user's had one (passes 4-6).
    ("MAKEFLAGS+=", "MAKEFLAGS=-k", "MAKEFLAGS+=-j8"): ("8", "[MAKEFLAGS+=][MAKEFLAGS=-k][MAKEFLAGS+=-]"),
    ("MAKEFLAGS+= ", "MAKEFLAGS+=j8", "MAKEFLAGS+=-j3"): ("3", "[MAKEFLAGS+= ][MAKEFLAGS+=j8][MAKEFLAGS+=-]"),
    # 4.4.1 segfaults when every assignment left is `?=` or an empty `+=`, in either order (fifth pass).
    ("MAKEFLAGS+=-j2", "MAKEFLAGS+="): ("2", "[MAKEFLAGS+=-][MAKEFLAGS+=]"),
    ("MAKEFLAGS?=-k", "MAKEFLAGS+=-j2"): ("2", "[MAKEFLAGS?=-k][MAKEFLAGS+=-]"),
    ("MAKEFLAGS+=-j2", "MAKEFLAGS?=", "MAKEFLAGS+=-k"): ("2", "[MAKEFLAGS+=-][MAKEFLAGS?=][MAKEFLAGS+=-k]"),
    # Steward's breaker on the catch-up: an option's value is no assignment; only the first kept word leads.
    ("-j8", "-Ifoo\\bar=baz"): ("8", "[-Ifoo\\bar=baz]"),
    ("-I$(x)=y", "-j3"): ("3", "[-I$(x)=y]"),
    ("GNUMAKEFLAGS=-j4 t X=y",): ("4", "[GNUMAKEFLAGS=- t X=y]"),
    ("MAKEFLAGS=-j4 n V=1",): ("4", "[MAKEFLAGS=- n V=1]"),
    # Pass 3 (M3): a `?=` make may not set (4.3) is no word before: the lone `-` still leads; an unread value's -j drops.
    ("GNUMAKEFLAGS?=x", "GNUMAKEFLAGS+=-j2 t"): ("2", "[GNUMAKEFLAGS?=x][GNUMAKEFLAGS+=- t]"),
    ("MAKEFLAGS=-k$(E) -j8",): ("8", "[MAKEFLAGS=-k$(E)]"),
    ("MAKEFLAGS=-j8", "GNUMAKEFLAGS=", "GNUMAKEFLAGS?=-j$(N)", "N=16"): (
        "8",
        "[MAKEFLAGS=][GNUMAKEFLAGS=][GNUMAKEFLAGS?=-j$(N)][N=16]",
    ),
}
#: The wrapper's own condition: an inherited auth, and no GNUMAKEFLAGS in the environment.
UNDER_A_POOL = {k: v for k, v in os.environ.items() if k != "GNUMAKEFLAGS"} | {"MAKEFLAGS": " --jobserver-auth=fifo:/x"}


@pytest.mark.parametrize("shell", [sh for sh in ("dash", "bash") if shutil.which(sh)])
@pytest.mark.parametrize("args", ASSIGNED, ids=repr)
def test_a_command_line_makeflags_width_is_read_and_dropped(shell, args):
    script = (
        f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; printf "%s|" "$bga_mw"; '
        'for a do printf "[%s]" "$a"; done'
    )
    out = subprocess.run(
        [shell, "-euc", script, "make", *args], capture_output=True, text=True, check=True, env=UNDER_A_POOL
    )
    assert out.stdout == "|".join(ASSIGNED[args]), out
    assert pool_escapes.jobs_word(list(args)) == ASSIGNED[args][0], "the classifier reads what the wrapper does"


#: UX-1710/1711: an assignment make expands (`$`, `\\`, in its name or a MAKEFLAGS value) or runs (`!=`): the scan
#: names it and fails closed, relaying at the width it did read, the pool's (`unlimited`) where that is none or 1 and
#: no option's -j proves it (steward's breaker, pass 2).
UNREAD = {
    ("MAKEFLAGS!=echo -j8",): "unlimited",
    ("GNUMAKEFLAGS!=echo -j8",): "unlimited",
    ("MAKEFLAGS=-j$(N)", "N=8"): "unlimited",
    ("MAKEFLAGS=$(J)", "J=-j8"): "unlimited",
    ("MAKE$(E)FLAGS=-j8",): "unlimited",
    ("MAKEFLAGS=-j\\8",): "unlimited",
    ("GNUMAKEFLAGS=-j$(N)", "N=8"): "unlimited",
    ("all", "--", "MAKEFLAGS=-j$(N)"): "unlimited",
    ("-j3", "MAKEFLAGS=-j$(N)", "N=8"): "3",
    ("-j3", "MAKEFLAGS=-j\\8"): "3",
    ("-j1", "A$(B)=1"): "1",
    ("MAKEFLAGS=-j1", "A$(B)=1"): "1",
    ("MAKEFLAGS=-k$(E) -j8",): "8",
    ("MAKEFLAGS=-k$(E) -j", "A=1"): ("unlimited", "unlimited"),
    ("MAKEFLAGS=-j4", "A$(B)=1"): "4",
    # N1: make's -l eats a next word led by a digit or `.`, which then reads as an unread assignment.
    ("-j8", "-l", "999$(X)=y"): "8",
    ("-j8", "--load-average", ".5$(b)=c"): "8",
}


@pytest.mark.parametrize("shell", [sh for sh in ("dash", "bash") if shutil.which(sh)])
@pytest.mark.parametrize("args", UNREAD, ids=repr)
def test_an_assignment_make_expands_or_runs_is_named_and_relayed(shell, args):
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; printf "%s|%s" "$bga_mw" "$bga_unread"'
    out = subprocess.run([shell, "-uc", script, "make", *args], capture_output=True, text=True, env=UNDER_A_POOL)
    # The classifier leaves the pool's fallback unknown: an unread word alone proves no escape (Codex on #392).
    fallback = pool_escapes.UNREAD if UNREAD[args] == "unlimited" else UNREAD[args]
    wrapper, classed = UNREAD[args] if isinstance(UNREAD[args], tuple) else (UNREAD[args], fallback)
    assert out.returncode == 0 and out.stdout.startswith(f"{wrapper}|"), out
    assert out.stdout.split("|", 1)[1] in args, out
    assert pool_escapes.jobs_word(list(args)) == classed, "the classifier reads what the wrapper relays at"


#: Breaker, round 203: make 4.4.1 segfaults when every MAKEFLAGS assignment left is `?=` or an empty `+=`.
SEGV_WORDS = ["MAKEFLAGS+=-j2", "MAKEFLAGS+=", "MAKEFLAGS?=-k", "MAKEFLAGS?=", "MAKEFLAGS=-k", "MAKEFLAGS+=-k"]


def test_the_rewrite_adds_no_segfault_the_users_argv_did_not_have(tmp_path, make44):
    """Every argv of up to three of `SEGV_WORDS`: make 4.4.1 on the rewrite crashes only where it does on the argv."""
    fifo = tmp_path / "pool"
    os.mkfifo(fifo)
    (tmp_path / "Makefile").write_text("all: ; @:\n")
    env = {k: v for k, v in os.environ.items() if k != "GNUMAKEFLAGS"} | {"MAKEFLAGS": f" --jobserver-auth=fifo:{fifo}"}
    keep = os.open(fifo, os.O_RDWR)
    os.write(keep, b"xxx")
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; for a do printf "%s\\0" "$a"; done'
    argvs = [[a] for a in SEGV_WORDS] + [[a, b] for a in SEGV_WORDS for b in SEGV_WORDS]
    argvs += [[a, b, c] for a in SEGV_WORDS[:4] for b in SEGV_WORDS[:4] for c in SEGV_WORDS[:4]]

    def crashed(args):
        done = subprocess.run(
            [str(make44 / "make"), "-C", str(tmp_path), *args], capture_output=True, env=env, timeout=30
        )
        return done.returncode in (-11, 139)

    try:
        new = []
        for args in argvs:
            rewrite = subprocess.run(["dash", "-c", script, "make", *args], capture_output=True, env=env, check=True)
            words = rewrite.stdout.decode().split("\0")[:-1]
            if crashed(words) and not crashed(args):
                new.append((args, words))
    finally:
        os.close(keep)
    assert new == [], new


@pytest.mark.parametrize("args", [["-t", "MAKEFLAGS+=-j8", "all"], ["-t", "MAKEFLAGS+=\v-j8", "all"]], ids=repr)
def test_a_rewritten_assignment_still_stops_options_at_the_sub_make(tmp_path, make44, args):
    """Breaker, sixth pass: dropping the emptied append let `-t` reach `$(MAKE)` (out touched, not built)."""
    (tmp_path / "Makefile").write_text("all: ; @$(MAKE) -f T.mk\n")
    (tmp_path / "T.mk").write_text("t: ; @echo built > out\n")
    env = {k: v for k, v in os.environ.items() if k not in ("GNUMAKEFLAGS", "MAKEFLAGS", "MFLAGS")}
    env["PATH"] = f"{make44}:{env['PATH']}"
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; for a do printf "%s\\0" "$a"; done'
    words = subprocess.run(["dash", "-c", script, "make", *args], capture_output=True, env=env, check=True).stdout
    outs = []
    for argv in (args, words.decode().split("\0")[:-1]):
        (tmp_path / "out").unlink(missing_ok=True)
        subprocess.run([str(make44 / "make"), "-C", str(tmp_path), *argv], capture_output=True, env=env, timeout=30)
        outs.append((tmp_path / "out").read_text() if (tmp_path / "out").exists() else None)
    assert outs[1] == outs[0] == "built\n", outs


@pytest.mark.parametrize("args", [["MAKEFLAGS=-j8 n", "all"], ["MAKEFLAGS=-j8", "MAKEFLAGS+=n", "all"]], ids=repr)
def test_a_dropped_width_promotes_no_word_to_a_switch(tmp_path, helper, make44, args):
    """Breaker, round 194: `MAKEFLAGS=n` reads as `-n`, so every recipe was a dry run (no `+` here to hide it)."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, args, recipe="ld.lld", acquire_ms=50)
    assert 0 < peak <= 4, f"{peak} at once under a pool of 4"
    _balanced(rows, vault, 8)


@pytest.mark.parametrize("word", ["MAKEFLAGS=-j8", "MAKEFLAGS+=-j8", "GNUMAKEFLAGS=-j8"])
def test_a_command_line_makeflags_width_is_a_ceiling_inside_the_pool(tmp_path, helper, make44, word):
    """make reads the assignment's -j8 beside an inherited auth as a pool of its own (peak 11 before UX-1632)."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, [word, "all"], acquire_ms=50)
    assert peak <= 4, f"{peak} at once under a pool of 4 with {word}"
    assert "resetting jobserver mode" not in stderr, stderr
    _balanced(rows, vault, 8)


@pytest.mark.parametrize(
    "args",
    [
        ["MAKEFLAGS=$(J)", "J=-k"],
        ["MAKE$(E)FLAGS=-k"],
        ["MAKEFLAGS!=echo -k"],
        ["-j3", "A$(B)=1"],
        ["-j8", "-l", "999$(X)=y"],
    ],
    ids=repr,
)
def test_an_assignment_the_wrapper_cannot_read_is_named_and_kept_inside_the_pool(tmp_path, helper, make44, args):
    """Steward's breaker, pass 2: an unread word exec'd make untouched, `-j8 -l '999$(X)=y'` at 8 under a pool of 4."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, [*args, "all"], acquire_ms=50)
    unread = next(a for a in args if "=" in a and a != "J=-k")
    how = "relayed at -j" if args[0].startswith("-j") else "run on the pool's auth"
    assert f"'{unread}' is an assignment make expands or runs: {how}" in stderr, stderr
    assert 0 < peak <= 4, f"{peak} at once under a pool of 4 with {args}"
    assert "forced in submake" not in stderr, stderr
    if args[0].startswith("-j"):
        _balanced(rows, vault, int(args[0][2:]))
    else:
        assert _relayed(rows) == [] and len(vault) == len(SEED), (rows, vault)


#: Breaker pass 3 on the UX-1847 exec: (args, peak bound, relay width or None, the notice's tail).
BESIDE_UNREAD = {
    ("-j8", "MAKEFLAGS=$(E)"): (4, 8, "relayed at -j8"),
    ("-j8", "GNUMAKEFLAGS=$(E)"): (4, 8, "relayed at -j8"),
    ("-j8", "MAKEFLAGS!=echo"): (4, 8, "relayed at -j8"),
    ("-j3", "MAKEFLAGS+=$(E)"): (3, 3, "relayed at -j3"),
    ("MAKEFLAGS=-k$(E) -j8",): (4, 8, "relayed at -j8"),
    ("MAKEFLAGS=-j1", "A$(B)=1"): (1, None, "run serial"),
}


@pytest.mark.parametrize("args", BESIDE_UNREAD, ids=repr)
def test_a_width_beside_an_unread_word_is_relayed_and_a_pin_stays_serial(tmp_path, helper, make44, args):
    """Steward's breaker, pass 3: kept in the argv, `-j8` beside `MAKEFLAGS=$(E)` reset make to 8 under 4 (main 4)."""
    bound, relay, how = BESIDE_UNREAD[args]
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, [*args, "all"], acquire_ms=50)
    unread = next(a for a in args if "$" in a or "!=" in a)
    assert f"'{unread}' is an assignment make expands or runs: {how}\n" in stderr, stderr
    assert 0 < peak <= bound, f"{peak} at once with {args}"
    if relay:
        _balanced(rows, vault, relay)
    else:
        assert _relayed(rows) == [], rows


def test_a_closed_stderr_does_not_stop_the_build(tmp_path, helper, make44):
    """Steward's breaker: the unread word's notice took SIGPIPE on a stderr no one reads, rc -13 before make ran."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work)
    fd, auth, fds = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    read, write = os.pipe()
    os.close(read)
    proc = subprocess.run(
        ["make", "A$(B)=1", "all"],
        cwd=work,
        env=env,
        pass_fds=fds,
        stdout=subprocess.DEVNULL,
        stderr=write,
        timeout=120,
    )
    os.close(write)
    for extra in [*fds, fd]:
        os.close(extra)
    assert proc.returncode == 0 and len(jobserver_peak.peak(tmp_path / "widths.log")[1]) == 16, proc


def test_the_unread_notice_names_the_word_as_written(tmp_path, helper, make44):
    """Steward's breaker: dash's `echo` read `\\c` in the word and cut the line at it."""
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work)
    fd, auth, fds = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    proc = subprocess.run(
        ["make", "V\\cX\\n=1", "all"], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True, timeout=120
    )
    for extra in [*fds, fd]:
        os.close(extra)
    assert "bga: make: 'V\\cX\\n=1' is an assignment make expands or runs: run on the pool's auth\n" in proc.stderr, (
        proc
    )


#: GNUMAKEFLAGS as make may start with it: the environment, or a parent's past its `--`. The scan fails closed and
#: reads none of it: make clears the environment's once read (N2), a parent's escaped blank is no word (N3).
GNU_SET = {
    ("GNUMAKEFLAGS?=-j8", "", ""): ("8", "[GNUMAKEFLAGS?=]"),
    ("GNUMAKEFLAGS?=-j8", "-k", ""): ("8", "[GNUMAKEFLAGS?=]"),
    ("GNUMAKEFLAGS+=j8", "-k", ""): ("8", "[GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS+=j8", " ", ""): ("8", "[GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS+=j3", None, " -- GNUMAKEFLAGS=-k"): ("3", "[GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS?=-j8", None, " -- X=a\\ GNUMAKEFLAGS=-k"): ("8", "[GNUMAKEFLAGS?=]"),
    ("GNUMAKEFLAGS+=j8", None, " -- GNUMAKEFLAGS=$$(X)"): ("8", "[GNUMAKEFLAGS+=]"),
    ("GNUMAKEFLAGS+=-j4 t", "-k", ""): ("4", "[GNUMAKEFLAGS+=- t]"),
}


@pytest.mark.parametrize("shell", [sh for sh in ("dash", "bash") if shutil.which(sh)])
@pytest.mark.parametrize("case", GNU_SET, ids=repr)
def test_a_gnumakeflags_make_may_start_with_is_never_read_as_a_word_before(shell, case):
    word, environ, inherited = case
    env = dict(UNDER_A_POOL)
    if environ is not None:
        env["GNUMAKEFLAGS"] = environ
    env["MAKEFLAGS"] += inherited
    script = (
        f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs "$@")"; printf "%s|" "$bga_mw"; '
        'for a do printf "[%s]" "$a"; done'
    )
    out = subprocess.run([shell, "-c", script, "make", word], capture_output=True, text=True, env=env, check=True)
    assert out.stdout == "|".join(GNU_SET[case]), out
    assert pool_escapes.jobs_word([word]) == GNU_SET[case][0], "the classifier reads what the wrapper does"


@pytest.mark.parametrize("real", ["fails", "hangs", "4.4.1"])
def test_the_scan_asks_the_real_make_nothing(real, make44, tmp_path):
    """Steward's breaker, pass 2 (N7): a `--help` probe failed open and unbounded; a GNUMAKEFLAGS `?=` reads alike."""
    path = make44 / "make"
    if real != "4.4.1":
        path = tmp_path / "make"
        path.write_text({"fails": "#!/bin/sh\nexit 2\n", "hangs": "#!/bin/sh\nexec sleep 30\n"}[real])
        path.chmod(0o755)
    script = f'real="$1"; shift; . "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; printf %s "$bga_mw"'
    out = subprocess.run(
        ["dash", "-c", script, "make", str(path), "GNUMAKEFLAGS?=-j2"],
        capture_output=True,
        text=True,
        env=UNDER_A_POOL,
        timeout=10,
    )
    assert out.stdout == "2", out


def _scanned(args, shell="sh"):
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; printf %s "$bga_mw"'
    return subprocess.run([shell, "-c", script, "make", *args], capture_output=True, text=True, check=True).stdout


@pytest.mark.parametrize("args", [["-j8\n"], ["-j", "8\n"], ["--jobs=8\n"], ["--jobs", "8\n"], ["-j08\n"], ["-j+8\n"]])
def test_a_width_with_a_trailing_newline_is_no_width(args):
    """Breaker on #365's Codex answers: `$` matched before a final newline, so `-j8<NL>` (make: rc 2) read as 8."""
    assert pool_escapes.jobs_word(args) == _scanned(args) and _scanned(args) not in ("8", "08"), _scanned(args)
    framed = " ".join(["make", *args]).replace("\n", "\\x0a")
    assert pool_escapes.width(framed, "whole") != 8 and pool_escapes.width("make -j8", "whole") == 8


@pytest.mark.parametrize("tail", ["8", "8" + "0" * 50000, "0", "1" * 50000], ids=["8", "8 then zeros", "0", "ones"])
def test_a_long_zero_padded_width_is_read_in_linear_time(tail):
    """Breaker on #365's Codex answers: one `${w#0}` per zero cost 54 s in dash for 131000 of them."""
    word = "0" * 50000 + tail
    start = time.monotonic()
    found = _scanned(["-j" + word], shutil.which("dash") or "sh")
    assert time.monotonic() - start < 1.0, time.monotonic() - start
    # make 4.4.1 reads past 2^64-1 as UINT_MAX, no -j at all (UX-1563)
    assert found == pool_escapes.jobs_word(["-j" + word]) == {"8": "8", "0": "0"}.get(tail, "4294967295")


def _scan_cpu(args, env):
    """The dash child's CPU seconds for one scan: a loaded runner stretches the wall, not the CPU (UX-1670)."""
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; printf %s "$bga_mw"'
    done = subprocess.run(["dash", "-c", script, "make", *args], capture_output=True, text=True, env=env, timeout=240)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime), done.stdout


@pytest.mark.skipif(not shutil.which("dash"), reason="this shell is not installed on the host")
@pytest.mark.parametrize("where", ["word", "inherited"])
def test_leading_blanks_are_read_in_linear_time(where):
    """Breaker, round 203: a strip of leading blanks per `=` word and per inherited MAKEFLAGS was x16 per 4x blanks."""

    def run(n):
        args, env = (
            ([" " * n + "X=1", "-j3"], UNDER_A_POOL)
            if where == "word"
            else (["-j3"], UNDER_A_POOL | {"MAKEFLAGS": " " * n + "--jobserver-auth=fifo:/x"})
        )
        return min((_scan_cpu(args, env) for _ in range(2)), key=lambda r: r[0])

    small, _ = run(25000)
    large, out = run(100000)
    assert out == "3"
    assert large < 8 * max(small, 0.05), (small, large)


@pytest.mark.parametrize("jargs", [["-j08"], ["-j", "08"], ["--jobs=08"], ["-kj08"], ["-j+8"]])
def test_a_zero_padded_width_is_relayed_like_its_number(tmp_path, helper, make44, jargs):
    """Codex on #365: `-j08` matched `0*` and left the pool (peak 8 under a pool of 4, make's reset); `-j+8` too."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, jargs, mode="adaptive", jobs=8, acquire_ms=50)
    assert peak <= 4 and "forced in submake" not in stderr, (peak, stderr)
    _balanced(rows, vault, 8)


#: UX-1559: args -> (make 4.4.1's width, None when it refuses; the wrapper's and jobs_word's read). strtoul skips
#: C-locale whitespace before a width; a separate word is a width only when all digits.
WHITESPACE = {
    ("-j 8",): ("8", "8"),
    ("-j\t4",): ("4", "4"),
    ("-j\n4",): ("4", "4"),
    ("-j\v4",): ("4", "4"),
    ("-j\f4",): ("4", "4"),
    ("-j\r4",): ("4", "4"),
    ("--jobs= +08",): ("8", "8"),
    ("-kj \t\v8",): ("8", "8"),
    ("-j", " 8"): ("unlimited", "unlimited"),
    ("-j 8 ",): (None, " 8 "),
    ("-j 8 9",): (None, " 8 9"),
    ("-j\x1c8",): (None, "\x1c8"),
}


def _makes_width(make_dir, args, work):
    """make's own reading of `args`: the -j in the MAKEFLAGS it hands its recipe, None when it refuses them."""
    (work / "Makefile").write_text(
        ".PHONY: all FORCE\nall:\n\t@echo 'MF=$(MAKEFLAGS)'\nFORCE:\n%: FORCE\n\t@echo 'MF=$(MAKEFLAGS)'\n"
    )
    env = jobserver_peak.clean_env([make_dir])
    done = subprocess.run(["make", *args], cwd=work, env=env, capture_output=True, text=True, timeout=30)
    flags = done.stdout.partition("MF=")[2].splitlines()
    if done.returncode or not flags:
        return None  # refused, or no recipe run (`-q`, `-t`)
    hit = re.search(r"(?:^| )-j(\d*)(?: |$)", flags[0])
    return "" if not hit else (hit[1] or "unlimited")


@pytest.mark.parametrize("args", WHITESPACE, ids=repr)
def test_a_width_after_whitespace_is_read_as_make_reads_it(tmp_path, make44, args):
    made, read = WHITESPACE[args]
    assert _makes_width(make44, args, tmp_path) == made
    assert _scanned(list(args)) == read == pool_escapes.jobs_word(list(args)), (_scanned(list(args)), read)


@pytest.mark.parametrize("shell", [sh for sh in ("dash", "bash") if shutil.which(sh)])
@pytest.mark.parametrize("setup, given", [("unset IFS", "unset"), ("IFS=:", ":")])
def test_the_scan_gives_back_the_callers_ifs(shell, setup, given):
    """Verifier on UX-1559: an unset IFS came back as IFS="" from a whitespace, zero or cluster split."""
    script = (
        f'. "{WRAPPERS}/_common.sh"; {setup}; bga_make_scan -j" 08" -kj7; printf "%s|%s" "$bga_mw" "${{IFS-unset}}"'
    )
    out = subprocess.run([shell, "-c", script], capture_output=True, text=True, check=True)
    assert out.stdout == f"7|{given}", out


@pytest.mark.parametrize("jargs", [["-j 8"], ["--jobs= +08"]], ids=repr)
def test_a_width_after_whitespace_is_relayed_like_its_number(tmp_path, helper, make44, jargs):
    """UX-1559: make reads `-j' 8'` as 8 (peak 8 under a pool of 4, make's reset); relayed, it is a ceiling."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, jargs, mode="adaptive", jobs=8, acquire_ms=50)
    assert peak <= 4 and "forced in submake" not in stderr, (peak, stderr)
    _balanced(rows, vault, 8)


def test_a_zero_width_is_left_to_make(tmp_path, helper, make44):
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=2)
    fd, auth, fds = _pool(tmp_path, "fd")
    env = _env(tmp_path, helper, make44, auth, "adaptive")
    proc = subprocess.run(["make", "-j00"], cwd=work, env=env, pass_fds=fds, capture_output=True, text=True)
    os.close(fd)
    assert proc.returncode == 2 and "-j" in proc.stderr and _rows(tmp_path / "ledger.jsonl") == [], proc.stderr


def test_a_width_past_the_relay_is_left_to_make_and_said(tmp_path, helper):
    """`-j4295967296`: make 4.4.1 reads 1000000, past `bga-token relay`'s 999999 (it refused, and the build failed),
    so make gets it as written and the wrapper says so. A stub stands in: a make that wide fills its own pipe."""
    stub = tmp_path / "stub"
    stub.mkdir()
    (stub / "make").write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    (stub / "make").chmod(0o755)
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, stub, auth, "adaptive")
    done = subprocess.run(["make", "-j4295967296", "all"], env=env, capture_output=True, text=True, timeout=60)
    os.close(fd)
    assert done.stdout.split() == ["-j4295967296", "all"] and "past the relay's 999999" in done.stderr, done
    assert _rows(tmp_path / "ledger.jsonl") == [] and pool_escapes.width("make -j4295967296") is None


#: UX-1563: args -> (make 4.4.1's width, None when it refuses; the wrapper's and jobs_word's read). A negative wraps
#: mod 2^32 (UINT_MAX past 2^64, no -j at all); an empty value is refused; a long option resolves by its prefix.
SPELLED = {
    ("-j-4294967288",): ("8", "8"),
    ("--jobs=-4294967288",): ("8", "8"),
    ("-kj-18446744073709551608",): ("8", "8"),
    ("-j-018446744073709551608",): ("8", "8"),
    ("-j-4294967295",): ("1", "1"),
    ("-j-4294967296",): (None, "0"),
    ("-j-0",): (None, "0"),
    ("-j-18446744073709551617",): ("", "4294967295"),
    ("-j", "-4294967288"): (None, "unlimited"),
    ("-j", ""): (None, ""),
    ("--jobs", ""): (None, ""),
    ("-kj", ""): (None, ""),
    ("--jobs=",): (None, ""),
    ("-j", "", "-j8"): (None, ""),
    ("-junlimited", "-j4"): (None, "unlimited"),
    ("--what", "-j8"): ("", ""),
    ("--include", "-j8"): ("", ""),
    ("--dir", "-j8"): (None, ""),
    ("--fil", "-j8"): (None, ""),
    ("--ev", "-j8"): (None, ""),
    ("--jobserver-a", "-j8"): ("1", ""),
    ("--mak", "Makefile", "-j3"): ("3", "3"),
    ("--jo", "8"): (None, ""),
    ("--assume", "x", "-j3"): (None, "3"),
    ("-j4294967304",): ("8", "8"),
    ("-j4294967297",): ("1", "1"),
    ("-j30064771080",): ("8", "8"),
    ("-j-30064771064",): ("8", "8"),
    ("-j-18446744073709551615",): ("1", "1"),
    ("-j-18446744073709551616",): ("", "4294967295"),
    ("-j18446744073709551615",): ("", "4294967295"),
    ("-j18446744069414584328",): ("8", "8"),
}


@pytest.mark.parametrize("args", SPELLED, ids=repr)
def test_a_negative_empty_or_abbreviated_spelling_is_read_as_make_reads_it(tmp_path, make44, args):
    made, read = SPELLED[args]
    assert _makes_width(make44, args, tmp_path) == made
    assert _scanned(list(args)) == read == pool_escapes.jobs_word(list(args)), (_scanned(list(args)), read)


_LONGS = re.findall(
    r"(?:^|\s)([a-z-]+):", (WRAPPERS / "_common.sh").read_text().partition("bga_make_longs='")[2].split("'")[0]
)


def test_every_long_option_prefix_takes_the_next_word_as_make_does(tmp_path, make44):
    """Each prefix of each of make 4.4.1's long options before `-j8`: where make runs, -j8 is a width to both or neither."""
    quiet = ("help", "version", "print-data-base")  # print and exit, or print a database holding `MF=`
    prefixes = {n[:k] for n in _LONGS for k in range(1, len(n) + 1)}
    wrong = []
    for prefix in sorted(p for p in prefixes if not all(n in quiet for n in _LONGS if n.startswith(p))):
        args = [f"--{prefix}", "-j8"]
        made = _makes_width(make44, args, tmp_path)
        if made is not None and (made == "8") != (_scanned(args) == "8"):
            wrong.append((prefix, made, _scanned(args)))
    assert len(_LONGS) == 44 and not wrong, wrong


def _wrapped(tmp_path, helper, make_dir, args):
    """`make ARGS` through the wrapper beside a FIFO pool's auth: (rc, the MAKEFLAGS its recipe sees less the auth)."""
    work = tmp_path / "work"
    work.mkdir(exist_ok=True)
    (work / "Makefile").write_text(".PHONY: all FORCE\nall:\n\t@echo 'MF=$(MAKEFLAGS)'\nFORCE:\n%: FORCE\n\t@:\n")
    fd, auth, _ = _pool(tmp_path, "fifo")
    env = _env(tmp_path, helper, make_dir, auth, "adaptive")
    done = subprocess.run(["make", *args], cwd=work, env=env, capture_output=True, text=True, timeout=60)
    os.close(fd)
    flags = done.stdout.partition("MF=")[2].splitlines()[:1]
    return done.returncode, [re.sub(r" ?--jobserver-auth=\S+", "", f) for f in flags], done.stderr


@pytest.mark.parametrize("args", [["--what", "-j8"], ["--include", "-j8"], ["-j", ""], ["--jobs", ""], ["-kj", ""]])
def test_the_wrapper_leaves_a_word_make_takes_and_a_width_make_refuses_to_make(tmp_path, helper, make44, args):
    """Breaker F5/F6: `--what -j8` was rc 2 (its value dropped); `-j ''` ran unlimited where make refuses it."""
    rc, flags, stderr = _wrapped(tmp_path, helper, make44, args)
    direct = subprocess.run(
        ["make", *args, "-f", str(tmp_path / "work" / "Makefile")],
        cwd=tmp_path / "work",
        env=jobserver_peak.clean_env([make44]),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert rc == direct.returncode and flags == direct.stdout.partition("MF=")[2].splitlines()[:1], (rc, flags, stderr)


@pytest.mark.parametrize("jargs", [["-j-4294967288"], ["-j4294967304"]], ids=repr)
def test_a_wrapped_width_is_relayed_as_make_wraps_it(tmp_path, helper, make44, jargs):
    """Breaker F2, verifier on UX-1563: make 4.4.1 reads both as 8 (peak 8 under a pool of 4, make's reset); relayed,
    8 is a ceiling."""
    peak, vault, rows, stderr = _build(tmp_path, helper, make44, jargs, mode="adaptive", jobs=8, acquire_ms=50)
    assert peak <= 4 and "forced in submake" not in stderr, (peak, stderr)
    _balanced(rows, vault, 8)


def _traced(tmp_path, helper, make44, jargs, case="rows", **makefile):
    """`make JARGS` under the hook, the relay's pipe a pool of 3: `(escapes, escapes read without the ledger)`."""
    hook = tmp_path / "hook.so"
    cc = shutil.which("cc") or shutil.which("gcc")
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, **makefile)
    if case.startswith("nested"):  # the inner relay's subtree has no ledger: it writes no row
        (work / "Inner.mk").write_text((work / "Makefile").read_text())
        (work / "Makefile").write_text(f"all:\n\t+$(MAKE) {'-kj4' if case == 'nested -kj4' else '-j4'} -f Inner.mk\n")
    fd, auth, fds = _pool(tmp_path, "fd")
    if case == "no token":
        os.read(fd, len(SEED))
    env = _env(tmp_path, helper, make44, auth, "ceiling")
    if case == "refused":  # every row refused (no such directory), as ENOSPC refuses them
        env["BST_TRACE_JOBSERVER_LEDGER"] = str(tmp_path / "gone" / "ledger.jsonl")
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="relayed.bst")
    subprocess.run(["sh", "-c", f"make {jargs}"], cwd=work, env=env, pass_fds=fds, check=True, capture_output=True)
    os.close(fd)
    log, ledger = str(tmp_path / "plane2.log"), str(tmp_path / "ledger.jsonl")
    return tracer.read_jobserver_escapes(log, ledger), tracer.read_jobserver_escapes(log)


NEEDS_CC = pytest.mark.skipif(
    shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"
)


@NEEDS_CC
@pytest.mark.parametrize("case", ["rows", "no token", "refused", "nested", "nested -kj4"])
def test_the_classifier_reads_the_relays_pipe_as_inside_the_pool(tmp_path, helper, make44, case):
    """Breaker, round 184: a relay is read off its process (the wrapper's START, its make child's new pipe), so a
    relay that never acquired, whose rows were all refused, or nested under another with no ledger is no escape;
    nor one spelled `-kj4` (184b #2: the classifier read no width in it, so no relay)."""
    escapes, unread = _traced(tmp_path, helper, make44, "-j8", case, jobs=4)
    assert escapes == {} and unread == {}, (escapes, unread)


@NEEDS_CC
def test_a_makefiles_own_width_under_a_relay_is_an_escape_at_its_observed_peak(tmp_path, helper, make44):
    """Breaker, round 184: `MAKEFLAGS += -j16` under a `-j2` relay is a pool make 4.4 mints itself, out of the
    relay's reach - named, its width unknown, `width_used` the most jobs seen at once (it read 4 at a peak of 14)."""
    escapes, _ = _traced(tmp_path, helper, make44, "-j2", jobs=16, top="MAKEFLAGS += -j16\n")
    [row] = escapes["relayed.bst"]
    log = tmp_path / "widths.log"
    log.write_text(re.sub(r" ([+-])\d+$", r" \g<1>1", log.read_text(), flags=re.M))  # one job a tool, any width
    tools = jobserver_peak.peak(log)[0]
    assert (row["width"], row["width_used_source"]) == (None, "observed peak") and row["foreign_auths"], row
    assert 2 < tools <= row["width_used"] <= 16, (row["width_used"], tools)


# --- the relay under ptrace: one fault at one labelled step per run --------------------------------------

X86 = pytest.mark.skipif(platform.machine() != "x86_64", reason="the ptrace fault walk reads x86_64 registers")


def _walk(tmp_path, helper, make44, fault=None):
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, SEED)
    ledger = tmp_path / "ledger.jsonl"
    _makefile(tmp_path, jobs=4, recipe="sleep 0.1")
    env = {
        "PATH": os.environ["PATH"],
        "MAKEFLAGS": f" --jobserver-auth=fifo:{tmp_path / 'vault'}",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BST_TRACE_JOBSERVER_AUDITED": "1",
    }
    names = {os.path.realpath(tmp_path / "vault"): "vault", os.path.realpath(ledger): "ledger"}
    argv = [helper, "relay", "4", "--mode", "ceiling", "--argv0", "make", "--", str(make44 / "make"), "-s"]
    run = token_fault.trace(argv, env, names, fault, cwd=tmp_path)
    vault = os.read(fd, 64) if _readable(fd) else b""
    os.close(fd)
    return run, vault, _rows(ledger)


@pytest.fixture(scope="module")
def clean(tmp_path_factory, helper, make44):
    run, vault, rows = _walk(tmp_path_factory.mktemp("clean"), helper, make44)
    assert run.returncode == 0 and sorted(vault) == sorted(SEED) and _open(rows) == 0, (run.returncode, vault)
    return run


@X86
def test_a_clean_relay_takes_records_copies_and_gives_back(clean):
    steps = [s for s in clean.sites if s in token_fault.RELAY_STEPS["signal"]]
    assert steps[:3] == ["read vault", "write ledger acquire", "write other"], steps
    assert steps.count("read vault") == steps.count("write vault") >= 3, "every token taken went home"


#: The relay's two lost-token windows, one syscall wide, as `run`'s: a kill at the acquire row's write has read
#: the byte and named it nowhere; one at the write home has closed its row. Writing the row first would mint.
LOSES = ("write ledger acquire", "write vault")


@X86
@pytest.mark.parametrize(
    "label", ["write ledger acquire", "write other", "read other", "write ledger release", "write vault"]
)
def test_a_sigkill_at_each_relay_step_loses_only_inside_its_window(tmp_path, helper, make44, clean, label):
    fault = ((label, 0), "SIGKILL", "self")
    run, vault, rows = _walk(tmp_path, helper, make44, fault)
    lost = 1 if label in LOSES else 0
    assert run.applied and len(vault) + _open(rows) == len(SEED) - lost, (fault, vault, rows)


@X86
def test_a_child_pipe_that_refuses_the_copy_sends_the_token_home_at_once(tmp_path, helper, make44, clean):
    run, vault, rows = _walk(tmp_path, helper, make44, (("write other", 0), "ENOSPC"))
    assert run.applied and run.returncode == 0 and sorted(vault) == sorted(SEED), (vault, rows)
    assert [r["event"] for r in rows[:2]] == ["acquire", "release"], rows


@X86
@pytest.mark.parametrize("seed", range(12))
def test_a_seeded_fault_at_a_relay_step_keeps_the_books(tmp_path, helper, make44, clean, seed):
    fault = token_fault.relay_walk(seed, clean.sites)
    run, vault, rows = _walk(tmp_path, helper, make44, fault)
    where = f"fault {fault}: vault {vault!r}, rows {rows}, exit {run.returncode}"
    assert run.applied, f"the step never came: {where}"
    assert len(set(vault)) == len(vault) and set(vault) <= set(SEED), f"minted: {where}"
    if fault[1] == "SIGKILL":
        lost = 1 if fault[0][0] in LOSES else 0
        assert len(vault) + _open(rows) == len(SEED) - lost, f"read != given back + open rows - {lost}: {where}"
        return
    assert len(vault) + _open(rows) == len(SEED), f"read != given back + open rows: {where}"
    refused = fault[1] in ("ENOSPC", "short") and fault[0][0] == "write ledger release"
    assert _open(rows) == (1 if refused else 0), where
    if fault[1] in token_fault.CATCHABLE:
        assert run.returncode == -token_fault.signum(fault[1]), f"the held signal is not its death: {where}"


# --- the gate file the controller writes ----------------------------------------------------------------

GB = 1 << 30
PAGE = os.sysconf("SC_PAGE_SIZE")


def _gate_controller(tmp_path, planned_peak=None):
    """A controller over a 16-slot pool; with `planned_peak`, a `--plan` build: no measured gate on the pool's
    adds, one running `giant.bst` sandbox (1 GB live), the plan's peak its finished one, 16 GB available."""
    from tools import jobserver

    paths = {"gate": str(tmp_path / "gate"), "memory": str(tmp_path / "no-psi"), "seed": 4}
    if planned_peak is not None:
        proc = tmp_path / "proc"
        for pid, ppid, rss in ((1, 0, 8 * PAGE), (100, 1, 2 * PAGE), (101, 100, GB)):
            (proc / str(pid)).mkdir(parents=True)
            (proc / str(pid) / "stat").write_text(f"{pid} (x) S {ppid} " + "0 " * 19 + f"{rss // PAGE} 0 0\n")
        (tmp_path / "decisions.jsonl").write_text(json.dumps({"element": "giant.bst", "pid": 100}) + "\n")
        (tmp_path / "trace.log").write_text("")
        (tmp_path / "meminfo").write_text(f"MemTotal: 33554432 kB\nMemAvailable: {16 * GB // 1024} kB\n")
        paths["gate_rss"] = {
            "trace_log": str(tmp_path / "trace.log"),
            "decisions": str(tmp_path / "decisions.jsonl"),
            "peak_rss": {"giant.bst": planned_peak},
        }
        paths.update(proc_root=str(proc), meminfo=str(tmp_path / "meminfo"), self_cgroup=str(tmp_path / "none"))
    (tmp_path / "fifo").mkdir()
    _path, fd, _ = jobserver.open_jobserver(16, str(tmp_path / "fifo"), seed=4)
    return PoolController(fd, 16, capacity=16, psi_paths=paths)


def test_the_gate_file_reads_red_under_memory_pressure(tmp_path):
    controller = _gate_controller(tmp_path)
    controller.tick(busy_cores=15.0, psi_some10=0.0, psi_mem10=0.0)
    assert (tmp_path / "gate").read_text() == "green\n"
    controller.tick(busy_cores=15.0, psi_some10=0.0, psi_mem10=50.0)
    assert (tmp_path / "gate").read_text() == "red\n"


@pytest.mark.parametrize("planned, state", [(3 * GB, "red\n"), (GB, "green\n")])
def test_a_planned_builds_gate_reads_the_plans_peak(tmp_path, planned, state):
    """Planned peak x (4 pool + 1 live + 1 + 1 reserve) against 16 GB free + 1 GB live: 21 GB is red, 7 GB green."""
    controller = _gate_controller(tmp_path, planned)
    assert controller.memory_gate is None, "a --plan build's adds are the broker's to gate"
    controller.tick(busy_cores=15.0, psi_some10=0.0, psi_mem10=0.0)
    assert (tmp_path / "gate").read_text() == state
