"""UX-3005, UX-3006, UX-3007: what runs under a buildbox-fuse, a zombie parent, and a name changed in the last gap.

`Host` is a process table that moves between the sampler's own reads; the rest are real processes."""

import os
import random
import signal
import subprocess
import sys

import pytest

from tests.unit.test_the_sandbox_daemons_cpu_is_named import (
    CASD,
    FUSE,
    TICKS,
    actor,
    fuse,
    gone,
    near,
    sink,
    told_tree,
    trees,
    until,
)
from tools import sandbox_daemons as sd

__all__ = ["trees"]  # a fixture, used by name

STEP = sd.TICK_US
NAMES = (CASD, "buildbox-casd.r", FUSE, "buildbox-fuse.r", "sh", "bwrap")
BOX = "bwrap"


def under_fuse(way: str) -> dict:
    """`outer` is called buildbox-fuse and is not the daemon; `inner` is, by the name its wrapper gives it."""
    held = {"name": "inner", "burn": 0.4, "view": "v"}
    if way == "exec":
        return actor("buildbox-fuse.r", **held)
    inner = actor({"another name": "buildbox-fuse.r", "no name of fuse's": "daemon", "same name": FUSE}[way], **held)
    return fuse("outer", 0.1, "v", kids=[inner])


@pytest.mark.parametrize("last", ["alive", "gone"])
@pytest.mark.parametrize("way", ["another name", "no name of fuse's", "same name", "exec"])
def test_a_wrapped_fuse_is_in_its_views_figure_or_the_bound_once(trees, way, last):
    tree = trees(actor("bga", kids=[actor(CASD, name="casd", burn=0.05, kids=[under_fuse(way)])]))
    casd, inner = tree.burned("casd", "inner")
    outer = 0 if way == "exec" else tree.burned("outer")[0]
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    if last == "gone":
        tree.tell("release.inner")
        gone(tree.pid("inner"))
        daemons.tick()
    daemons.close()
    block = sd.summary(written, [{"view": "v", "dir_tag": "a.bst"}])
    named = outer if way == "no name of fuse's" else outer + inner
    assert near(block["per_element"]["a.bst"]["fuse_cpu_us"], named, 2 * TICKS), (written, named)
    assert near(block["cpu_us"] + block["unread_us"], casd + outer + inner, 3 * TICKS, 0.1), written


def test_what_a_fuse_reaped_is_said_once_though_its_read_fails(monkeypatch):
    """The fuse's own row says no unread, so its bound is one of casd's beside it, null after a failed read."""
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat(FUSE, 1, 10_000, 300_000)]}
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    daemons.close()
    block = sd.summary(written)
    assert (block["fuse_cpu_us"], block["unread_us"]) == (10_000, 300_000), written

    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    stats[3] = [None]
    daemons.close()
    block = sd.summary(written)
    assert (block["fuse_cpu_us"], block["unread_us"]) == (10_000, None), written


@pytest.mark.parametrize("parent", ["casd", "wrapper"])
def test_a_zombie_parent_is_credited_with_no_child_init_reaped(trees, parent):
    """`holder` starts the dead one and never waits for it, as bst leaves a casd it has not yet waited for."""
    dead = actor(CASD if parent == "casd" else "sh", name="dead", serial=[actor("cp", burn=0.3, life=0)])
    dead["kids"] = [fuse("fuse", 0.3)]
    spec = dead if parent == "casd" else actor(CASD, name="casd", kids=[dead])
    tree = trees(actor("bga", kids=[spec]))
    reaped = tree.read("dead.reaped")
    fused = tree.burned("fuse")[0]
    holder = tree.proc.pid if parent == "casd" else tree.pid("casd")
    written, write = sink()
    daemons = sd.Daemons(tree.proc.pid, write)
    daemons.tick()
    os.kill(holder, signal.SIGSTOP)
    os.kill(tree.pid("dead"), signal.SIGKILL)
    until(lambda: sd.stat(tree.pid("dead")).zombie, "it never died")
    daemons.tick()
    tree.tell("release.fuse")
    gone(tree.pid("fuse"))
    daemons.tick()
    daemons.close()
    block = sd.summary(written)
    assert near(block["fuse_cpu_us"], fused) and near(block["unread_us"], reaped, 2 * TICKS), written


