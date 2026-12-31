"""UX-2236: a bst tree that did not end clean loses its plain make's rowless tokens unseen: null, never False.

The stand-in bst arms C and writes `C` through bst_patch's own `clean_fd` and `run_cli`, books real `bst_scheduler`
rows, and models 2.8's two exits: SIGTERM is `terminator_handler`'s kill of each sandbox then `os._exit`; SIGINT and
`--on-error terminate` reach `Job.terminate` (wrapped by the real `wrap_ended`), which SIGINTs each sandbox runner,
and cli() returns. A runner SIGKILLs its make's session on TERM or INT (bwrap's pid namespace teardown); make is GNU
make on the pool's fds with no -j. Each cell runs through `run_wrapped`, the keeper and `Pool(dynamic)` at ceiling 4.
"""

import contextlib
import importlib.metadata
import inspect
import json
import os
import pathlib
import signal
import subprocess
import sys
import threading
import time

import pytest

from tests import jobserver_harness
from tools.bst_run_wrapped import Launched, run_wrapped
from tools.jobserver import Pool, PoolSpec, _io, bst_scheduler, controller, keeper
from tools.jobserver.controller import PoolController

pytestmark = [pytest.mark.timeout(120), pytest.mark.usefixtures("pipes_let_go")]
REPO = pathlib.Path(__file__).resolve().parents[2]
CEILING, RECIPES, RECIPE_S, KILL_AT = 4, 4, 4, 1.5

RUNNER = """
import os, signal, subprocess, sys
fd = int(os.environ["PASS"])
make = subprocess.Popen(sys.argv[1:], start_new_session=True, pass_fds=(fd,))
with open(os.path.join(os.environ["TMP"], "make"), "a") as f:
    f.write(f"{make.pid}\\n")
def teardown(*_):  # the sandbox's pid namespace goes, make and its recipes with it
    os.killpg(make.pid, signal.SIGKILL)
    os._exit(143)
signal.signal(signal.SIGTERM, teardown)
signal.signal(signal.SIGINT, teardown)
sys.exit(make.wait())
"""

STANDIN = """
import os, signal, subprocess, sys
vault, ledger, work, tmp, elements, mode = sys.argv[1:7]
sys.path.insert(0, os.environ["REPO"])
from tools.jobserver import bst_patch, bst_scheduler as sched
if os.environ.get("SCRUB"):
    os.environ.pop("BGA_KEEPER_CLEAN")
clean = bst_patch.clean_fd()
running, stop = {}, False
class Job:
    def terminate(self):  # `_run_buildbox`'s TerminateException: SIGINT to buildbox-run
        for p in list(running.values()):
            p.send_signal(signal.SIGINT)
if not os.environ.get("UNWRAPPED"):
    sched.wrap_ended(Job, "terminate")
def term(*_):  # 2.8's `terminator_handler`: each sandbox's `kill_proc`, then `os._exit(-1)`
    for p in list(running.values()):
        p.terminate(); p.wait()
    os._exit(255)
def interrupt(*_):  # non-interactive SIGINT: `stream.terminate` -> `Job.terminate`; cli() returns
    global stop
    stop = True
    Job().terminate()
signal.signal(signal.SIGTERM, term)
signal.signal(signal.SIGINT, interrupt)
tokens = sched.TokenResources(sched._Stock(4), sched._Scheduler(), sched.Vault(os.open(vault, os.O_RDWR | os.O_NONBLOCK), ledger, True))
with open(os.path.join(tmp, "bst"), "w") as f:
    f.write(f"{os.getpid()}\\n")
def cli():
    queue = list(range(int(elements)))
    while (queue and not stop) or running:
        while queue and not stop and tokens.reserve([2, 0]):
            n = queue.pop(0)
            fd = os.open(vault, os.O_RDWR)
            env = dict(os.environ, MAKEFLAGS=f" --jobserver-auth={fd},{fd}", PASS=str(fd), TMP=tmp)
            p = subprocess.Popen([sys.executable, "-c", os.environ["RUNNER"], "make", "-s", "-C", f"{work}/e{n}"],
                                 start_new_session=True, pass_fds=(fd,), env=env)
            os.close(fd)
            running[p.pid] = p
            with open(os.path.join(tmp, "sandboxes"), "a") as f:
                f.write(f"{p.pid}\\n")
        try:
            pid, status = os.wait()
        except InterruptedError:
            continue
        except ChildProcessError:
            break
        running.pop(pid, None)
        tokens.release([2, 0])
        for callback, args in tokens._scheduler.loop.soon:
            callback(*args)
        tokens._scheduler.loop.soon.clear()
        if mode == "on-error" and status and not stop:  # `--on-error terminate`: a failed element ends the rest
            interrupt()
    return 255 if stop else 0
bst_patch.run_cli(cli, sched, clean)
"""


