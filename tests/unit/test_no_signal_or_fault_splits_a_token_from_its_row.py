"""UX-1512: no signal or fault splits a token from its ledger row - the real static `bga-token` under
`tests/token_fault.py`, one fault at one syscall site per run, the vault seeded with distinct bytes.

After exit: the vault's bytes plus those an open `acquire` owes the audit are the bytes before (a
SIGKILL may lose, never mint); an `acquire` has at most one `release`; under a catchable signal or
fault no `acquire` stays open unless its release row was refused, and only under an auditor does it then
owe what was held; a held signal is the helper's death. Every signal `token_fault.CATCHABLE` names is
sent before the fork, while the tool runs (forwarded: the tool, which ignores it, names the helper as its
sender) and after the reap. The five #359/#362 seeds run by name.
"""

import collections
import inspect
import json
import os
import platform
import random
import re
import signal
import sys
import time

import pytest
import token_fault

from tests.jobserver_harness import Harness

X86_ONLY = "the ptrace fault walk reads x86_64 registers"
pytestmark = pytest.mark.skipif(platform.machine() != "x86_64", reason=X86_ONLY)

SEED = b"abc"
CAP = 2
BUDGET_MS = 200
SIGNALS = [(sig, whom) for sig in token_fault.CATCHABLE for whom in ("self", "group")]
#: The tool blocks every signal, says it is ready, and writes down the first that comes and who sent it.
TOOL = """import signal, sys
ready, record, wait = sys.argv[1:]
every = signal.valid_signals() - {signal.SIGKILL, signal.SIGSTOP}
signal.pthread_sigmask(signal.SIG_BLOCK, every)
open(ready, "w").close()
info = signal.sigtimedwait(every, float(wait))
if info:
    open(record, "w").write(f"{info.si_signo} {info.si_pid}")
"""
QUICK, LINGER = 0.05, 3.0  # the tool's wait for a signal: a clean run's, and one a signal is sent into


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


def _setup(tmp_path, audited=True, prefill=b""):
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, SEED)
    ledger.write_bytes(prefill)
    env = {
        "PATH": os.environ["PATH"],
        "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
    }
    if audited:
        env["BST_TRACE_JOBSERVER_AUDITED"] = "1"
    names = {os.path.realpath(vault): "vault", os.path.realpath(ledger): "ledger"}
    return fd, ledger, env, names


def _head(helper):
    return [helper, "run", "--tool", "ld.lld", "--cap", str(CAP), "--budget-ms", str(BUDGET_MS), "--"]


def _drain(fd):
    try:
        return os.read(fd, 4096)
    except BlockingIOError:
        return b""
    finally:
        os.close(fd)


def _rows(ledger):
    rows = []
    for line in ledger.read_text().splitlines() if ledger.exists() else []:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue  # a row cut short (the helper read it as refused), or the prefill's blank lines
    return rows


def _ready(tmp_path):
    """The tool has blocked its signals: one sent now is one it records, never one that kills it."""

    def wait(run):
        if run.child is None:
            pytest.fail(f"no tool forked yet, so this site is not the wait: {run.sites}")
        for _ in range(1000):
            if (tmp_path / "ready").exists():
                return
            time.sleep(0.02)
        pytest.fail(f"the tool never got ready: {run.sites}")

    return wait


def _go(tmp_path, helper, fault=None, audited=True, linger=QUICK, ready=None, fsize=None, prefill=b""):
    fd, ledger, env, names = _setup(tmp_path, audited, prefill)
    record = tmp_path / "record"
    argv = [*_head(helper), sys.executable, "-I", "-S", "-c", TOOL, str(tmp_path / "ready"), str(record), str(linger)]
    run = token_fault.trace(argv, env, names, fault, BUDGET_MS / 1000 + 0.05, fsize=fsize, ready=ready, cwd=tmp_path)
    run.record = record.read_text() if record.exists() else None
    return run, _drain(fd), _rows(ledger)


@pytest.fixture(scope="module")
def clean(helper, tmp_path_factory):
    run, vault, rows = _go(tmp_path_factory.mktemp("clean"), helper)
    assert run.returncode == 0 and sorted(vault) == sorted(SEED), (run.returncode, vault, run.sites)
    return run