@pytest.mark.parametrize("before", [FUSE, "sh", BOX])
def test_a_child_renamed_in_the_last_gap_has_its_own_children_followed(monkeypatch, before):
    """Before `UX-3007` a listed child was followed by the name it had when it was first listed."""
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat("sh", 1, 0, 0)]}
    stats[4] = [sd.Stat("cp", 1, 300_000, 0)]
    kids = {1: [2], 2: [3]}
    told_tree(monkeypatch, stats, kids)
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    stats[3] = [sd.Stat(before, 1, 0, 0)]
    daemons.tick()
    stats[3] = [sd.Stat("other", 1, 0, 0)]
    kids[3] = [4]
    daemons.close()
    assert sd.summary(written)["unread_us"] == 300_000, written


def test_a_wrapper_that_is_a_sandbox_by_now_has_no_child_followed(monkeypatch):
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat("sh", 1, 0, 0)]}
    stats[4] = [sd.Stat("cc1", 1, 300_000, 0)]
    kids = {1: [2], 2: [3]}
    told_tree(monkeypatch, stats, kids)
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    stats[3] = [sd.Stat(BOX, 1, 0, 0)]
    kids[3] = [4]
    daemons.close()
    assert sd.summary(written)["unread_us"] == 0, written


def test_a_parent_whose_leader_thread_left_still_reaps(tmp_path):
    """Its stat line reads `Z` while its other threads run; only with none left is it dead."""
    said = (
        "import ctypes, sys, threading, time\n"
        "threading.Thread(target=lambda: (time.sleep(0.3), print('up', flush=True), time.sleep(60))).start()\n"
        "ctypes.CDLL(None).pthread_exit(None)\n"
    )
    proc = subprocess.Popen([sys.executable, "-S", "-c", said], stdout=subprocess.PIPE)
    try:
        proc.stdout.readline()
        with open(f"/proc/{proc.pid}/stat") as handle:
            assert handle.read().rpartition(")")[2].split()[0] == "Z"
        assert not sd.stat(proc.pid).zombie
        proc.kill()
        until(lambda: sd.stat(proc.pid).zombie, "it never died")
    finally:
        proc.kill()
        proc.wait(10)
        proc.stdout.close()


def test_what_the_search_read_last_is_in_the_bound(monkeypatch):
    """casd is reaped between the search's read and the settle: that read still says what it had reaped."""
    casd = [sd.Stat(CASD, 1, 0, 0)] * 2 + [sd.Stat(CASD, 1, 0, 400_000), sd.GONE]
    told_tree(monkeypatch, {1: [sd.Stat("bga", 1, 0, 0)], 2: casd}, {1: [2]})
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    daemons.close()
    assert sd.summary(written)["unread_us"] == 400_000, written


@pytest.mark.parametrize("fails", ["the listing", "the child's stat"])
def test_a_child_that_could_not_be_listed_leaves_no_bound(monkeypatch, fails):
    """UX-3120: and the next whole tick gives it back."""
    stats = {1: [sd.Stat("bga", 1, 0, 0)], 2: [sd.Stat(CASD, 1, 0, 0)], 3: [sd.Stat("cp", 1, 500_000, 0)]}
    told_tree(monkeypatch, stats, {1: [2], 2: [3]})
    held, good = sd.children, stats[3]
    if fails == "the listing":
        monkeypatch.setattr(sd, "children", lambda pid: ([], 1) if pid == 2 else held(pid))
    else:
        stats[3] = [None]
    written, write = sink()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    assert daemons.live[(2, 1)]["unread"] is None
    daemons.close()
    assert sd.summary(written)["unread_us"] is None, written

    written.clear()
    daemons = sd.Daemons(1, write)
    daemons.tick()
    monkeypatch.setattr(sd, "children", held)
    stats[3] = good
    daemons.close()
    assert sd.summary(written)["unread_us"] == 500_000, written


