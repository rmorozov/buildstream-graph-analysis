"""UX-1512: no signal or fault splits a token from its ledger row - the real static `bga-token` under
`tests/token_fault.py`, one fault at one syscall site per run, the vault seeded with distinct bytes.

After exit: the vault's bytes plus those an open `acquire` owes the audit are the bytes before (a
SIGKILL may lose, never mint); an `acquire` has at most one `release`; under a catchable signal or
fault no `acquire` stays open unless its release row was refused, and only under an auditor does it then
owe what was held; a held signal is the helper's death. The five #359/#362 seeds run by name.
"""

import collections
import inspect
import json
import os
import platform
import random
import re
import shutil
import signal

import pytest
import token_fault

from tests.jobserver_harness import Harness

X86_ONLY = "the ptrace fault walk reads x86_64 registers"
pytestmark = pytest.mark.skipif(platform.machine() != "x86_64", reason=X86_ONLY)

SEED = b"abc"
CAP = 2
BUDGET_MS = 200
SIGNALS = [(sig, whom) for sig in token_fault.CATCHABLE for whom in ("self", "group")]


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    if path is None:
        pytest.fail("this tree's token.c did not build")
    return path


def _setup(tmp_path, audited=True):
    vault, ledger = tmp_path / "vault", tmp_path / "ledger.jsonl"
    os.mkfifo(vault)
    fd = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, SEED)
    env = {
        "PATH": os.environ["PATH"],
        "MAKEFLAGS": f"-j4 --jobserver-auth=fifo:{vault}",
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
    }
    if audited:
        env["BST_TRACE_JOBSERVER_AUDITED"] = "1"
    names = {os.path.realpath(vault): "vault", os.path.realpath(ledger): "ledger"}
    return fd, ledger, env, names


def _argv(helper):
    return [helper, "run", "--tool", "ld.lld", "--cap", str(CAP), "--budget-ms", str(BUDGET_MS), "--"] + [
        shutil.which("sleep"),
        "0.05",
    ]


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
            continue  # a row cut short: the helper read it as refused
    return rows


def _go(tmp_path, helper, fault=None, audited=True):
    fd, ledger, env, names = _setup(tmp_path, audited)
    run = token_fault.trace(_argv(helper), env, names, fault, BUDGET_MS / 1000 + 0.05)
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
    refused = kind in ("ENOSPC", "short") and site == "write ledger release"
    assert open_tokens == (CAP if refused else 0), f"an `acquire` left open: {where}"
    if kind in token_fault.CATCHABLE and site != "exit_group":
        assert run.returncode == -getattr(signal, kind), f"the held signal is not its death: {where}"
    elif refused and audited:
        assert run.returncode == 1, where


#: Each fault and the sites it can land on: (sites, index of the clone, index of the reap) -> indices.
WHERE = {
    "signal": lambda sites, clone, reap: range(len(sites)),
    "SIGKILL": lambda sites, clone, reap: range(len(sites)),
    "toolkill": lambda sites, clone, reap: range(clone + 1, reap + 1),
    "ENOSPC": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s.startswith("write ledger")],
    "short": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s.startswith("write ledger")],
    "EAGAIN": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s == "write vault"],
    "deadline": lambda sites, clone, reap: [i for i, s in enumerate(sites) if s == "poll vault"],
}


def _pick(seed, sites):
    """A seed picks the fault, then a site it can land on."""
    rng = random.Random(seed)
    kind = rng.choice([*sorted(WHERE), "signal", "signal"])  # signals at three times the weight: six of them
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


def _site(clean, label):
    return clean.sites.index(label)


NAMED = {
    "359-99-term-during-the-release-append": ("write ledger release", ("SIGTERM", "self"), True),
    "362-254-the-deadline-at-the-read": ("poll vault", ("deadline",), True),
    "362-98-enospc-on-release-audited": ("write ledger release", ("ENOSPC",), True),
    "362-104-enospc-on-release-unaudited": ("write ledger release", ("ENOSPC",), False),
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
    run = token_fault.trace(_argv(helper)[:-2] + ["true"], env, names, pass_fds=(r, w))
    assert run.returncode == 0
    assert [row["event"] for row in _rows(ledger)] == ["unavailable"], _rows(ledger)
    assert os.read(r, 16) == SEED and os.read(r1, 16) == b"xyz", "neither pipe was touched"
    for fd in (r, w0, r1, w):
        os.close(fd)
