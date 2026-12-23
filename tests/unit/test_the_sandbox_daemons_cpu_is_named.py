"""UX-2440: the CPU of buildbox-casd and buildbox-fuse is counted once, joined to its element, and never invented.

The daemons are real processes renamed with `prctl`, each burning a known CPU; the last class runs a real build.
"""

import builtins
import contextlib
import errno
import json
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import disclosure
from bga.correlate import _plane2_view
from tools import bst_native_build_tracer as tracer
from tools import sandbox_daemons as sd
from tools.native_trace import bwrap_shim

CASD, FUSE = sd.CASD, sd.FUSE
UNCLOSED = "the final read was not taken or could not be written"
TICKS = 0.03  # utime and stime are each cut to a 10 ms tick, so a reading is at most 20 ms short

#: One actor: take a comm, start its children, burn to a CPU total, then linger until told to leave.
ACTOR = r"""
import ctypes, json, os, subprocess, sys, time
spec, where = json.loads(sys.argv[1]), os.environ["ACTORS"]
ctypes.CDLL(None).prctl(15, spec.get("comm", "python3").encode(), 0, 0, 0)

def path(name):
    return os.path.join(where, name)

def say(suffix, value=""):
    if "name" in spec:
        marker = path(spec["name"] + "." + suffix)
        with open(marker + ".tmp", "w") as handle:
            handle.write(str(value))
        os.replace(marker + ".tmp", marker)

def burn(total):
    while time.process_time() < total:
        pass

def start(kid):
    return subprocess.Popen([sys.executable, "-S", "-I", __file__, json.dumps(kid), kid.get("view", "")])

def told(name):
    return os.path.exists(path(name)) or os.path.exists(path(name + "." + spec.get("name", "")))

born = time.monotonic()
say("pid", os.getpid())
kids = [start(kid) for kid in spec.get("kids", [])]
burn(spec.get("burn", 0))
say("burned", time.process_time())
if "serial" in spec:
    while "wait" in spec and not told(spec["wait"]):
        time.sleep(0.02)
    reaped = 0.0
    for kid in spec["serial"]:
        _, _, usage = os.wait4(start(kid).pid, 0)
        reaped += usage.ru_utime + usage.ru_stime
    say("reaped", reaped)
more = "more" in spec
while "life" not in spec and not told("release"):
    with __import__("contextlib").suppress(ChildProcessError):
        while os.waitpid(-1, os.WNOHANG)[0]:
            pass
    if more and told("more"):
        burn(spec["more"])
        say("again", time.process_time())
        more = False
    time.sleep(0.02)
if "life" in spec:
    time.sleep(max(0, spec["life"] - (time.monotonic() - born)))
"""


def actor(comm, **spec):
    return dict(spec, comm=comm)


def fuse(name=None, burn=0.2, view="v", **spec):
    return actor(FUSE, burn=burn, view=view, **({"name": name} if name else {}), **spec)


class Tree:
    """A process tree in its own group, so what outlives its parent is still ours to kill."""

    def __init__(self, where: pathlib.Path, spec: dict):
        where.mkdir(parents=True, exist_ok=True)
        self.where = where
        script = where / "actor.py"
        script.write_text(ACTOR)
        self.proc = subprocess.Popen(
            [sys.executable, "-S", "-I", str(script), json.dumps(spec), ""],
            env=dict(os.environ, ACTORS=str(where)),
            start_new_session=True,
        )

    def read(self, name: str) -> float:
        path, deadline = self.where / name, time.monotonic() + 60
        while not path.exists():
            assert time.monotonic() < deadline, f"{name} never came"
            time.sleep(0.01)
        return float(path.read_text())

    def pid(self, name: str) -> int:
        return int(self.read(f"{name}.pid"))

    def burned(self, *names: str) -> list:
        return [self.read(f"{name}.burned") for name in names]

    def tell(self, name: str) -> None:
        (self.where / name).write_text("")

    def close(self) -> None:
        with contextlib.suppress(OSError):
            os.killpg(self.proc.pid, signal.SIGKILL)
        self.proc.wait(10)


@pytest.fixture
def trees(tmp_path):
    made = []

    def plant(spec, name="tree"):
        made.append(Tree(tmp_path / name, spec))
        return made[-1]

    yield plant
    for tree in made:
        tree.close()


@pytest.fixture
def samples(tmp_path):
    """The real element sampler, whose `_write` and file the daemons' thread shares."""
    sampler = tracer.ElementCpuSampler(str(tmp_path / "cpu.jsonl"), str(tmp_path / "no-decisions"))
    with sampler:
        yield sampler


def until(true, what: str, within: float = 60) -> None:
    deadline = time.monotonic() + within
    while not true():
        assert time.monotonic() < deadline, what
        time.sleep(0.01)


def settled(daemons) -> None:
    """Two more reads: one that began after this call has ended."""
    seen = daemons.reads
    until(lambda: daemons.reads >= seen + 2, "the sampler stopped reading")


def gone(pid: int) -> None:
    until(lambda: not os.path.exists(f"/proc/{pid}"), f"{pid} never left")


def sink() -> tuple:
    """`(rows, write)` for a `Daemons` with no thread; `write` says the row landed, as the sampler's does."""
    written: list = []
    return written, lambda row: written.append(row) or True


def rows_of(sampler) -> list:
    return sd.read_rows(sampler.path)


def daemon_rows(sampler) -> dict:
    """`{pid: [row]}`: every row written, not only the one the reader keeps."""
    out: dict = {}
    for row in rows_of(sampler):
        if "daemon_pid" in row:
            out.setdefault(row["daemon_pid"], []).append(row)
    return out


def block_of(sampler, invocations=(), resolved=None) -> dict:
    report: dict = {"cpu_time": {"total_cpu_us": 7}}
    sd.attach(report, sampler.path, invocations, resolved)
    assert report["cpu_time"]["total_cpu_us"] == 7, "a daemon's CPU went into the traced total"
    return report["cpu_time"]["sandbox_daemons"]


def near(read_us: int, truth_s: float, low: float = TICKS, high: float = 0.05) -> bool:
    return truth_s - low <= read_us / 1e6 <= truth_s + high