def _check(run, vault, rows, fault, clean, audited=True):
    """The invariant, in bytes: what the seed held is in the vault or owed by an open `acquire`."""
    acquires = [r for r in rows if r["event"] == "acquire"]
    releases = [r for r in rows if r["event"] == "release"]
    assert len(acquires) <= 1 and len(releases) <= len(acquires), rows
    open_tokens = acquires[0]["tokens"] if acquires and not releases else 0
    owed = open_tokens if audited else 0
    kind = fault[1] if fault else None
    site = clean.sites[fault[0]] if fault else None
    where = f"fault {fault} at {site}: vault {vault!r}, rows {rows}, exit {run.returncode}"
    before, after = collections.Counter(SEED), collections.Counter(vault)
    if kind == "SIGKILL":
        assert all(after[b] <= n for b, n in before.items()) and set(after) <= set(before), f"minted: {where}"
        return
    assert after + collections.Counter(SEED[:owed]) == before, f"a token lost or minted: {where}"
    refused = kind in ("ENOSPC", "short", "fsize") and site == "write ledger release"
    assert open_tokens == (CAP if refused else 0), f"an `acquire` left open: {where}"
    if kind in token_fault.CATCHABLE and site != "exit_group":
        assert run.returncode == -token_fault.signum(kind), f"the held signal is not its death: {where}"
    elif refused:
        assert run.returncode == 0, where  # UX-3666: the token is the audit's, the exit the tool's


#: Each fault and the sites it can land on: (sites, index of the clone, index of the reap) -> indices.
WHERE = {
    "signal": lambda sites, clone, reap: range(len(sites)),
    "SIGKILL": lambda sites, clone, reap: range(len(sites)),
    "toolkill": lambda sites, clone, reap: range(clone + 1, reap + 1),
    "ENOSPC": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s.startswith("write ledger")],
    "short": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s.startswith("write ledger")],
    "fsize": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s.startswith("write ledger")],
    "EAGAIN": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s == "write vault"],
    "deadline": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s == "poll vault"],
}


def _pick(seed, sites):
    """A seed picks the fault, then a site it can land on."""
    rng = random.Random(seed)
    kind = rng.choice([*sorted(WHERE), "signal", "signal"])  # signals at three times the weight
    index = rng.choice(list(WHERE[kind](sites, sites.index("clone"), sites.index("wait4"))))
    if kind == "signal":
        return (index, *rng.choice(SIGNALS))
    return (index, kind, "self") if kind == "SIGKILL" else (index, kind)


def test_a_clean_run_takes_records_and_gives_back_in_the_harness_clients_order(clean):
    """The order is read from the harness's client model, the one the pool's walk already holds."""
    order = re.findall(r"\(self\.(take|acquire|release|give_back)\b", inspect.getsource(Harness._next_move))
    names = {"read vault": "take", "write ledger acquire": "acquire", "write ledger release": "release"}
    seen = [names.get(site, "give_back" if site == "write vault" else None) for site in clean.sites]
    assert [s for s in seen if s] == order == ["take", "acquire", "release", "give_back"], clean.sites


@pytest.mark.parametrize("seed", range(20))
def test_a_seeded_fault_at_a_seeded_site_keeps_the_books(tmp_path, helper, clean, seed):
    fault = _pick(seed, clean.sites)
    run, vault, rows = _go(tmp_path, helper, fault)
    assert run.applied and run.sites[fault[0]] == clean.sites[fault[0]], (fault, run.sites, clean.sites)
    _check(run, vault, rows, fault, clean)


def _wait_site(sites):
    """The parent's wait: its first `sigtimedwait` after the clone (glibc 2.41+'s fork masks around the clone)."""
    return sites.index("sigtimedwait", sites.index("clone") + 1)


@pytest.mark.parametrize("name", token_fault.CATCHABLE)
def test_every_signal_sent_while_the_tool_runs_is_forwarded_then_is_the_helpers_death(tmp_path, helper, clean, name):
    """The wait, the helper alone signalled: only its forwarding reaches the tool."""
    site = _wait_site(clean.sites)
    fault = (site, name, "self")
    run, vault, rows = _go(tmp_path, helper, fault, linger=LINGER, ready=_ready(tmp_path))
    assert run.applied and run.sites[site] == "sigtimedwait", ", ".join(run.sites)
    _check(run, vault, rows, fault, clean)
    assert run.record == f"{token_fault.signum(name)} {run.pid}", f"{name} was not forwarded: {run.record}"


@pytest.mark.parametrize("label", ["write ledger acquire", "write ledger release"])
@pytest.mark.parametrize("name", token_fault.CATCHABLE)
def test_every_signal_sent_before_the_fork_or_after_the_reap_keeps_the_books(tmp_path, helper, clean, name, label):
    fault = (clean.sites.index(label), name, "self")
    run, vault, rows = _go(tmp_path, helper, fault)
    assert run.applied, run.sites
    _check(run, vault, rows, fault, clean)


