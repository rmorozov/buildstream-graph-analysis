"""UX-3779: a pool the host refuses costs the capture its pool, never the build.

Whole captures over the fake `bst` of `tests.capture_cells`. A pids limit is `Thread.start` raising for one worker of the
pool; a full disk or no free fd is the vault or a proxy refused. bst then runs as typed, with no word of a pool in
its environment, stderr says why once, the report's `jobserver_refused` says it again, and nothing of the pool is left.
"""

import json
import os
import pathlib
import stat
import sys

import pytest

from bga import plane2
from tests.capture_cells import KEEPER, Cell
from tools import bst_run_wrapped, bst_show_beside
from tools.jobserver import broker, controller, lender

#: The first thread of `{owner}` that runs `{target}` is refused, as at pids.max.
REFUSED_THREAD = """
import threading
from tools.jobserver import broker, controller
begin = threading.Thread.start
def start(self):
    work = getattr(self, "_target", None)
    if getattr(work, "__qualname__", "") == {target!r}:
        raise RuntimeError("can't start new thread")
    return begin(self)
threading.Thread.start = start
"""
REFUSED_FILE = """
begin = {where}
def refused(*args, **more):
    raise OSError(errno.{error}, os.strerror(errno.{error}))
{where} = refused
"""
#: The FIFO every sandbox of a jobserver capture waits on.
REFUSED_LATCH = """
make = os.mkfifo
def mkfifo(path, *mode):
    if str(path).endswith("/latch"):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
    return make(path, *mode)
os.mkfifo = mkfifo
"""
#: The pipe a patched bst's keeper holds, the last thing before bst starts.
REFUSED_PIPE = """
pipe = os.pipe
def refused():
    if sys._getframe(1).f_code.co_name == "run_traced_build":
        raise OSError(errno.EMFILE, os.strerror(errno.EMFILE))
    return pipe()
os.pipe = refused
"""
#: bst's own environment, as it starts.
SEEN = """
begin_build = t.start_build
def seen(cmd, keeper, cwd=None, env=None):
    import json
    with open(mark + ".env", "w") as handle:
        json.dump([list(cmd), dict(env)], handle)
    return begin_build(cmd, keeper, cwd=cwd, env=env)
t.start_build = seen
"""
HOSTS = {
    "the controller's thread": (REFUSED_THREAD.format(target="PoolController._run"), "can't start new thread", False),
    "the audit's thread": (REFUSED_THREAD.format(target="PoolController._run_audit"), "can't start new thread", False),
    "the broker's thread": (REFUSED_THREAD.format(target="Broker._run"), "can't start new thread", True),
    "the vault, no fd": (REFUSED_FILE.format(where="lifecycle.open_jobserver", error="EMFILE"), "Too many open", True),
    "the vault, no FIFO here": (
        REFUSED_FILE.format(where="lifecycle.open_jobserver", error="EOPNOTSUPP"),
        "not supported",
        False,
    ),
    "the controller's stack": (
        REFUSED_THREAD.format(target="PoolController._run").replace(
            'RuntimeError("can\'t start new thread")', "MemoryError('no stack')"
        ),
        "no stack",
        False,
    ),
    "the show's thread": (REFUSED_THREAD.format(target="ShowBeside._ready"), "can't start new thread", False),
    "the show's latch": (REFUSED_LATCH, "No space left", False),
    "a proxy, a full disk": (REFUSED_FILE.format(where="lifecycle._create", error="ENOSPC"), "No space left", True),
}
POOLED = ("BST_TRACE_JOBSERVER", "BST_TRACE_PROXY", "BST_TRACE_WRAPPER", "BST_TRACE_JSGATE", "BGA_BST_PATCH")
#: Set for every capture, with a pool or none.
ALWAYS = {"BST_TRACE_JOBSERVER_SUBPOOL", "BST_TRACE_JOBSERVER_LTO", "BST_TRACE_JOBSERVER_AUTH_REQUESTED"}


def _fifos(root):
    return [path for path in pathlib.Path(root).rglob("*") if stat.S_ISFIFO(path.lstat().st_mode)]


def _built(cell, why):
    cell.start()
    assert cell.wait() == 0, cell.said()
    argv, env = json.loads(pathlib.Path(f"{cell.mark}.env").read_text())
    assert argv[-2:] == ["build", "core.bst"] and os.path.basename(argv[0]) == "bst", argv
    assert not [name for name in env if name.startswith(POOLED) and name not in ALWAYS], sorted(env)
    said = [line for line in cell.said().splitlines() if "the job pool could not start" in line]
    assert len(said) == 1 and why in said[0] and "The build runs without it" in said[0], cell.said()
    report = json.loads(cell.out.read_text())
    assert why in report["jobserver_refused"] and report["jobserver"] is None, report["jobserver_refused"]
    assert report["wrapped_command_exit_code"] == 0 and not report.get("lost_records")
    assert not (report.get("jobserver_pool") or {}).get("mode") and report.get("bst_patch") is None
    assert [line for line in plane2.shortfall(report) if why in line]
    assert _fifos(cell.where) == [] and cell.left() == {}