def test_each_daemon_is_read_once_and_no_one_elses(trees, samples):
    def sandboxed(comm):
        nest = actor(CASD, burn=0.1, name=f"casd-{comm}", kids=[fuse(f"fuse-{comm}", 0.1)])
        return actor(comm, kids=[nest])

    casd = actor(
        CASD,
        name="casd",
        burn=0.3,
        kids=[
            fuse("one", 0.5, "v-one"),
            fuse("two", 0.3, "v-two"),
            fuse("nobody", 0.2, "v-nobody"),
            fuse("empty", 0.2, ""),
        ],
    )
    show = actor("python3", name="show", kids=[actor(CASD, name="casd-show", burn=0.1)])
    bst = actor("bst", kids=[casd, sandboxed("bwrap"), sandboxed("buildbox-run-bubblewrap")])
    tree = trees(actor("bga", kids=[bst, show]))
    beside = trees(actor(CASD, name="casd-beside", burn=0.1, kids=[fuse("fuse-beside", 0.1)]), "beside")
    names = ("casd", "one", "two", "nobody", "empty")
    truth = dict(zip(names, tree.burned(*names)))
    tree.burned("casd-bwrap", "fuse-bwrap", "casd-buildbox-run-bubblewrap", "fuse-buildbox-run-bubblewrap")
    tree.burned("casd-show")
    beside.burned("casd-beside", "fuse-beside")
    proc = types.SimpleNamespace(pid=tree.pid("show"), returncode=None)

    with sd.Watch(samples, types.SimpleNamespace(proc=proc), root=tree.proc.pid) as watch:
        settled(watch.daemons)

    written = daemon_rows(samples)
    assert set(written) == {tree.pid(name) for name in names}
    assert [len(rows) for rows in written.values()] == [1] * len(names)
    pids = {name: tree.pid(name) for name in names}
    for name in names:
        assert near(written[pids[name]][0]["cpu_us"], truth[name]), name
    assert not tracer.read_element_cpu_samples(samples.path), "the element readers took a daemon's row"

    # The invocation order is not the fuses' order, and `resolved` outranks the row's own name.
    invocations = [
        {"invocation_id": 2, "view": "v-two", "dir_tag": "static.bst"},
        {"invocation_id": 1, "view": "v-one", "dir_tag": "buildstream-build"},
        {"invocation_id": 3, "view": "", "dir_tag": "empty.bst"},
    ]
    block = block_of(samples, invocations, {"1": "app.bst"})
    assert block["available"] and block["reason"] == "2 of 4 fuse views named by no sandbox record"
    assert set(block["per_element"]) == {"app.bst", "static.bst"}
    assert near(block["per_element"]["app.bst"]["fuse_cpu_us"], truth["one"])
    assert near(block["per_element"]["static.bst"]["fuse_cpu_us"], truth["two"])
    assert block["per_element"]["app.bst"]["views"] == 1
    assert (block["fuse_views"], block["sandboxes"]) == (3, 2)
    attributed = sum(entry["fuse_cpu_us"] for entry in block["per_element"].values())
    assert block["fuse_cpu_us"] == attributed + block["unattributed_fuse_cpu_us"]
    assert near(block["unattributed_fuse_cpu_us"], truth["nobody"] + truth["empty"], 2 * TICKS, 0.1)
    assert block["cpu_us"] == block["casd_cpu_us"] + block["fuse_cpu_us"]

    # An element no traced process ran in still reaches its join row.
    report = {"cpu_time": {"per_element": {"app.bst": {"cpu_us": 5}}, "sandbox_daemons": block}}
    view = _plane2_view(report)
    assert view["static.bst"]["fuse_cpu_us"] == block["per_element"]["static.bst"]["fuse_cpu_us"]
    assert view["app.bst"]["cpu_us"] == 5 and view["app.bst"]["fuse_cpu_us"] > 0


def test_a_daemon_is_still_read_after_its_bst_is_killed(trees, samples):
    casd = actor(CASD, name="casd", burn=0.3, more=0.7, kids=[fuse("fuse", 0.3, more=0.7)])
    tree = trees(actor("bga", kids=[actor("bst", name="bst", kids=[casd])]))
    tree.burned("casd", "fuse")

    with sd.Watch(samples, root=tree.proc.pid) as watch:
        settled(watch.daemons)
        os.kill(tree.pid("bst"), signal.SIGKILL)
        gone(tree.pid("bst"))
        settled(watch.daemons)
        tree.tell("more")
        truth = tree.read("casd.again"), tree.read("fuse.again")
        settled(watch.daemons)

    block = block_of(samples)
    assert near(block["casd_cpu_us"], truth[0]) and near(block["fuse_cpu_us"], truth[1])


def test_what_was_not_read_is_what_casd_reaped_beyond_its_fuses(trees, samples):
    """A renamed fuse lives long enough to be seen and is in no figure; twenty 30 ms ones mostly fall between reads."""
    serial = [actor("fuse-renamed", burn=0.4, life=0.9)]
    serial += [fuse(None, 0.03, life=0) for _ in range(20)]
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", wait="go", serial=serial)]))
    tree.burned("casd")

    with sd.Watch(samples, root=tree.proc.pid) as watch:
        settled(watch.daemons)
        tree.tell("go")
        truth = tree.read("casd.reaped")
        settled(watch.daemons)

    block = block_of(samples)
    fuses = block["fuse_cpu_us"] or 0
    assert near(fuses + block["unread_us"], truth, 0.06, 0.06), (fuses, block["unread_us"], truth)
    assert block["unread_us"] / 1e6 >= 0.4 - TICKS


def test_a_failed_read_is_not_a_process_gone(trees, samples, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.1, kids=[fuse("fuse", 0.4)])]))
    truth = tree.burned("casd", "fuse")[1]
    broken = threading.Event()

    def out_of_files(path, *args, **kwargs):
        if broken.is_set() and str(path).startswith("/proc/"):
            raise OSError(errno.EMFILE, "Too many open files")
        return builtins.open(path, *args, **kwargs)

    monkeypatch.setattr(sd, "open", out_of_files, raising=False)
    with sd.Watch(samples, root=tree.proc.pid) as watch:
        settled(watch.daemons)
        broken.set()
        until(lambda: watch.daemons.faults >= 8, "no read failed")
        broken.clear()
        settled(watch.daemons)

    assert [len(rows) for rows in daemon_rows(samples).values()] == [1, 1]
    block = block_of(samples)
    assert near(block["fuse_cpu_us"], truth) and block["read_faults"] >= 8


def test_a_tick_that_raises_is_counted_and_the_thread_reads_on(trees, samples, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.1, kids=[fuse("fuse", 0.3)])]))
    truth = tree.burned("casd", "fuse")[1]
    real, raised = sd.view_of, []

    def raises_twice(pid):
        if len(raised) < 2:
            raised.append(pid)
            raise RuntimeError("a fault of our own")
        return real(pid)

    monkeypatch.setattr(sd, "view_of", raises_twice)
    with sd.Watch(samples, root=tree.proc.pid) as watch:
        settled(watch.daemons)
        settled(watch.daemons)

    block = block_of(samples)
    assert near(block["fuse_cpu_us"], truth) and block["read_faults"] == 2


def test_the_last_read_is_taken_at_teardown(trees):
    casd = actor(CASD, name="casd", burn=0.1, more=0.5, kids=[fuse("fuse", 0.1, more=0.5)])
    tree = trees(actor("bga", kids=[casd]))
    tree.burned("casd", "fuse")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    tree.tell("more")
    truth = {"casd": tree.read("casd.again"), "fuse": tree.read("fuse.again")}
    daemons.close()

    block = sd.summary(written)
    assert near(block["casd_cpu_us"], truth["casd"]) and near(block["fuse_cpu_us"], truth["fuse"])