def _site(clean, label):
    return clean.sites.index(label)


NAMED = {
    "359-99-term-during-the-release-append": ("write ledger release", ("SIGTERM", "self"), True),
    "362-254-the-deadline-at-the-read": ("poll vault", ("deadline",), True),
    "362-98-enospc-on-release-audited": ("write ledger release", ("ENOSPC",), True),
    "362-104-enospc-on-release-unaudited": ("write ledger release", ("ENOSPC",), False),
    "xfsz-on-release-audited": ("write ledger release", ("fsize",), True),
    "xfsz-on-release-unaudited": ("write ledger release", ("fsize",), False),
}


@pytest.mark.parametrize("name", NAMED)
def test_a_named_seed_keeps_the_books(tmp_path, helper, clean, name):
    label, fault, audited = NAMED[name]
    fault = (_site(clean, label), *fault)
    run, vault, rows = _go(tmp_path, helper, fault, audited)
    assert run.applied, run.sites
    _check(run, vault, rows, fault, clean, audited)
    if fault[1] == "deadline":
        assert [r["tokens"] for r in rows] == [0, 0] and vault == SEED, (rows, vault)
    if fault[1] == "fsize":
        assert run.returncode == 0, f"EFBIG is the refused row, not a held SIGXFSZ: {run.returncode}"


def test_a_ledger_at_its_fsize_limit_refuses_the_acquire_row_as_enospc_does(tmp_path, helper, clean):
    """RLIMIT_FSIZE from exec, the ledger already at it: SIGXFSZ, held, leaves EFBIG - the refused-row path."""
    prefill = b"\n" * 64
    (tmp_path / "fsize").mkdir()
    run, vault, rows = _go(tmp_path / "fsize", helper, fsize=len(prefill), prefill=prefill)
    (tmp_path / "enospc").mkdir()
    fault = (_site(clean, "write ledger acquire"), "ENOSPC")
    refused, refused_vault, refused_rows = _go(tmp_path / "enospc", helper, fault)
    assert (run.returncode, sorted(vault), rows) == (0, sorted(SEED), []), (run.returncode, vault, rows, run.sites)
    assert (refused.returncode, sorted(refused_vault), refused_rows) == (0, sorted(SEED), [])
    assert (tmp_path / "fsize" / "ready").exists(), "the tool ran"


def test_359_158_two_open_unrelated_pipes_are_no_pool(tmp_path, helper):
    """make's auth names R,W; a reused number may name a pipe that is not the pool's other end."""
    (r, w0), (r1, w) = os.pipe(), os.pipe()
    os.write(w0, SEED)
    os.write(w, b"xyz")
    os.set_blocking(r, False)
    os.set_blocking(r1, False)
    ledger = tmp_path / "ledger.jsonl"
    env = {
        "PATH": os.environ["PATH"],
        "MAKEFLAGS": f"--jobserver-auth={r},{w}",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
    }
    names = {os.readlink(f"/proc/self/fd/{r}"): "vault", str(ledger): "ledger"}
    run = token_fault.trace([*_head(helper), "true"], env, names, pass_fds=(r, w))
    assert run.returncode == 0
    assert [row["event"] for row in _rows(ledger)] == ["unavailable"], _rows(ledger)
    assert os.read(r, 16) == SEED and os.read(r1, 16) == b"xyz", "neither pipe was touched"
    for fd in (r, w0, r1, w):
        os.close(fd)


def test_the_held_set_is_every_signal_whose_default_kills_but_kill_and_the_faults():
    """signal(7): the Term and Core rows; KILL cannot be held, SEGV BUS ILL FPE TRAP SYS are the helper's own."""
    held = {token_fault.signum(name) for name in token_fault.CATCHABLE}
    faults = {signal.SIGSEGV, signal.SIGBUS, signal.SIGILL, signal.SIGFPE, signal.SIGTRAP, signal.SIGSYS}
    others = {signal.SIGKILL, signal.SIGSTOP, signal.SIGCHLD, signal.SIGCONT, signal.SIGTSTP, signal.SIGTTIN}
    others |= {signal.SIGTTOU, signal.SIGURG, signal.SIGWINCH}
    assert held | faults | others == set(signal.valid_signals()) and not held & (faults | others)