@pytest.mark.parametrize("host", HOSTS)
def test_the_build_runs_without_the_pool_and_says_so(tmp_path, host):
    patch, why, plan = HOSTS[host]
    with Cell(tmp_path, patch=SEEN + patch, plan=plan, log=False, CELL_SECONDS="0.1") as cell:
        _built(cell, why)


@pytest.mark.parametrize("host", ["the controller's thread", "the keeper's pipe"])
def test_a_patched_build_runs_as_typed(tmp_path, host):
    """The patch asks a pool that is not there, so it goes too."""
    patch, why, plan = {**HOSTS, "the keeper's pipe": (REFUSED_PIPE, "Too many open", False)}[host]
    with Cell(tmp_path, patch=SEEN + patch + KEEPER, plan=plan, log=False, CELL_SECONDS="0.1") as cell:
        _built(cell, why)
        assert "and without the BuildStream patch" in cell.said(), cell.said()


@pytest.mark.parametrize(
    "ours", ["KeyError('ours')", "RuntimeError('threads can only be started once')", "OSError(errno.EBADF, 'ours')"]
)
def test_a_fault_of_our_own_is_no_refusal(tmp_path, ours):
    broken = f"def broken(*args, **more): raise {ours}\nlifecycle.open_jobserver = broken\n"
    with Cell(tmp_path, patch=SEEN + broken, log=False, CELL_SECONDS="0.1") as cell:
        cell.start()
        assert cell.wait() != 0 and "Traceback" in cell.said() and not cell.mark.exists(), cell.said()


def test_a_farm_with_no_thread_costs_the_farm_alone(tmp_path, monkeypatch):
    """Nobody would answer its socket: a client that connected would wait for ever."""

    def refused(_thread):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(lender, "_quiet_start", refused)
    vault = os.open(os.devnull, os.O_RDWR)
    farm = lender.Lender((vault, vault), 2, 4, str(tmp_path), str(tmp_path / "ledger.jsonl"))
    farm._start()
    os.close(vault)
    assert farm.failed and farm.thread is None
    assert not [path for path in tmp_path.rglob("*") if stat.S_ISSOCK(path.lstat().st_mode)]


@pytest.mark.parametrize("module", [controller, broker], ids=["controller", "broker"])
def test_a_worker_never_started_is_joined_by_no_stop(tmp_path, monkeypatch, module):
    def refused(_thread):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(module, "_quiet_start", refused)
    r, w = os.pipe()
    ledger = str(tmp_path / "ledger.jsonl")
    if module is broker:
        worker = broker.Broker(r, {}, {}, ledger_path=ledger)
    else:
        worker = controller.PoolController(r, 4, capacity=10**6, ledger_path=ledger)
    with pytest.raises(RuntimeError, match="new thread"):
        worker.start()
    worker.stop()
    os.close(r)
    os.close(w)


def test_a_show_never_started_is_waited_for_by_no_stop(tmp_path, monkeypatch):
    """`stop` gives a show its whole timeout, two minutes, and one that never ran ends in none of it."""

    def refused(_thread):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(bst_show_beside.process_tree, "quiet_start", refused)
    waits = []
    monkeypatch.setattr(bst_show_beside.ShowBeside, "_wait_done", lambda self, seconds, *_: waits.append(seconds))
    show = bst_show_beside.ShowBeside(str(tmp_path), 4, None, None)
    with pytest.raises(RuntimeError, match="new thread"):
        show.start(str(tmp_path))
    show.stop(False)
    assert waits == [] and show.closes == 1


def test_an_inner_patched_capture_names_the_real_bst(tmp_path):
    """The outer capture's own `bst` comes first on PATH there: refused before anything is emptied, with the way out."""
    with Cell(tmp_path, extra=("--bst-patch", "jobserver"), plan=False) as cell:
        shims = [tmp_path / "outer", tmp_path / "outermost"]
        for shim in shims:
            shim.mkdir()
            bst_run_wrapped.write_bst_shim(str(shim))
        venv = tmp_path / "my venv"  # a blank in it, so the name is quoted
        venv.mkdir()
        (venv / "bst").write_text(f"#!{sys.executable}\nfrom buildstream._frontend import cli\ncli()\n")
        (venv / "bst").chmod(0o755)
        cell.env["PATH"] = os.pathsep.join(map(str, [*shims, venv, cell.env["PATH"]]))
        cell.out.write_text("an earlier report")
        cell.start()
        assert cell.wait() == 2 and not cell.mark.exists(), cell.said()
        said = cell.said()
        assert "runs inside another" in said and f"'{venv / 'bst'}', after --" in said, said
        assert "on its own" in said and cell.out.read_text() == "an earlier report"