def test_a_fuse_leaving_between_its_read_and_casds_is_counted_once(trees, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.5)])]))
    truth = tree.burned("casd", "fuse")[1]
    casd, leaver = tree.pid("casd"), tree.pid("fuse")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    real, armed, read_first = sd.stat, [True], []

    def the_fuse_leaves(pid):
        if pid == leaver:
            read_first.append(pid)
        elif pid == casd and read_first and armed:
            armed.clear()
            tree.tell("release.fuse")
            gone(leaver)
        return real(pid)

    monkeypatch.setattr(sd, "stat", the_fuse_leaves)
    daemons.tick()
    assert not armed, "the fuse never left"
    os.kill(casd, signal.SIGKILL)  # casd goes before another read could mend the figure
    gone(casd)
    daemons.close()

    block = sd.summary(written)
    assert near(block["fuse_cpu_us"] + block["unread_us"], truth, 0.05, 0.08), (block, truth)


def test_six_casds_in_turn_are_all_seen(trees, samples):
    serial = [actor(CASD, burn=0.05, life=0.6) for _ in range(6)]
    tree = trees(actor("bga", kids=[actor("bst", name="bst", wait="go", serial=serial)]))
    tree.burned("bst")

    with sd.Watch(samples, root=tree.proc.pid) as watch:
        settled(watch.daemons)
        tree.tell("go")
        tree.read("bst.reaped")

    assert len(daemon_rows(samples)) == 6


def test_a_read_that_hangs_does_not_hold_the_teardown(trees, samples, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.1, kids=[fuse("fuse", 0.1)])]))
    tree.burned("casd", "fuse")
    stuck, release = threading.Event(), threading.Event()
    hung = f"/proc/{tree.pid('fuse')}/stat"
    armed = threading.Event()

    def hangs(path, *args, **kwargs):
        if armed.is_set() and str(path) == hung:
            stuck.set()
            release.wait(20)
        return builtins.open(path, *args, **kwargs)

    monkeypatch.setattr(sd, "open", hangs, raising=False)
    watch = sd.Watch(samples, root=tree.proc.pid)
    watch.__enter__()
    try:
        settled(watch.daemons)
        armed.set()
        assert stuck.wait(30)
        began = time.monotonic()
        watch.__exit__(None, None, None)
        took = time.monotonic() - began
        assert took < sd.JOIN_S + 2, took
        assert block_of(samples) == {"available": False, "reason": UNCLOSED}
    finally:
        release.set()
        watch._thread.join(30)


def open_that_fails(monkeypatch) -> threading.Event:
    """Set the event and every `/proc` open the sampler makes is refused."""
    broken = threading.Event()

    def out_of_files(path, *args, **kwargs):
        if broken.is_set() and str(path).startswith("/proc/"):
            raise OSError(errno.EMFILE, "Too many open files")
        return builtins.open(path, *args, **kwargs)

    monkeypatch.setattr(sd, "open", out_of_files, raising=False)
    return broken


def casd_row(daemons) -> dict:
    return next(row for row in daemons.live.values() if row["comm"] == CASD)


def test_a_failed_read_leaves_no_bound_until_one_succeeds(trees, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.1)])]))
    tree.burned("casd", "fuse")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    real, failing = sd.stat, []
    monkeypatch.setattr(sd, "stat", lambda pid: None if pid in failing else real(pid))
    for name in ("casd", "fuse"):
        failing[:] = [tree.pid(name)]
        daemons.safely()
        assert casd_row(daemons)["unread"] is None, f"the {name}'s read failed and a bound stayed"
        failing.clear()
        daemons.tick()
        assert casd_row(daemons)["unread"] is not None, f"a good read after the {name}'s gave no bound"
    monkeypatch.setattr(sd, "children", lambda pid: (_ for _ in ()).throw(RuntimeError("a fault of our own")))
    daemons.safely()
    assert casd_row(daemons)["unread"] is None, "a tick that raised left the bound"


def test_a_child_reaped_while_its_read_fails_leaves_no_bound(trees, monkeypatch):
    """Not a fuse: whatever casd started and reaps during the fault is in no figure."""
    casd = actor(CASD, name="casd", burn=0.05, kids=[actor("cp", name="other", burn=0.4)])
    tree = trees(actor("bga", kids=[casd]))
    tree.burned("casd", "other")
    other = tree.pid("other")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    real = sd.stat
    monkeypatch.setattr(sd, "stat", lambda pid: None if pid == other else real(pid))
    tree.tell("release.other")
    gone(other)
    daemons.tick()
    os.kill(tree.pid("casd"), signal.SIGKILL)
    gone(tree.pid("casd"))
    daemons.close()
    assert sd.summary(written)["unread_us"] is None, written


def test_what_casd_runs_under_a_sandbox_is_not_re_read(trees):
    kids = [actor("buildbox-run-bubblewrap", name="nested"), actor("bwrap", name="wrapped")]
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[*kids, fuse("fuse", 0.05)])]))
    tree.burned("casd", "nested", "wrapped", "fuse")
    daemons = sd.Daemons(tree.proc.pid, lambda row: True)
    daemons.tick()
    daemons.tick()
    assert {pid for pid, _ in daemons.live} == {tree.pid("casd"), tree.pid("fuse")}


def test_a_pid_reused_by_another_start_is_another_process(monkeypatch):
    written, write = sink()
    daemons = sd.Daemons(os.getpid(), write)
    daemons._keep(1, sd.Stat(FUSE, 7, 300_000, 0), None)
    monkeypatch.setattr(sd, "stat", lambda pid: sd.Stat(FUSE, 9, 10_000, 0))
    monkeypatch.setattr(sd, "children", lambda pid: ([], 0))
    assert daemons._reread((1, 7)) is False, "the other process was read as the one that left"
    daemons._keep(1, sd.stat(1), None)
    daemons.close()
    assert sd.summary(written)["fuse_cpu_us"] == 310_000, written


def test_a_spell_of_refused_reads_is_a_gap_and_no_bound(trees, monkeypatch):
    """The breaker's case: every open failed for 2 s, and it published "up to 0.00s more" and a 100 ms gap."""
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.3)])]))
    tree.burned("casd", "fuse")
    broken = open_that_fails(monkeypatch)
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    broken.set()
    for _ in range(3):  # no two faulted reads are as far apart as the two good ones around them
        daemons.safely()
        time.sleep(0.3)
    os.kill(tree.pid("casd"), signal.SIGKILL)
    gone(tree.pid("casd"))
    broken.clear()
    daemons.close()

    block = sd.summary(written)
    assert block["unread_us"] is None and "reads of /proc failed" in block["reason"], block
    assert block["daemon_reads"] == 3, "a read with a fault counted"
    assert block["longest_gap_us"] >= 900_000 and block["longest_find_gap_us"] >= 900_000, block
    assert block["mean_gap_us"] >= 450_000, block


def test_the_open_gap_is_counted_and_the_mean_is_not_the_longest(trees, monkeypatch):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.1)])]))
    tree.burned("casd", "fuse")
    broken = open_that_fails(monkeypatch)
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    for wait in (0.0, 0.4, 0.1):
        time.sleep(wait)
        daemons.tick()
    broken.set()
    time.sleep(0.8)
    daemons.close()
    closing = written[-1]
    assert closing["daemon_reads"] == 3 and closing["longest_gap_us"] >= 800_000, closing
    assert closing["longest_find_gap_us"] >= 800_000, closing
    assert 250_000 <= closing["mean_gap_us"] < 0.75 * 400_000 + 100_000, closing