class Host:
    """Pid 1 is init, 2 bga, 3 a casd bst never waits for. `chance` is how often an event falls before a read."""

    def __init__(self, seed: int, chance: float, names=NAMES, faulty=0.0):
        self.faulty = faulty  # how often a read fails, the last tick's included
        self.rng, self.chance, self.names = random.Random(seed), chance, names
        self.table: dict = {}  # pid: [comm, parent, own, reaped, zombie]
        self.reaper: dict = {}
        self.next = 1
        for comm, parent in (("init", 0), ("bga", 1), (CASD, 2)):
            self.spawn(comm, parent)

    def spawn(self, comm, parent):
        self.table[self.next] = [comm, parent, 0, 0, False]
        self.next += 1

    def reap(self, pid):
        _, parent, own, reaped, _ = self.table.pop(pid)
        self.reaper[pid] = parent
        self.table[parent][3] += own + reaped

    def event(self, patient=True):
        alive = [pid for pid, row in self.table.items() if pid > 2 and not row[4]]
        if not alive:
            return
        pid = self.rng.choice(alive)
        row, what = self.table[pid], self.rng.random()
        if what < 0.3 and len(self.table) < 14:
            self.spawn(self.rng.choice(self.names), pid)
        elif what < 0.6:
            row[2] += STEP * self.rng.randint(1, 30)
        elif what < 0.7 and pid > 3:
            row[0] = self.rng.choice(self.names)
        elif what < (0.8 if pid > 3 else 0.62):
            self.exit(pid, patient)
        else:
            for kid in [kid for kid, other in self.table.items() if other[1] == pid and other[4]]:
                self.reap(kid)

    def exit(self, pid, patient):
        self.table[pid][4] = True
        for kid in [kid for kid, other in self.table.items() if other[1] == pid]:
            self.table[kid][1] = 1
            if self.table[kid][4]:
                self.reap(kid)
        if self.table[pid][1] == 1 or not patient and pid > 3:
            self.reap(pid)

    def _noise(self):
        while self.rng.random() < self.chance:
            self.event()

    def stat(self, pid):
        self._noise()
        if pid not in self.table:
            return sd.GONE
        if self.rng.random() < self.faulty:
            return None
        comm, _, own, reaped, zombie = self.table[pid]
        return sd.Stat(comm, pid, own, reaped, zombie)

    def children(self, pid):
        self._noise()
        if self.rng.random() < self.faulty:
            return [], 1
        return [kid for kid, row in self.table.items() if row[1] == pid], 0

    def held(self, pid) -> bool:
        """Under the casd still, or reaped by one that is; not an orphan, nor what init reaped."""
        while pid > 3:
            pid = self.table[pid][1] if pid in self.table else self.reaper[pid]
        return pid == 3

    def boxed(self, pid) -> bool:
        while pid > 3:
            if self.table[pid][0].startswith(sd.SANDBOX):
                return True
            pid = self.table[pid][1]
        return False

    def spent(self) -> int:
        """All a process outside a sandbox used and reaped, over those the casd still holds."""
        return sum(row[2] + row[3] for pid, row in self.table.items() if self.held(pid) and not self.boxed(pid))


def said(host, monkeypatch, between=False, ticks=25):
    """What the rows account for; None where one says it does not know."""
    monkeypatch.setattr(sd, "stat", host.stat)
    monkeypatch.setattr(sd, "children", host.children)
    monkeypatch.setattr(sd, "view_of", lambda pid: "v")
    written, write = sink()
    daemons = sd.Daemons(2, write)
    for _ in range(ticks):
        if between:
            host.event(patient=False)
        daemons.find_at = 0.0
        daemons.tick()
    host.chance = 0.0
    daemons.close()
    held = [row for row in written if "daemon_pid" in row and host.held(row["daemon_pid"])]
    if any(row["daemon"] == CASD and row["unread_us"] is None for row in written if "daemon_pid" in row):
        return None
    return sum(row["cpu_us"] + (row["unread_us"] or 0) for row in held)


@pytest.mark.parametrize("block", range(4))
def test_whatever_order_things_leave_in_the_bound_is_never_too_small(monkeypatch, block):
    for seed in range(block * 500, block * 500 + 500):
        host = Host(seed, 0.15)
        read = said(host, monkeypatch)
        assert read >= host.spent(), (seed, read, host.spent())


def test_a_read_that_fails_makes_the_bound_unknown_never_too_small(monkeypatch):
    known = 0
    for seed in range(600):
        host = Host(seed, 0.1, faulty=0.01)
        read = said(host, monkeypatch)
        known += read is not None
        assert read is None or read >= host.spent(), (seed, read, host.spent())
    assert known >= 100, "nearly every run said nothing"


def test_with_one_event_a_tick_it_is_exact(monkeypatch):
    """No sandbox, whose own CPU is not the daemons', and every child is waited for at once."""
    for seed in range(400):
        host = Host(seed, 0.0, tuple(name for name in NAMES if name != BOX))
        read = said(host, monkeypatch, between=True, ticks=60)
        assert read == host.spent(), (seed, read, host.spent())