def _pids(tmp, name, count=1, wait=20):
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        path = tmp / name
        if path.exists() and len(path.read_text().split()) >= count:
            return [int(word) for word in path.read_text().split()]
        time.sleep(0.02)
    raise AssertionError(f"{name} never named {count} pid(s)")


def _in_sessions(sids):
    alive = []
    for name in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{name}/stat", encoding="utf-8") as handle:
                fields = handle.read().rpartition(")")[2].split()
        except OSError:
            continue
        if int(fields[3]) in sids and fields[0] != "Z":
            alive.append(int(name))
    return alive


@pytest.fixture(autouse=True)
def _ends_what_it_started(tmp_path):
    yield
    sids = {pid for name in ("sandboxes", "make") if (tmp_path / name).exists() for pid in _pids(tmp_path, name)}
    for pid in _in_sessions(sids):
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


def _bst_cell(tmp_path, elements, how=None, mode="", env=(), refund=None, monkeypatch=None):
    """One stand-in run; `how` the kill at KILL_AT s. `(the final row, the latch's state, sessions still alive)`."""
    work = tmp_path / "work"
    for n in range(elements):
        (work / f"e{n}").mkdir(parents=True)
        names = " ".join(f"r{i}" for i in range(RECIPES))
        recipe = "sleep 1; false" if mode == "on-error" and n == 0 else f"sleep {RECIPE_S}"
        (work / f"e{n}" / "Makefile").write_text(f"all: {names}\n{names}:\n\t{recipe}\n.PHONY: all {names}\n")
    if refund is not None:
        monkeypatch.setattr(controller, "_put_tokens", refund)
    ledger = str(tmp_path / "ledger.jsonl")
    paths = {"cpu": "/nonexistent", "memory": "/nonexistent"}
    spec = PoolSpec(width=CEILING, scratch=str(tmp_path), dynamic=True, ledger_path=ledger, controller_paths=paths)
    with Pool(spec) as pool:
        base = {"PATH": os.environ["PATH"], "REPO": str(REPO), "RUNNER": RUNNER}
        base["MAKEFLAGS"] = f" --jobserver-auth=fifo:{pool.fifo}"
        r, w = os.pipe()
        pool.hold_scheduler(r)
        argv = [sys.executable, "-c", STANDIN, pool.fifo, ledger, str(work), str(tmp_path), str(elements), mode]

        def kill():
            (bst,) = _pids(tmp_path, "bst")
            _pids(tmp_path, "make", elements)
            time.sleep(KILL_AT)
            parent = int(open(f"/proc/{bst}/stat").read().rpartition(")")[2].split()[1])
            target = {"bst": bst, "keeper": parent, "make": _pids(tmp_path, "make")[0]}[how[1]]
            os.kill(target, how[0])

        killer = threading.Thread(target=kill) if how else None
        if killer:
            killer.start()
        with open(tmp_path / "wrapped.log", "w", encoding="utf-8") as out:
            cmd = Launched(["bst", "build"], argv)
            cmd.keeper = (keeper.spawn_argv, w)
            run_wrapped(str(tmp_path), cmd, out, env={**base, **dict(env)})
        if killer:
            killer.join()
        pool.stop()
        state = pool._controller._latches[0][1]
    sids = set(_pids(tmp_path, "sandboxes", elements)) | set(_pids(tmp_path, "make", elements))
    rows = [json.loads(line) for line in open(ledger, encoding="utf-8") if line.strip()]
    return [row for row in rows if row.get("event") == "final"][-1], state, _in_sessions(sids)