def test_a_row_the_file_refused_is_written_again(trees):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.2)])]))
    truth = tree.burned("casd", "fuse")[1]
    written, refused = [], {FUSE}

    def write(row):
        if row.get("daemon") in refused:
            return False
        written.append(row)
        return True

    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    tree.tell("release.fuse")
    gone(tree.pid("fuse"))
    daemons.tick()
    assert daemons.pending and not written
    refused.clear()
    daemons.tick()
    assert [row["daemon"] for row in written] == [FUSE] and near(written[0]["cpu_us"], truth)

    refused.add(CASD)  # a row still unwritten at the end: no closing row, so no figure
    daemons.close()
    assert sd.summary(written) == {"available": False, "reason": UNCLOSED}


def test_a_fuse_outlives_its_casd_and_casds_last_bound_stands(trees):
    casd = actor(CASD, name="casd", burn=0.05, kids=[fuse("fuse", 0.2, more=0.7)])
    tree = trees(actor("bga", kids=[casd]))
    tree.burned("casd", "fuse")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    os.kill(tree.pid("casd"), signal.SIGKILL)
    gone(tree.pid("casd"))
    daemons.tick()
    tree.tell("more")
    truth = tree.read("fuse.again")
    daemons.close()

    block = sd.summary(written)
    assert near(block["fuse_cpu_us"], truth), (block, truth)
    assert block["unread_us"] == 0, "a casd that left lost the bound it had"


def test_a_casd_gone_before_its_first_settle_keeps_what_it_had_reaped(trees):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", serial=[actor("cp", burn=0.3, life=0)])]))
    truth = tree.read("casd.reaped")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons._find()
    os.kill(tree.pid("casd"), signal.SIGKILL)
    gone(tree.pid("casd"))
    daemons.close()
    assert near(sd.summary(written)["unread_us"], truth), (written, truth)


def test_a_fuse_gone_mid_settle_is_settled_in_the_same_tick(trees, monkeypatch):
    kids = [fuse("fuse", 0.2), actor("cp", name="other", burn=0.4)]
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=kids)]))
    tree.burned("casd", "fuse", "other")
    casd, leaver, other = (tree.pid(name) for name in ("casd", "fuse", "other"))
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    real, armed, read_first = sd.stat, [True], []

    def both_leave(pid):
        if pid == other:
            read_first.append(pid)
        elif pid == casd and read_first and armed:
            armed.clear()
            tree.tell("release.fuse")
            tree.tell("release.other")
            gone(leaver)
            gone(other)
        return real(pid)

    monkeypatch.setattr(sd, "stat", both_leave)
    daemons.tick()
    said = casd_row(daemons)["unread"] + sum(row["unread_us"] or 0 for row in written)  # `other` has a row of its own
    assert not armed and near(said, 0.4, 2 * TICKS, 0.05), (casd_row(daemons), written)


def test_a_row_keeps_its_casd_and_its_largest_reading():
    daemons = sd.Daemons(os.getpid(), lambda row: True)
    daemons._keep(1, sd.Stat(CASD, 7, 50_000, 30_000), (2, 3))
    daemons._keep(1, sd.Stat(CASD, 7, 10_000, 20_000), None)
    row = daemons.live[(1, 7)]
    assert (row["casd"], row["own"], row["reaped"]) == ((2, 3), 50_000, 30_000)


def test_a_reaped_show_skips_no_one(trees, samples):
    """Its pid may be someone else's by then; here it is a casd's."""
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.1)]))
    tree.burned("casd")
    proc = types.SimpleNamespace(pid=tree.pid("casd"), returncode=0)
    with sd.Watch(samples, types.SimpleNamespace(proc=proc), root=tree.proc.pid) as watch:
        settled(watch.daemons)
    assert list(daemon_rows(samples)) == [proc.pid]


def test_only_a_re_reads_own_cpu_spaces_the_reads(monkeypatch):
    """Neither a dear walk nor a write that blocks: a 1 s stall must not blind the sampler for 10."""
    waits: list = []
    burn = [0.0]

    def busy(until_s):
        began = time.thread_time()
        while time.thread_time() - began < until_s:
            pass

    daemons = sd.Daemons(os.getpid(), lambda row: time.sleep(0.05) or True)
    daemons.live[(1, 1)] = {"casd": None, "view": "", "own": 0, "reaped": 0, "unread": 0, "comm": FUSE}
    monkeypatch.setattr(daemons, "_find", lambda: busy(0.05))
    monkeypatch.setattr(daemons, "_reread", lambda key: busy(burn[0]))
    monkeypatch.setattr(sd, "children", lambda pid: ([], 0))  # pid 1's are the whole host's
    monkeypatch.setattr(daemons, "close", lambda: None)
    watch = sd.Watch(None)

    def wait(seconds):
        waits.append(seconds)
        burn[0] = 0.05
        daemons.find_at = 0.0

    watch._stop = types.SimpleNamespace(is_set=lambda: len(waits) == 2, wait=wait)
    daemons.pending = [{}]
    watch._run(daemons)
    assert waits[0] <= sd.READ_S and waits[1] >= sd.SHARE * 0.05, waits


def test_a_dear_walk_is_spaced_out(monkeypatch):
    daemons = sd.Daemons(os.getpid(), lambda row: True)
    walks: list = []
    monkeypatch.setattr(daemons, "_find", lambda: walks.append(time.sleep(2 * sd.WALK_S)))
    daemons.tick()
    daemons.tick()
    assert len(walks) == 1
    time.sleep(2.5 * sd.SHARE * sd.WALK_S)
    daemons.tick()
    assert len(walks) == 2


def told_tree(monkeypatch, stats, kids):
    """`/proc` as a script: `stats[pid]` is what each successive read of it gives, the last one for good."""
    monkeypatch.setattr(sd, "stat", lambda pid: stats[pid].pop(0) if len(stats[pid]) > 1 else stats[pid][0])
    monkeypatch.setattr(sd, "children", lambda pid: (kids.get(pid, []), 0))
    monkeypatch.setattr(sd, "view_of", lambda pid: "v")


def test_a_casd_that_leaves_unsettled_keeps_the_bound_of_its_last_read(monkeypatch):
    """A fuse leaves after casd's read, so that pass settles nothing, and casd is gone by the next."""
    fuses = {pid: [sd.Stat(FUSE, 1, 10_000, 0)] * (pid - 8) + [sd.GONE] for pid in range(10, 14)}
    casd = [sd.Stat(CASD, 1, 0, 0), sd.Stat(CASD, 1, 0, 500_000), sd.GONE]
    told_tree(monkeypatch, {1: [sd.Stat("bga", 1, 0, 0)], 2: casd, **fuses}, {1: [2], 2: list(fuses)})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    daemons.close()
    row = next(row for row in written if row.get("daemon") == CASD)
    assert row["unread_us"] >= 400_000, written


