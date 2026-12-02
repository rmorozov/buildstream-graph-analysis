"""UX-1543: a make's own `-jN` under an injected auth is a ceiling inside the pool.

Real makes (4.4.1, and 4.2.1 where staged; pins staged on first use) run behind the `make` wrapper and this
tree's static `bga-token` relay, under a pool of 4: three distinct bytes in a FIFO or pipe, one implicit slot.
Each job is a wrapped fake `ld.lld` logging its width; the peak is the summed widths over time. `-j8` peaks at
4 and `-j2` at 2 under `ceiling`, the vault gets its own bytes back, and every row is the relay's. An idle
relay holds at most one token; a SIGKILLed one leaves open rows the leak audit refunds. `adaptive` borrows
past N under an idle parent and a green gate, never with it red. The hook's classifier reads the relay's pipe
as inside the pool. A seeded fault walk (`token_fault.relay_walk`) holds the books at the relay's steps:
bytes read from the parent == bytes given back + tokens named by open acquire rows.
"""

import array
import fcntl
import json
import os
import platform
import shutil
import signal
import subprocess
import termios
import time

import pytest
import token_fault

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch
from tools.jobserver.pool import PoolController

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


def _makefile(work, jobs=16, recipe="+ld.lld"):
    names = " ".join(f"t{i}" for i in range(jobs))
    (work / "Makefile").write_text(f"all: {names}\n{names}:\n\t{recipe}\n.PHONY: all {names}\n")


def _env(tmp_path, helper, make_dir, auth, mode, gate):
    bin_dir = tmp_path / "bin"
    # 0.6 s: long beside a job's start on a loaded host, so the peak is the overlap
    jobserver_peak.fake_tool(bin_dir, "ld.lld", tmp_path / "widths.log", sleep=0.6)
    env = jobserver_peak.clean_env([WRAPPERS, make_dir, bin_dir])
    env.update(
        MAKEFLAGS=f" --jobserver-auth={auth}",
        BGA_TOKEN=helper,
        BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "ledger.jsonl"),
        BST_TRACE_JOBSERVER_AUDITED="1",
        BST_TRACE_JOBSERVER_SUBPOOL=mode,
        BST_TRACE_JOBSERVER_GATE=str(tmp_path / "gate"),
    )
    if gate:
        (tmp_path / "gate").write_text(f"{gate}\n")
    return env


def _build(tmp_path, helper, make_dir, jargs, mode="ceiling", gate="green", style="fifo", **makefile):
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, **makefile)
    fd, auth, fds = _pool(tmp_path, style)
    env = _env(tmp_path, helper, make_dir, auth, mode, gate)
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


def _balanced(rows, vault, width):
    assert sorted(vault) == sorted(SEED), f"the vault's own bytes, back: {vault!r}"
    assert rows and {r["tool"] for r in rows} == {"make-relay"}, f"only the relay writes: {rows}"
    assert {r["width"] for r in rows} == {width} and all(r["subpool"] for r in rows), rows
    assert _open(rows) == 0, rows


@pytest.mark.parametrize("style", ["fifo", "fd"])
def test_a_pool_of_four_holds_make_j8_to_four_and_the_books_balance(tmp_path, helper, real_make, style):
    peak, vault, rows, stderr = _build(tmp_path, helper, real_make, ["-j8"], style=style)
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
    env = _env(tmp_path, helper, make44, auth, "ceiling", "green")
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
    env = _env(tmp_path, helper, make44, auth, "ceiling", "green")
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
    finally:
        os.killpg(proc.pid, signal.SIGKILL)
        os.close(fd)


def test_adaptive_borrows_past_n_under_an_idle_parent_and_a_green_gate(tmp_path, helper, make44):
    peak, vault, rows, _ = _build(tmp_path, helper, make44, ["-j2"], mode="adaptive", gate="green")
    assert peak > 2, f"{peak}: adaptive held -j2 with three idle tokens and the gate green"
    _balanced(rows, vault, 2)


@pytest.mark.parametrize("gate", ["red", None])
def test_adaptive_holds_n_while_the_gate_is_not_green(tmp_path, helper, make44, gate):
    peak, vault, rows, _ = _build(tmp_path, helper, make44, ["-j2"], mode="adaptive", gate=gate)
    assert peak == 2, f"{peak} at once under -j2 with the gate {gate}"
    _balanced(rows, vault, 2)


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
    env = _env(tmp_path, helper, make44, auth, "ceiling", "green")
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
    "-Cj8 all": ("", "-Cj8 all"),
    "-l 8 -j": ("unlimited", "-l 8"),
    "-j -k": ("unlimited", "-k"),
    "-j1 x": ("1", "x"),
    "-- -j8": ("", "-- -j8"),
    "V=-j8 all": ("", "V=-j8 all"),
}


@pytest.mark.parametrize("words", SPELLINGS)
def test_the_wrapper_reads_every_spelling_of_the_width(words):
    script = f'. "{WRAPPERS}/_common.sh"; bga_make_scan "$@"; eval "set -- $(bga_make_refs $#)"; echo "$bga_mw|$*"'
    out = subprocess.run(["sh", "-c", script, "make", *words.split()], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "|".join(SPELLINGS[words]), out


@pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH")
def test_the_classifier_reads_the_relays_pipe_as_inside_the_pool(tmp_path, helper, make44):
    hook = tmp_path / "hook.so"
    cc = shutil.which("cc") or shutil.which("gcc")
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    work = tmp_path / "work"
    work.mkdir()
    _makefile(work, jobs=4)
    fd, auth, fds = _pool(tmp_path, "fd")
    env = _env(tmp_path, helper, make44, auth, "ceiling", "green")
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="relayed.bst")
    subprocess.run(["sh", "-c", "make -j8"], cwd=work, env=env, pass_fds=fds, check=True, capture_output=True)
    os.close(fd)
    ledger = str(tmp_path / "ledger.jsonl")
    assert tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"), ledger) == {}
    unread = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"))
    assert list(unread) == ["relayed.bst"], "without the relay's rows its pipe reads as a pool of its own"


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


@X86
@pytest.mark.parametrize("seed", range(12))
def test_a_seeded_fault_at_a_relay_step_keeps_the_books(tmp_path, helper, make44, clean, seed):
    fault = token_fault.relay_walk(seed, clean.sites)
    run, vault, rows = _walk(tmp_path, helper, make44, fault)
    where = f"fault {fault}: vault {vault!r}, rows {rows}, exit {run.returncode}"
    assert run.applied, f"the step never came: {where}"
    assert len(set(vault)) == len(vault) and set(vault) <= set(SEED), f"minted: {where}"
    if fault[1] == "SIGKILL":
        assert len(vault) + _open(rows) <= len(SEED), f"minted: {where}"  # a kill between a read and its row loses
        return
    assert len(vault) + _open(rows) == len(SEED), f"read != given back + open rows: {where}"
    refused = fault[1] in ("ENOSPC", "short") and fault[0][0] == "write ledger release"
    assert _open(rows) == (1 if refused else 0), where
    if fault[1] in token_fault.CATCHABLE:
        assert run.returncode == -token_fault.signum(fault[1]), f"the held signal is not its death: {where}"