def _lost_unseen(final, state, left):
    assert state == "killed", (state, final)
    assert (final["balanced"], final["unknown"]) == (None, _io._UNSEEN), final
    assert final["unseen"] == final["pool"] - final["vault"] > 0, final
    assert not left, f"processes of bst's tree alive after: {left}"


KILLS = {
    "kill -9 bst": (signal.SIGKILL, "bst"),
    "kill -TERM bst": (signal.SIGTERM, "bst"),
    "kill -INT bst": (signal.SIGINT, "bst"),
    "SIGINT to the keeper": (signal.SIGINT, "keeper"),
    "SIGTERM to the keeper": (signal.SIGTERM, "keeper"),
}


@pytest.mark.parametrize("elements", [1, 2])
@pytest.mark.parametrize("how", list(KILLS))
def test_a_killed_trees_rowless_make_tokens_read_null_unseen(tmp_path, how, elements):
    _lost_unseen(*_bst_cell(tmp_path, elements, KILLS[how]))


def test_a_forwarded_sigint_alone_reads_k(tmp_path):
    """bga's ctrl-C through the keeper with `Job.terminate` unhooked: the keeper's own forward makes it `K`."""
    _lost_unseen(*_bst_cell(tmp_path, 1, KILLS["SIGINT to the keeper"], env={"UNWRAPPED": "1"}))


def test_on_error_terminate_reads_null_unseen(tmp_path):
    """Element 0's make fails while element 1's holds tokens: `Job.terminate` ends it, cli() returns."""
    _lost_unseen(*_bst_cell(tmp_path, 2, mode="on-error"))


def test_a_clean_run_balances_through_d(tmp_path):
    final, state, left = _bst_cell(tmp_path, 2)
    assert (state, final["balanced"], final.get("unseen")) == ("drained", True, None), final


def test_an_outsiders_kill_of_make_in_a_clean_tree_still_reads_false(tmp_path):
    """UX-1643: nothing of bst's terminated anything, so the tree ended clean (`D`) and its shortfall is False."""
    final, state, _ = _bst_cell(tmp_path, 1, (signal.SIGKILL, "make"))
    assert (state, final["balanced"]) == ("drained", False), final


def test_an_unarmed_c_reads_n_and_its_shortfall_null_unarmed(tmp_path):
    final, state, _ = _bst_cell(tmp_path, 1, KILLS["kill -9 bst"], env={"SCRUB": "1"})
    assert (state, final["balanced"], final["unknown"]) == ("unarmed", None, _io._UNARMED), final


def test_an_unarmed_whole_run_reads_n_and_true(tmp_path):
    final, state, _ = _bst_cell(tmp_path, 1, env={"SCRUB": "1"})
    assert (state, final["balanced"]) == ("unarmed", True), final


def _scheduler_refund(mint):
    real = _io._put_tokens

    def put(fd, n, owner=None):
        if sys._getframe(1).f_locals.get("tool") != controller.SCHEDULER_TOOL:
            return real(fd, n, owner)
        if mint:
            real(fd, n + 1, owner)
        return _io.Put(n, n)  # landed, as reported

    return put


@pytest.mark.parametrize("mint", [False, True], ids=["lost refund", "netted mint"])
def test_a_scheduler_refund_the_vault_did_not_count_reads_false_unwitnessed(tmp_path, monkeypatch, mint):
    final, state, _ = _bst_cell(
        tmp_path, 2, KILLS["kill -9 bst"], refund=_scheduler_refund(mint), monkeypatch=monkeypatch
    )
    assert state == "killed" and (final["balanced"], final.get("unwitnessed")) == (False, 1), final


# -- the patch's own parts -------------------------------------------------------------------------------------