@pytest.mark.parametrize("then, cpu", [(FUSE, (20_000, 30_000)), (None, (30_000, None))], ids=["execs", "leaves"])
def test_a_casds_child_still_named_casd_is_counted_once(monkeypatch, then, cpu):
    """A fork reads as buildbox-casd until it execs; what casd reaps of it is not also unread."""
    after = [sd.Stat(then, 1, 30_000, 0)] * 2 if then else []
    left = 30_000 if then else 10_000
    casd = [sd.Stat(CASD, 1, 20_000, 0)] * (4 if then else 2) + [sd.Stat(CASD, 1, 20_000, left)]
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: casd, 3: [sd.Stat(CASD, 1, 10_000, 0), *after, sd.GONE]}
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    for _ in range(4):
        daemons.safely()
    daemons.close()
    block = sd.summary(written)
    assert daemons.faults == 0
    assert (block["casd_cpu_us"], block["fuse_cpu_us"], block["unread_us"]) == (*cpu, 0)


def test_a_casd_behind_a_wrapper_of_its_name_is_read(trees):
    inner = actor(CASD, name="inner", burn=0.3, kids=[fuse("fuse", 0.4)])
    tree = trees(actor("bga", kids=[actor(CASD, name="outer", kids=[inner])]))
    casd, fused = tree.burned("inner", "fuse")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    daemons.tick()
    tree.tell("release.fuse")
    gone(tree.pid("fuse"))
    daemons.tick()
    tree.tell("release.inner")
    gone(tree.pid("inner"))
    daemons.close()
    block = sd.summary(written)
    assert near(block["fuse_cpu_us"], fused) and near(block["casd_cpu_us"], casd, high=0.1), (block, casd, fused)
    assert block["unread_us"] <= 100_000, "what the inner casd used and reaped is unread a second time"


def wrapped(way: str) -> dict:
    """UX-2752: `outer` is called buildbox-casd and is not the daemon; `inner` is, by the name its wrapper gives it."""
    held = {"name": "inner", "burn": 0.3, "more": 0.5, "kids": [fuse("fuse", 0.4)]}
    if way == "another name":  # `buildbox-casd.real`, as the kernel cuts it
        return actor(CASD, name="outer", burn=0.2, kids=[actor("buildbox-casd.r", **held)])
    if way == "no name of casd's":
        return actor(CASD, name="outer", burn=0.2, kids=[actor("daemon", **held)])
    if way == "timeout":
        return actor(CASD, name="outer", burn=0.2, kids=[actor("timeout", name="between", kids=[actor(CASD, **held)])])
    return actor("buildbox-casd.r", **held)  # the wrapper exec'd: its pid is the daemon's


@pytest.mark.parametrize("last", ["alive", "gone", "all killed"])
@pytest.mark.parametrize("way", ["another name", "no name of casd's", "timeout", "exec"])
def test_a_wrapped_casd_is_in_a_figure_or_the_bound_once(trees, way, last):
    tree = trees(actor("bga", kids=[wrapped(way)]))
    fused = tree.burned("inner", "fuse")[1]
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    tree.tell("more")
    casd = tree.read("inner.again")
    busy = 0 if way == "exec" else tree.burned("outer")[0]
    daemons.tick()
    if last == "gone":
        for name in ("fuse", "inner"):
            tree.tell(f"release.{name}")
            gone(tree.pid(name))
            daemons.tick()  # both within one tick leave the bound too large, never too small (round 257's Low)
    elif last == "all killed":  # no wrapper is left to say what it reaped
        for name in ("outer", "between", "inner"):
            if (tree.where / f"{name}.pid").exists():
                os.kill(tree.pid(name), signal.SIGKILL)
        gone(tree.pid("inner"))
    daemons.close()
    block = sd.summary(written)
    assert near(block["fuse_cpu_us"], fused), (written, fused)
    named = busy if way == "no name of casd's" else busy + casd
    assert near(block["casd_cpu_us"], named, 2 * TICKS, 0.12), (written, named)
    assert near(block["cpu_us"] + block["unread_us"], busy + casd + fused, 3 * TICKS, 0.15), (
        written,
        busy,
        casd,
        fused,
    )


def test_a_fuse_that_starts_later_under_a_wrapped_casd_is_read(monkeypatch):
    """And what a fuse itself starts is in the bound, in no figure (`UX-3005`)."""
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat("daemon", 1, 0, 0)]}
    stats |= {4: [sd.Stat(FUSE, 1, 70_000, 0)], 5: [sd.Stat("cp", 1, 90_000, 0)]}
    kids = {1: [2], 2: [3], 4: [5]}
    told_tree(monkeypatch, stats, kids)
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    kids[3] = [4]
    daemons.tick()
    daemons.close()
    assert [(row["daemon_pid"], row["cpu_us"]) for row in written if "daemon_pid" in row] == [
        (2, 0),
        (4, 70_000),
        (5, 0),
    ]
    assert sd.summary(written)["unread_us"] == 90_000


@pytest.mark.parametrize("name", [FUSE, "buildbox-run"])
def test_a_wrapper_that_reaped_a_helper_and_then_execs_counts_it_once(monkeypatch, name):
    """The helper has a row of its own; the wrapper's is by then a fuse's or a sandbox's, which says no unread."""
    helper = [sd.Stat("prep", 1, 500_000, 0)] * 3 + [sd.GONE]
    wrap = [sd.Stat("wrap", 1, 0, 0)] * 3 + [sd.Stat("wrap", 1, 0, 500_000), sd.Stat(name, 1, 0, 500_000)] * 1
    wrap += [sd.Stat(name, 1, 0, 500_000)] * 2 + [sd.GONE]
    casd = [sd.Stat(CASD, 1, 0, 0)] * 9 + [sd.Stat(CASD, 1, 0, 500_000)]
    kids = {1: [2], 2: [3], 3: [4]}
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: casd, 3: wrap, 4: helper}
    told_tree(monkeypatch, stats, kids)
    written, write = sink()
    daemons = sd.Daemons(1, write)
    for _ in range(8):
        daemons.safely()
    daemons.close()
    assert daemons.faults == 0 and stats[3] == [sd.GONE] == stats[4]
    assert sd.summary(written)["unread_us"] == 500_000, written


def test_what_a_wrapper_reaped_just_before_it_left_stays_in_the_bound(monkeypatch):
    """Listed after it reaped a helper, gone before its settle: its row never said the helper, so casd's bound does."""
    wrap = [sd.Stat("wrap", 1, 0, 0)] * 3 + [sd.Stat("wrap", 1, 0, 300_000), sd.GONE]
    casd = [sd.Stat(CASD, 1, 0, 0)] * 4 + [sd.Stat(CASD, 1, 0, 300_000)]
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: casd, 3: wrap}
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    for _ in range(3):
        daemons.safely()
    daemons.close()
    assert daemons.faults == 0 and stats[3] == [sd.GONE]
    assert sd.summary(written)["unread_us"] == 300_000, written


def test_what_a_fuse_had_reaped_when_first_seen_stays_in_the_bound(monkeypatch):
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 3: [sd.Stat(FUSE, 1, 10_000, 40_000)] * 2 + [sd.GONE]}
    stats[2] = [sd.Stat(CASD, 1, 0, 0)] * 3 + [sd.Stat(CASD, 1, 0, 50_000)]
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    for _ in range(3):
        daemons.safely()
    daemons.close()
    assert daemons.faults == 0 and stats[3] == [sd.GONE]
    assert sd.summary(written)["unread_us"] == 40_000, written


def test_a_wrapper_that_leaves_nothing_writes_no_row(monkeypatch):
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat("sh", 1, 0, 0)]}
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    daemons.close()
    assert [row["daemon_pid"] for row in written if "daemon_pid" in row] == [2]


def test_a_file_that_refuses_is_asked_once_a_tick():
    asked: list = []
    daemons = sd.Daemons(os.getpid(), asked.append)
    daemons.pending = [{"row": number} for number in range(50)]
    daemons._flush()
    assert asked == [{"row": 0}] and len(daemons.pending) == 50


class TestWhatWasNotMeasuredSaysWhy:
    def _watch(self, trees, samples, kids):
        tree = trees(actor("bga", name="root", kids=kids))
        tree.burned("root", *[kid["name"] for kid in kids])
        with sd.Watch(samples, root=tree.proc.pid) as watch:
            settled(watch.daemons)
        return block_of(samples)

    def test_no_casd(self, trees, samples):
        block = self._watch(trees, samples, [actor("bst", name="bst")])
        assert not block["available"] and "no buildbox-casd was seen" in block["reason"]
        assert not {"cpu_us", "casd_cpu_us", "fuse_cpu_us", "unread_us"} & set(block)
        assert "not measured" in sd.text_line({"sandbox_daemons": block})

    def test_no_fuse(self, trees, samples):
        block = self._watch(trees, samples, [actor(CASD, name="casd", burn=0.2)])
        assert block["fuse_cpu_us"] is None and block["unattributed_fuse_cpu_us"] is None
        assert block["cpu_us"] == block["casd_cpu_us"] and block["per_element"] == {}
        assert "no buildbox-fuse was seen" in block["reason"]

    def test_no_samples_file(self, tmp_path):
        sampler = tracer.ElementCpuSampler(str(tmp_path / "no" / "dir" / "cpu"), str(tmp_path / "none"))
        with sampler, sd.Watch(sampler):
            ran = True
        block = block_of(sampler)
        assert ran and block == {"available": False, "reason": "no CPU samples file was written"}

    def test_a_thread_that_cannot_start(self, samples, monkeypatch):
        class Refused(threading.Thread):
            def start(self):
                raise RuntimeError("can't start new thread")

        monkeypatch.setattr(sd, "threading", types.SimpleNamespace(Thread=Refused, Event=threading.Event))
        with sd.Watch(samples):
            ran = True
        block = block_of(samples)
        assert ran and not block["available"] and "can't start new thread" in block["reason"]

    def test_an_unreadable_proc(self, samples, monkeypatch):
        def refused(path, *args, **kwargs):
            if str(path).startswith("/proc/"):
                raise PermissionError(errno.EACCES, "Permission denied", str(path))
            return builtins.open(path, *args, **kwargs)

        monkeypatch.setattr(sd, "open", refused, raising=False)
        with sd.Watch(samples):
            ran = True
        block = block_of(samples)
        assert ran and not block["available"] and "Permission denied" in block["reason"]

    def test_a_report_from_before_the_rows(self, tmp_path):
        old = tmp_path / "cpu.jsonl"
        old.write_text('{"kind": "element cpu samples"}\n{"t": 1.0, "pid": 4, "cpu_us": 5}\n')
        for path in (str(old), None):
            report: dict = {}
            sd.attach(report, path)
            assert report == {} and "not measured" in sd.text_line(report)
        assert list(tracer.read_element_cpu_samples(str(old))) == [{"t": 1.0, "pid": 4, "cpu_us": 5}]

    def test_an_element_named_daemon_is_not_a_daemon_row(self, tmp_path):
        old = tmp_path / "cpu.jsonl"
        old.write_text('{"t": 1.0, "pid": 4, "root": 2, "element": "daemon-tools.bst", "cpu_us": 5}\n')
        report: dict = {}
        sd.attach(report, str(old))
        assert report == {}

    def test_a_row_of_the_wrong_types_is_dropped(self, tmp_path):
        bad = [
            {"daemon": FUSE, "daemon_pid": [1], "start": 1, "view": "a", "cpu_us": 5, "unread_us": None},
            {"daemon": FUSE, "daemon_pid": 2, "start": 1, "view": "a", "cpu_us": "5", "unread_us": None},
            {"daemon": FUSE, "daemon_pid": 3},
            {"daemon_sampler": "failed", "why": 7},
            {"daemon_reads": "3"},
        ]
        good = rows((CASD, 1, 20, "", 0))
        path = tmp_path / "cpu.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in [*bad, *good]))
        assert sd.read_rows(str(path)) == good


def rows(*daemons, faults=0):
    """Written rows, as `(comm, pid, cpu_us, view, unread_us)`."""
    out = [{"daemon_sampler": "started"}]
    for comm, pid, cpu, view, unread in daemons:
        out.append({"daemon": comm, "daemon_pid": pid, "start": 1, "view": view, "cpu_us": cpu, "unread_us": unread})
    closing = {"daemon_reads": 3, "mean_gap_us": None, "longest_gap_us": 0, "longest_find_gap_us": 0}
    return out + [dict(closing, read_faults=faults)]


class TestTheReader:
    BOUND = [
        {"invocation_id": 1, "view": "a", "dir_tag": "a.bst"},
        {"invocation_id": 2, "view": "both", "dir_tag": "a.bst"},
        {"invocation_id": 3, "view": "both", "dir_tag": "b.bst"},
        {"invocation_id": 4, "view": "", "dir_tag": "empty.bst"},
        {"invocation_id": 5, "view": "tiny", "dir_tag": "tiny.bst"},
    ]

    def test_one_reading_per_process_the_largest(self):
        block = sd.summary(rows((FUSE, 2, 30, "a", None), (FUSE, 2, 50, "a", None)), self.BOUND)
        assert block["fuse_cpu_us"] == 50 and block["per_element"] == {"a.bst": {"fuse_cpu_us": 50, "views": 1}}

    def test_a_view_of_two_elements_an_empty_one_and_an_unknown_one_join_none(self):
        found = rows(*[(FUSE, i, 10, view, None) for i, view in enumerate(("both", "", "never-bound"))])
        block = sd.summary(found, self.BOUND)
        assert block["per_element"] == {} and block["unattributed_fuse_cpu_us"] == 30

    def test_one_casd_unread_leaves_no_partial_sum(self):
        found = rows((CASD, 1, 20, "", 100), (CASD, 3, 20, "", None), (FUSE, 2, 30, "a", None), faults=3)
        block = sd.summary(found, self.BOUND)
        assert block["unread_us"] is None and block["reason"] == "3 reads of /proc failed, so a daemon may be missing"

    def test_a_failed_read_is_said_beside_a_whole_bound(self):
        """A second casd came and went while the reads failed: the first one's bound is no sign of it."""
        block = sd.summary(rows((CASD, 1, 20, "", 0), (FUSE, 2, 30, "a", None), faults=18), self.BOUND)
        assert block["unread_us"] == 0 and block["reason"].startswith("18 reads of /proc failed")

    def test_a_fuse_alone_leaves_casd_unmeasured(self):
        block = sd.summary(rows((FUSE, 2, 30, "a", None)), self.BOUND)
        assert (block["casd_cpu_us"], block["unread_us"]) == (None, None)
        assert block["reason"] == "no buildbox-casd was seen"

    def test_a_fuse_under_a_clock_tick_is_not_a_zero(self):
        block = sd.summary(rows((CASD, 1, 20, "", 0), (FUSE, 2, 0, "tiny", None)), self.BOUND)
        assert block["fuse_cpu_us"] is None and block["per_element"] == {}
        assert block["reason"] == "every buildbox-fuse read under one clock tick"

    @pytest.mark.parametrize(
        "views, reason",
        [
            (("a", "tiny"), None),
            (("a", "cut"), "1 of 2 fuse views named by no sandbox record"),
            (("a", "", ""), "2 of 3 fuse views named by no sandbox record"),
            (("a", "both"), "1 of 2 fuse views bound to no single element"),
            (("a", "a"), None),
        ],
    )
    def test_a_view_no_sandbox_record_names_is_counted_in_the_reason(self, views, reason):
        """UX-2685: one invocation row of two was cut, and `reason` read as nothing left unjoined."""
        found = rows((CASD, 1, 20, "", 0), *[(FUSE, 2 + i, 10, view, None) for i, view in enumerate(views)])
        assert sd.summary(found, self.BOUND)["reason"] == reason

    def test_fuses_with_no_sandbox_record_say_why_none_is_joined(self):
        block = sd.summary(rows((CASD, 1, 20, "", 0), (FUSE, 2, 30, "a", None)))
        assert block["sandboxes"] is None and block["unattributed_fuse_cpu_us"] == 30
        assert block["reason"] == "no sandbox record names a view, so no fuse joins an element"