def test_wrap_ended_sets_ended_first_keeps_the_source_and_skips_a_reaped_pid(monkeypatch):
    """The hashed source is the wrapped one's (`functools.wraps`); a reaped buildbox-run's pid ends no tree."""
    monkeypatch.setattr(bst_scheduler, "ended", False)
    seen = []

    class Owner:
        @staticmethod
        def kill(pid):
            seen.append(bst_scheduler.ended)

    source = inspect.getsource(Owner.kill)
    bst_scheduler.wrap_ended(Owner, "kill", live_pid=True)
    assert inspect.getsource(Owner.kill) == source and Owner.kill.__wrapped__ is not None
    dead = subprocess.Popen(["true"])
    dead.wait()
    Owner.kill(dead.pid)
    assert (seen, bst_scheduler.ended) == ([False], False)
    Owner.kill(os.getpid())
    assert (seen, bst_scheduler.ended) == ([False, True], True)


def _bst_python():
    """This interpreter when it imports pip BuildStream (the bst-tests and bst-patch jobs install it), else None."""
    return sys.executable if any(importlib.metadata.distributions(name="buildstream")) else None


@pytest.mark.bst
@pytest.mark.skipif(
    _bst_python() is None,
    reason="no pip BuildStream is installed here; the bst-patch CI job reads the table on 2.8.0 and the pin",
)
def test_install_wraps_both_hooks_and_moves_no_digest():
    code = (
        f"import sys; sys.path.insert(0, {str(REPO / 'tools/jobserver')!r}); import bst_patch, os;"
        "from buildstream import utils; from buildstream._scheduler.jobs.job import Job;"
        "s = bst_patch._load_scheduler(); before = (Job.terminate, utils._kill_process_tree);"
        "s.install(os.open('/dev/null', os.O_RDWR), None, False);"
        "print(bst_patch.moved(), Job.terminate is not before[0], utils._kill_process_tree is not before[1])"
    )
    done = subprocess.run([_bst_python(), "-c", code], capture_output=True, text=True, timeout=60)
    assert done.stdout.split() == ["None", "True", "True"], done.stderr


# -- the verdict on the controller's books ---------------------------------------------------------------------


class Books:
    """UX-2220's FIFO vault at pool 3 under a real `PoolController`, one latch."""

    def __init__(self, tmp_path, tokens=3):
        os.mkfifo(tmp_path / "vault")
        self.fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
        os.write(self.fd, b"+" * tokens)
        self.ledger = str(tmp_path / "ledger.jsonl")
        paths = {"seed": 3, "broker_owns_audit": False, "cpu": "/nonexistent", "memory": "/nonexistent"}
        self.controller = PoolController(self.fd, CEILING, ledger_path=self.ledger, psi_paths=paths)
        r, self.w = os.pipe()
        self.controller.hold_scheduler(r)

    def final(self, byte=None):
        if byte is not None:
            os.write(self.w, byte)
        if byte != b"":
            os.close(self.w)
        self.controller.stop()
        rows = [json.loads(line) for line in open(self.ledger, encoding="utf-8") if line.strip()]
        return [row for row in rows if row.get("event") == "final"][-1]


@pytest.mark.parametrize(
    ("tokens", "byte", "split", "want"),
    [
        (2, b"K", 0, (None, _io._UNSEEN, 1)),
        (2, b"N", 0, (None, _io._UNARMED, 1)),
        (2, b"D", 0, (False, None, None)),
        (4, b"K", 0, (False, None, None)),
        (2, b"K", (1, 0), (False, None, None)),
        (3, b"K", (0, 1), (False, None, None)),
        (2, b"", 0, (None, _io._UNSEEN, 1)),
        (2, None, 0, (None, _io._UNSEEN, 1)),
        (3, b"K", 0, (True, None, None)),
    ],
    ids=[
        "K short",
        "N short",
        "D short",
        "K past the pool",
        "K beside a debt",
        "K over-counted",
        "pending",
        "EOF",
        "K whole",
    ],
)
def test_the_verdict_under_each_latch(tmp_path, monkeypatch, tokens, byte, split, want):
    """`split`: `(debt, outstanding)` the holders read as, else the real split."""
    if split:
        monkeypatch.setattr(controller, "_dead_and_live", lambda holders, unpaid: split)
    books = Books(tmp_path, tokens)
    final = books.final(byte)
    assert (final["balanced"], final["unknown"], final.get("unseen")) == want, final