def test_the_terminal_says_it_beside_the_traced_cpu():
    cpu_time = tracer.compute_cpu_time([{"element": "a.bst", "cpu_us": 5, "start_ts": 0.0, "end_ts": 1.0}])
    old = tracer._format_cpu_time(cpu_time)[-1]
    assert old == "Sandbox daemons' CPU: not measured - this report holds no reading of them"
    cpu_time["sandbox_daemons"] = sd.summary(rows((CASD, 1, 500_000, "", 250_000), (FUSE, 2, 900_000, "a", None)))
    said = tracer._format_cpu_time(cpu_time)[-1]
    assert said.startswith("Sandbox daemons: 1.40s CPU outside every element, up to 0.25s more not read"), said


def test_two_writers_of_the_samples_file_lose_no_row(samples):
    """A handle that writes each row in two halves: only the lock keeps the other thread out of the middle."""
    handle, said = samples._handle, []

    def halves(text):
        handle.write(text[: len(text) // 2])
        time.sleep(0.001)
        handle.write(text[len(text) // 2 :])

    samples._handle = types.SimpleNamespace(write=halves, flush=handle.flush, close=handle.close)

    def writer(tag):
        for n in range(40):
            said.append(samples._write({"daemon_sampler": f"{tag}{n}"}))

    threads = [threading.Thread(target=writer, args=(tag,)) for tag in "ab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert len(rows_of(samples)) == 80 and said == [True] * 80

    def full():
        raise OSError(errno.ENOSPC, "No space left on device")

    samples._handle = types.SimpleNamespace(write=handle.write, flush=full, close=handle.close)
    assert samples._write({"daemon_sampler": "lost"}) is False


def test_the_shim_names_the_directory_bound_at_root(tmp_path, monkeypatch):
    log = tmp_path / "invocations.jsonl"
    argv = ["bwrap", "--ro-bind", "/usr", "/usr", "--bind", "/cas/tmp/view-9xk/", "/"]
    argv += ["--dir", "buildstream/p/a.bst", "sh", "-c", "true"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setenv("BST_TRACE_INVOCATION_LOG", str(log))
    bwrap_shim.record_this_invocation(1, "a.bst", None, str(tmp_path), str(tmp_path))
    assert json.loads(log.read_text())["view"] == "view-9xk"
    assert bwrap_shim.staging_view(["--ro-bind", "/cas/tmp/w", "/", "--bind", "/x", "/y"]) == "w"
    assert bwrap_shim.staging_view(["--bind", "/x", "/y"]) is None


@pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH")
def test_a_capture_samples_the_daemons_under_its_own_command(tmp_path, monkeypatch):
    """The wiring in `run_traced_build` and the report: a script named `bst` stands where bst would."""
    script = tmp_path / "actor.py"
    script.write_text(ACTOR)
    monkeypatch.setenv("ACTORS", str(tmp_path))
    spec = actor("bst", serial=[actor(CASD, burn=0.3, life=0.9)], life=0)
    bst = tmp_path / "bst"
    words = [sys.executable, "-S", "-I", str(script), json.dumps(spec)]
    bst.write_text(f"#!/bin/sh\nexec {shlex.join(words)}\n")
    bst.chmod(0o755)
    cpu, raw = str(tmp_path / "cpu.jsonl"), str(tmp_path / "raw.log")

    assert tracer.run_traced_build(str(tmp_path), [str(bst), "build", "x.bst"], raw, cpu_samples_path=cpu) == 0
    report = tracer.load_and_summarize(raw, cpu_samples_path=cpu)

    block = report["cpu_time"]["sandbox_daemons"]
    assert block["available"] and near(block["casd_cpu_us"], 0.3, 0.1, 0.2), block
    assert "outside every element" in "\n".join(tracer._format_cpu_time(report["cpu_time"]))


def analyzed(tmp_path, native: dict) -> dict:
    (tmp_path / "plane2.json").write_text(json.dumps(native))
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "analyze", "tests/fixtures/macro_micro/run", "-f", "json",
         "--plane2", str(tmp_path / "plane2.json")],
        cwd=REPO, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(REPO)), timeout=120,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def test_analyze_carries_the_block_and_its_elements_go_on_the_join(tmp_path):
    native = json.loads((REPO / "tests/fixtures/macro_micro/plane2.json").read_text())
    element = sorted(native["cpu_time"]["per_element"])[0]
    found = rows((CASD, 1, 500_000, "", 250_000), (FUSE, 2, 900_000, "a", None))
    native["cpu_time"]["sandbox_daemons"] = sd.summary(found, [{"view": "a", "dir_tag": element}])
    report = analyzed(tmp_path, native)

    block = report["cpu_time"]["sandbox_daemons"]
    assert (block["cpu_us"], block["unread_us"]) == (1_400_000, 250_000) and "per_element" not in block
    assert "available" not in report["cpu_time"]
    assert [row["element"] for row in report["element_join"] if row.get("fuse_cpu_us") == 900_000] == [element]


def test_analyze_keeps_the_daemons_where_no_process_was_measured(tmp_path):
    """An all-static sysroot: the totals would be zeros, so they go and the block stays."""
    native = json.loads((REPO / "tests/fixtures/macro_micro/plane2.json").read_text())
    native["cpu_time"] = tracer.compute_cpu_time([{"element": "a.bst", "start_ts": 0.0, "end_ts": 1.0}])
    native["cpu_time"]["sandbox_daemons"] = sd.summary(rows((CASD, 1, 500_000, "", 0)))

    said = analyzed(tmp_path, native)["cpu_time"]
    assert set(said) == {"available", "note", "sandbox_daemons"} and said["available"] is False, said
    assert said["sandbox_daemons"]["cpu_us"] == 500_000


def test_an_export_has_a_policy_for_every_key_of_the_block():
    found = rows((CASD, 1, 500_000, "", 250_000), (FUSE, 2, 900_000, "a", None))
    measured = sd.summary(found, [{"view": "a", "dir_tag": "a.bst"}])
    documents = [{"cpu_time": {"sandbox_daemons": block}} for block in (measured, sd.summary(None))]
    assert measured["per_element"]
    assert disclosure.gaps("plane2.json", "plane2/v3", documents) == []


_SENTENCE = r"""
const { installDocument } = await import(process.env.BGA_DOM_SHIM);
installDocument();
const { SECTION_ANSWERS } = await import(process.env.BGA_REPO + "/bga/viewer/sections.js");
const { elementFactsFor } = await import(process.env.BGA_REPO + "/bga/viewer/element.js");
const { title } = await import(process.env.BGA_REPO + "/bga/viewer/format.js");
const read = new Set();
const ran = { total_cpu_us: 1e6, measured_processes: 2, unmeasured_processes: 0 };
const out = JSON.parse(process.env.BLOCKS).map(([block, unmeasured]) => {
  const value = { ...(unmeasured ? { available: false } : ran), sandbox_daemons: block ?? undefined };
  // What the lead reads off `value` is dropped from the pairs under it.
  return SECTION_ANSWERS.cpu_time(new Proxy(value, { get: (o, n) => (read.add(n), o[n]) }), { cpu_time: value });
});
const card = elementFactsFor({ critical_path_detail: [{ element_uid: "a.bst", duration_us: 1 }],
  element_join: [{ element: "a.bst", cpu_us: 9, fuse_cpu_us: 4 }] }, "a.bst");
const labels = ["casd_cpu_us", "fuse_cpu_us", "unattributed_fuse_cpu_us", "fuse_views"].map((key) => title(key));
process.stdout.write(JSON.stringify([out, card.rows.map((row) => [row.field, row.label, row.help ?? null]),
  labels, [...read]]));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_says_it_and_says_what_it_did_not_read():
    read = {"available": True, "cpu_us": 7_400_000, "fuse_cpu_us": 7_000_000, "unread_us": 100_000}
    blocks = [read, None, {"available": False, "reason": "no buildbox-casd was seen"}]
    blocks += [dict(read, fuse_cpu_us=None, unread_us=0), dict(read, unread_us=None), dict(read, cpu_us=None)]
    blocks += [dict(read, unread_us=0, read_faults=18)]
    asked = [[block, False] for block in blocks] + [[read, True]]
    env = dict(os.environ, BGA_REPO=str(REPO), BLOCKS=json.dumps(asked), BGA_DOM_SHIM=str(REPO / "tests/dom_shim.mjs"))
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _SENTENCE], capture_output=True, text=True, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr
    said, card, labels, read_off = json.loads(done.stdout)
    assert "sandbox_daemons" not in read_off, "the lead's read drops the block's own pairs from the section"
    who = "BuildStream's sandbox daemons (buildbox-fuse serves each sandbox's files, buildbox-casd the cache)"
    lead = "The build cost 1.0 s of CPU, read from 2 processes; none went unmeasured. "
    spent = f"{who} spent 7.4 s more, in no element's figure"
    missing = f"{who}: CPU not measured, "
    assert [line.removeprefix(lead) for line in said] == [
        f"{spent}, and up to 100 ms more was not read.",
        f"{missing}this report holds no reading of them.",
        f"{missing}no buildbox-casd was seen.",
        f"{spent}; no buildbox-fuse CPU was read.",
        f"{spent}; what else they spent is not known.",
        f"{missing}this report holds no reading of them; up to 100 ms of it went unread.",
        f"{spent}; some reads failed, so it may be more.",
        "No process's CPU was measured. "
        + f"{who} spent 7.4 s, in no element's figure, and up to 100 ms more was not read.",
    ]
    held = {field: (label, help_) for field, label, help_ in card}
    assert held["fuse_cpu_us"][0] == "buildbox-fuse CPU" and held["cpu_us"][1] is None
    assert "Not part of CPU burned" in held["fuse_cpu_us"][1] and "opens and writes" in held["fuse_cpu_us"][1]
    assert labels == [
        "buildbox-casd CPU", "buildbox-fuse CPU", "Unattributed buildbox-fuse CPU", "buildbox-fuse views"
    ]  # fmt: skip


STORM = "i=0; while [ $i -lt 30000 ]; do printf 'line %s\\n' $i; i=$((i+1)); done > out.txt"


def _write_project(root: pathlib.Path) -> None:
    """A sandbox of this host's `/bin/sh` and its libraries, and one element that writes a line at a time."""
    sysroot = root / "files" / "root"
    shell = os.path.realpath("/bin/sh")
    linked = subprocess.run(["ldd", shell], capture_output=True, text=True, check=True).stdout
    for word in [shell, *[w for w in linked.split() if w.startswith("/")]]:
        target = sysroot / ("bin/sh" if word == shell else word.lstrip("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(word, target)
    (root / "elements").mkdir()
    (root / "project.conf").write_text("name: sd\nmin-version: 2.0\nelement-path: elements\n")
    (root / "elements" / "base.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files/root\n")
    (root / "elements" / "storm.bst").write_text(
        f"kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands:\n  - |\n    {STORM}\n"
    )


@pytest.mark.bst
@pytest.mark.skipif(shutil.which("bst") is None, reason="bst not found on PATH")
@pytest.mark.skipif(shutil.which("bwrap") is None, reason="bwrap not on PATH")
def test_a_write_storm_is_charged_to_its_elements_fuse(tmp_path):
    from tests.unit._bst_env import isolated_bst_env

    project = tmp_path / "project"
    _write_project(project)
    report_path = tmp_path / "report.json"
    with tempfile.TemporaryDirectory(prefix="sd-") as cache:  # casd's socket path has a length limit
        env = isolated_bst_env(tmp_path / "home", XDG_CACHE_HOME=cache)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(REPO), env.get("PYTHONPATH")]))  # this tree's bga
        done = subprocess.run(
            [sys.executable, "-m", "bga.cli", "capture", "run", "--invocation-log", str(tmp_path / "inv.jsonl"),
             str(project), str(report_path), "--",
             "bst", "--no-interactive", "build", "storm.bst"],
            cwd=str(REPO), capture_output=True, text=True, env=env, timeout=600,
        )  # fmt: skip
    assert done.returncode == 0, done.stderr[-3000:]

    block = json.loads(report_path.read_text())["cpu_time"]["sandbox_daemons"]
    assert block["available"], block
    assert block["per_element"]["storm.bst"]["fuse_cpu_us"] >= sd.TICK_US, block
    assert block["cpu_us"] == (block["casd_cpu_us"] or 0) + block["fuse_cpu_us"], block  # casd may be under a tick