def test_an_unwitnessed_count_rides_another_nulls_row(tmp_path, monkeypatch):
    """A forgotten tail reads null `_FORGOTTEN`; the unwitnessed scheduler refund still names itself on the row."""
    monkeypatch.setattr(controller, "_forgotten_fields", lambda holders: {"restarted": 1, "forgotten": []})
    books = Books(tmp_path, 2)
    books.controller._unwitnessed = 1
    final = books.final(b"K")
    assert (final["balanced"], final["unknown"], final.get("unwitnessed")) == (None, controller._FORGOTTEN, 1), final


# -- the walk's oracle -----------------------------------------------------------------------------------------


def test_the_walk_catches_a_wrapper_mint_netted_inside_a_killed_trees_loss(tmp_path, monkeypatch):
    """The residual: under K, a wrapper's refund mints 1 beside rowless loss 7; the product nets it, X + W does not."""
    with pytest.raises(AssertionError, match=r"reads unseen 6, its rowless loss X \+ W is 7"):
        jobserver_harness.walk(tmp_path, monkeypatch, 24, scheduler=True, wrap_mint=True)


@pytest.mark.parametrize("seed", [14, 36, 147])
def test_a_vault_count_that_fails_around_the_scheduler_refund_reads_null_uncountable(tmp_path, monkeypatch, seed):
    """FIONREAD's EIO beside the final scheduler refund: unknown, not unwitnessed; the walk's checks hold."""
    finals = []
    real = jobserver_harness.Harness._judge_final
    monkeypatch.setattr(
        jobserver_harness.Harness,
        "_judge_final",
        lambda self, row, landed=True: finals.append(row) or real(self, row, landed),
    )
    jobserver_harness.walk(tmp_path, monkeypatch, seed, steps=300, scheduler=True)
    assert any(row.get("unknown") == _io._UNCOUNTABLE and row["balanced"] is None for row in finals), finals


def test_a_token_whose_row_a_cut_took_from_a_living_bst_is_unseen(tmp_path, monkeypatch):
    """UX-2671, seed 372's schedule: bst holds a token, its row is cut, bst dies and is reaped: `unseen` counts it, and
    so does the walk. Seeds 1089 and 1630 red without it."""
    rig = jobserver_harness.Harness(tmp_path, monkeypatch, solo=True, scheduler=True)
    rig.tick(rig.bst_actor)
    rig._bst_enqueue(2)
    for _ in range(4):
        rig.tick(rig.bst_actor)
    booked = sum(tokens.booked for tokens in rig.bst_client.tokens)
    assert booked, "bst took no token: this cell shows nothing"
    rig.file_fault(rig.ledger, "truncate")
    rig.file_fault(rig.ledger + _io._ACQUIRES, "truncate")
    client = rig.spawn()  # its row and count read as the first ever: nothing shows the cut
    rig.take(client, 1)
    rig.acquire(client)
    rig.finish_client(client)
    rig.bst_die("kill -9")
    rig.reap(rig.bst_client)
    rig._keeper_d("at a step")
    rig.stop()
    rig.close()
    final = [row for row in rig.attempted if row.get("event") == "final"][-1]
    assert (final["balanced"], final.get("unseen"), rig.violations) == (None, booked, []), str(final)


def test_a_dead_bsts_token_whose_row_is_still_there_is_not_a_cuts(tmp_path, monkeypatch):
    """UX-2671: of two tokens a bst died holding, the walk owes a cut only the one whose row it took."""
    rig = jobserver_harness.Harness(tmp_path, monkeypatch, solo=True, scheduler=True)
    rig.tick(rig.bst_actor)
    rig._bst_enqueue(2)
    for _ in range(4):
        rig.tick(rig.bst_actor)
    with open(rig.ledger, encoding="utf-8") as ledger:
        rows = [line for line in ledger if '"acquire"' in line]
    rig.file_fault(rig.ledger, "truncate")
    rig.bst_die("kill -9")
    rig.reap(rig.bst_client)
    held = rig._replaced()
    with open(rig.ledger, "a", encoding="utf-8") as ledger:
        ledger.write(rows[0])
    assert (held >= 1, rig._replaced()) == (True, held - 1)
