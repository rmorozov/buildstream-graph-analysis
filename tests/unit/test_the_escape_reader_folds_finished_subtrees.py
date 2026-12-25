"""UX-1565: the escape reader sweeps each sandbox's events in time order into live counters and releases a dead
subtree, so its memory follows live processes.

A twin `Fold` feeds every head to the reader's `Fold` and to `tests/pool_escapes_frozen.py` (the in-memory classifier
at `6ff6dabb3`, its negative-gap bug fixed) and asserts one answer. With no slack, on every synthetic pool-escape
fixture and on seeded random trees (drivers, relays, foreign and unresolved auths, execs before or after children,
reused pids, orphans, late STARTs, unended processes) in log and every-START-first order; with `SLACK`, on a real
capture, a stale-pid END's late child, and lines logged up to 0.9 s late. Memory: the reader over N finished
children under one auth (beside a live make, or a child that never ENDs), in a subprocess; its peak allocated blocks
at 200,000 stay under a bound and move under 2x for 10x the children. 40,000 tools beside an unended child: < 1 s.
"""

import itertools
import json
import os
import random
import subprocess
import sys
import time

import pytest

from tests import pool_escapes_frozen as frozen
from tests.unit import test_a_make_with_its_own_width_is_named_a_pool_escape as escape_tests
from tests.unit import test_a_relayed_make_is_no_escape_whatever_its_argv_holds as relay_tests
from tests.unit import test_a_samu_under_an_inherited_auth_is_an_escape_of_its_own as samu_tests
from tests.unit import test_width_used_reads_drivers_by_name_and_work_beside_them as width_tests
from tools.native_trace import pool_escapes

pytestmark = pytest.mark.timeout(300)
STREAMING = pool_escapes.Fold
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _norm(escapes):
    out = {}
    for element, rows in escapes.items():
        rows = [{k: v for k, v in row.items() if k not in ("longest_job_us", "saving_bound_us")} for row in rows]
        out[element] = sorted(rows, key=lambda row: (row["pid"], json.dumps(row, sort_keys=True)))
    return out


def _longest(fold):
    """`[(element, pid, longest leaf us)]`: UX-1566's `_longest_leaf_us` over the frozen classifier's escapes."""
    out = []
    for procs in fold._sandboxes.values():
        subpools = {**fold.subpools, **frozen._relayed(procs)}
        for minter, _reason in frozen._minters(procs, subpools).values():
            low, high = minter["start"], minter["end"] if minter["end"] is not None else float("inf")
            under = frozen._subtree(minter)
            spans = [
                min(p["end"], high) - max(p["start"], low) for p in under if not p["children"] and p["end"] is not None
            ]
            out.append((minter["element"], minter["pid"], round(max(0, *spans) * 1e6) if spans else None))
    return sorted(out, key=repr)


def _gaps(start, end, driven: list):
    """Frozen's `_gaps`, its one bug fixed: a driver starting after the process's END (an orphan) opened a gap from
    the last cover to that END, a negative span that lowered the peak (`UX-1565`'s Outcome)."""
    gaps, at = [], start
    for lo, hi in driven:
        if lo > at and at < end:
            gaps.append((at, min(lo, end)))
        at = max(at, hi)
    if at < end:
        gaps.append((at, end))
    return gaps, [(max(lo, start), min(hi, end)) for lo, hi in driven if max(lo, start) < min(hi, end)]


_FROZEN_MINTERS = frozen._minters


def _minters(procs, subpools=None):
    """UX-2062: frozen's minters plus a make with no auth word under the root's that sets its own width."""
    minted = _FROZEN_MINTERS(procs, subpools)
    for proc in procs:
        unauthed = proc["root"]["word"] is not None and proc["word"] is None and id(proc) not in minted
        if unauthed and frozen.is_make(proc["cmd"], proc["framing"]) and frozen.width(proc["cmd"], proc["framing"]):
            minted[id(proc)] = (proc, frozen.OWN_POOL)
    return minted


@pytest.fixture(autouse=True)
def _frozen_without_negative_gaps(monkeypatch):
    monkeypatch.setattr(frozen, "_gaps", _gaps)
    monkeypatch.setattr(frozen, "_minters", _minters)


class Twin:
    """The streaming `Fold` and the frozen one, fed the same heads; `escapes` asserts they agree."""

    calls = 0

    def __init__(self, bindings=None, slack=None, ceiling=None, gate=None):
        """UX-1856: frozen reads every bound pool as global, which agrees where no pool id recurs. UX-1859: the
        ceiling and the gate's state are the streaming fold's alone."""
        self.ceiling = ceiling
        flat = {pool: w for keys in (bindings or {}).values() for rows in keys.values() for _t, pool, w, _ in rows}
        self.new, self.old = STREAMING(bindings, slack), frozen.Fold(flat)

    @property
    def authed(self):
        return self.new.authed

    def notes(self):
        return self.new.notes()

    def start(self, sandbox, head, inv=None):
        self.new.start(sandbox, head, inv=inv)
        self.old.start(sandbox, head)

    def end(self, sandbox, pid, ts, cpu_us):
        self.new.end(sandbox, pid, ts, cpu_us)
        self.old.end(sandbox, pid, ts, cpu_us)

    def escapes(self):
        Twin.calls += 1
        new, old = self.new.escapes(), self.old.escapes()
        assert _norm(new) == _norm(old)
        longest = sorted(((e, r["pid"], r["longest_job_us"]) for e, rows in new.items() for r in rows), key=repr)
        assert longest == _longest(self.old)
        for row in (row for rows in new.values() for row in rows):  # frozen's bound predates UX-1566's formula
            want = pool_escapes.gain_bound(
                row["descendant_cpu_us"], row["wall_us"], row["width_used"], longest_us=row["longest_job_us"]
            )
            assert row["saving_bound_us"] == want[1], row
        return new


#: UX-1859: the rules the frozen classifier predates (a relay's width, a sandbox's sum), so no twin answer to compare.
BEYOND_FROZEN = {
    "test_a_make_on_a_relay_whose_job_slots_pass_the_relays_width_is_named",
    "test_ux_1843s_tree_is_named_at_sandbox_scope_with_its_makes_as_candidates",
    "test_a_sandbox_row_counts_only_the_slots_no_named_make_accounts_for",
    "test_two_sibling_makes_past_the_ceiling_say_only_what_is_measured",
    "test_a_make_fed_by_two_pools_is_over_only_the_widest",
    "test_a_slot_named_inside_another_named_subtree_is_subtracted_once",
    "test_a_relay_makes_own_jobs_are_not_its_subtrees",
    "test_a_make_named_for_a_foreign_child_accounts_its_whole_subtree",
    "test_a_make_named_for_its_argv_width_accounts_its_whole_subtree",
    "test_a_cut_argv_reports_no_bare_j",
    "test_a_reused_pid_is_another_make_and_the_residue_list_is_bounded",
    "test_the_preflight_reads_a_j1_beside_an_append_from_its_text",
}


def _fixtures():
    """Every synthetic pool-escape test: a module's test function that takes no fixture."""
    out = []
    for module in (escape_tests, relay_tests, samu_tests, width_tests):
        for name in sorted(vars(module)):
            test = getattr(module, name)
            beyond = name in BEYOND_FROZEN and module is escape_tests
            if name.startswith("test_") and callable(test) and test.__code__.co_argcount == 0 and not beyond:
                out.append(pytest.param(test, id=f"{module.__name__.rsplit('_', 1)[-1]}.{name}"))
    marks = {"argv": ["samu -C b", None], "driver": ["/w/ninja-build -C nj"]}
    for module in (samu_tests, width_tests):
        for name in sorted(vars(module)):
            test = getattr(module, name)
            if name.startswith("test_") and callable(test) and test.__code__.co_argcount in (1, 2):
                args = test.__code__.co_varnames[: test.__code__.co_argcount]
                if all(arg in ("cmd", "found", "driver") for arg in args):
                    values = marks["driver"] if args == ("driver",) else marks["argv"]
                    out.append(pytest.param(lambda t=test, v=values: t(*v), id=f"{name}[{values[0]}]"))
    return out


@pytest.mark.parametrize("test", _fixtures())
def test_every_synthetic_fixture_reads_as_the_in_memory_classifier(monkeypatch, test):
    monkeypatch.setattr(pool_escapes, "Fold", Twin)
    before = Twin.calls
    test()
    assert Twin.calls > before, "the fixture never asked for its escapes"


def test_a_real_capture_reads_as_the_in_memory_classifier(monkeypatch, tmp_path):
    """make 4.4.1 under the hook: the four makes' `-j8`, Makefile `-j4`, bare `-j`, re-export and no-auth cases."""
    monkeypatch.setattr(pool_escapes, "Fold", Twin)
    escape_tests.test_make_4_4_names_width_8_unknown_and_unlimited_and_nothing_else(tmp_path, "fifo")


CMDS = [
    ("make", 4),
    ("make -j4", 2),
    ("gmake -j", 1),
    ("ninja", 1),
    ("/usr/bin/ninja-build -j3", 1),
    ("samu", 2),
    ("/nix/samurai -j 2", 1),
    ("/bin/sh -c x", 8),
    ("cc", 8),
    ("ld.lld", 3),
    ("/bin/sh /.bga/wrappers/make -j4", 1),
]
WORDS, CHOICES = [c for c, _ in CMDS], [w for _, w in CMDS]


def _random_heads(rng, order, late=0.05, exec_late=False, ledger=None):
    """`[("S", sandbox, head) | ("E", sandbox, pid, ts, cpu)]` for two sandboxes of seeded random trees; each head's
    `start=` a process's own number. UX-1856: `ledger` collects an `acquire` row binding each pool only one process's
    subtree carries (a wrapper relay's, a re-exec's `fifo:/x`) to that process's parent."""
    events, relay_ident, numbers = [], [300], itertools.count(1)
    for sandbox in ("a", "b"):
        pids, ended, latest = iter(range(100, 10_000)), [], {}
        root_auth = rng.choice(["5,5@9:100", "5,5@9:100", "fifo:/p@9:100", "5,5", None])

        def bind(pool, ppid, parent, sandbox=sandbox):
            if ledger is not None and parent is not None:
                row = {"event": "acquire", "pid": ppid, "start": parent, "inv": sandbox, "subpool": pool, "width": 4}
                ledger.append(row)

        def node(
            ppid,
            start,
            stop,
            auth,
            depth,
            parent_cmd,
            parent=None,
            sandbox=sandbox,
            pids=pids,
            ended=ended,
            latest=latest,
        ):
            reuse = [pid for pid, end, was in ended if latest[pid] < start and was != ppid]  # same ppid: an exec
            if order != "log":
                reuse = []  # a reused pid's END fed after its successor's START binds to the successor: END < START
            pid = rng.choice(reuse) if reuse and rng.random() < 0.05 else next(pids)
            cmd = rng.choices(WORDS, CHOICES)[0] if depth else "sh -c make"
            me = next(numbers)
            if "wrappers/make" in parent_cmd:
                relay_ident[0] += 1
                auth = f"6,7@9:{relay_ident[0]}"
                bind(f"9:{relay_ident[0]}", ppid, parent)
            elif depth and rng.random() < 0.25:
                auth = rng.choice([f"fifo:/g{depth}@9:{depth}", "3,4", "5,5", "-2,-2", None, f"fifo:/h@9:{7 + depth}"])
            end = None if rng.random() < 0.06 else stop
            latest[pid] = float("inf") if end is None else end  # its last life: never two at once under one pid
            cpu = None if rng.random() < 0.1 else rng.randrange(1, 10**9)
            head = ("e.bst" if depth % 3 else "f.bst", pid, ppid, start, cmd, auth, None, me)
            events.append((start, 0, "S", sandbox, head))
            if rng.random() < 0.1:  # an exec: before any child, or (`exec_late`, its auth kept) anywhere in its life
                cmd = rng.choices(WORDS, CHOICES)[0]
                if not exec_late and rng.random() < 0.3:
                    auth = rng.choice([auth, f"fifo:/x@9:{1000 + pid}", None])
                    if auth == f"fifo:/x@9:{1000 + pid}":
                        bind(f"9:{1000 + pid}", ppid, parent)
                at = rng.uniform(start, end if end is not None else stop) if exec_late else start + 1e-6
                events.append((at, 0, "S", sandbox, ("e.bst", pid, ppid, at, cmd, auth, None, me)))
            at = start + 2e-6
            for _ in range(rng.choice([0, 0, 1, 2, 3, 4]) if depth < 6 else 0):
                if stop - at < 1e-3:
                    break
                begin = rng.uniform(at, stop)
                finish = rng.uniform(begin, stop if rng.random() < 0.9 else stop + 5.0)
                if rng.random() < late:  # START logged after its parent's END
                    begin, finish = stop + 1e-4, stop + 2.0
                node(pid, begin, finish, auth, depth + 1, cmd, me)
                at = begin if rng.random() < 0.5 else min(finish, stop)
            if end is not None:
                events.append((end, 1, "E", sandbox, (pid, end, cpu)))
                ended.append((pid, end, ppid))

        node(1, 0.0, 100.0, root_auth, 0, "")
    if order == "log":
        events.sort(key=lambda e: (e[0], e[1]))
    else:  # every START in ts order, then the ENDs as the fixtures list them
        starts = sorted((e for e in events if e[2] == "S"), key=lambda e: e[0])
        ends = [e for e in events if e[2] == "E"]
        rng.shuffle(ends)
        events = starts + ends
    return events


@pytest.mark.parametrize("exec_late", [False, True], ids=["exec first", "exec after children"])
@pytest.mark.parametrize("order", ["log", "starts first"])
def test_random_trees_read_as_the_in_memory_classifier(order, exec_late):
    """With no slack every event is swept at `escapes`, the whole log known: the counters are frozen's spans."""
    named = bound = 0
    for seed in range(150):
        rng, ledger = random.Random(seed), ([] if seed % 5 else None)
        events = _random_heads(rng, order, exec_late=exec_late, ledger=ledger)
        twin = Twin(pool_escapes.relay_bindings(ledger))
        bound += len(ledger or ())
        for _ts, _rank, kind, sandbox, payload in events:
            twin.start(sandbox, payload, inv=sandbox) if kind == "S" else twin.end(sandbox, *payload)
        named += sum(len(rows) for rows in twin.escapes().values())
    assert named > 150, f"only {named} escapes over 150 trees: the generator names too few to compare"
    assert bound > 100, f"only {bound} bound pools over 120 trees"


READER = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
from tools import bst_native_build_tracer as tracer
n, log, shape = int(sys.argv[2]), sys.argv[3], sys.argv[4]
head = "element=e.bst inv=i"
with open(log, "w") as out:
    out.write(f"START pid=2 ppid=1 ts=1.0 {head} jsauth=5,5@9:100 argv=whole cmd=sh -c make\n")
    under = 3 if shape == "live make" else 2
    if shape in ("live make", "pinned"):
        cmd = "make" if shape == "live make" else "sh -c a;b"  # a live make; a dash shell, which ENDs never
        out.write(f"START pid=3 ppid=2 ts=1.5 {head} jsauth=5,5@9:100 argv=whole cmd={cmd}\n")
    for i in range(n):
        pid, ts, where = 1000 + i % 30000, 2.0 + i * 1e-3, head
        if shape == "parents":  # a shell, each its own pid, that ran one cc: a released parent, a ghost
            pid = 40000 + i
            out.write(f"START pid={pid} ppid=2 ts={ts:.6f} {head} jsauth=5,5@9:100 argv=whole cmd=sh -c cc\n")
            out.write(f"END pid={pid} ppid=2 ts={ts + 9e-4:.6f} {head} utime=0 stime=0 argv=whole cmd=sh\n")
            under, pid = pid, pid + 1
        if shape == "sandboxes":  # an invocation of its own: a sandbox read to its end
            where = f"element=e.bst inv=i{i}"
            out.write(f"START pid=2 ppid=1 ts={ts:.6f} {where} jsauth=5,5@9:100 argv=whole cmd=sh -c cc\n")
            out.write(f"END pid=2 ppid=1 ts={ts + 9e-4:.6f} {where} utime=0 stime=0 argv=whole cmd=sh\n")
        out.write(f"START pid={pid} ppid={under} ts={ts:.6f} {where} jsauth=5,5@9:100 argv=whole cmd=cc -c f{i}.c\n")
        out.write(f"END pid={pid} ppid={under} ts={ts + 5e-4:.6f} {where} utime=0.0004 stime=0.0001 argv=whole cmd=cc\n")
    if shape == "live make":
        out.write(f"END pid=3 ppid=2 ts={3.0 + n * 1e-3:.6f} {head} utime=0.1 stime=0.1 argv=whole cmd=make\n")
peak, end = [0, 0], tracer.pool_escapes.Fold.end


def sampled(fold, *args):
    end(fold, *args)
    peak[1] += 1
    if peak[1] % 1000 == 0:  # every 1,000th END: the blocks Python holds then
        peak[0] = max(peak[0], sys.getallocatedblocks())


tracer.pool_escapes.Fold.end = sampled
tracer.read_jobserver_escapes(os.devnull)
before = sys.getallocatedblocks()
found = tracer.read_jobserver_escapes(log)
print(peak[0] - before, found)
"""
#: Peak blocks Python holds (`sys.getallocatedblocks`) over the read: 22,133 measured with leaves (the slack's 1,000
#: processes in flight), 66,794 with parents (2,000, and 4,096 ghosts); one int per finished child, 220,133.
MEMORY_BOUND = 100_000


def _growth_blocks(tmp_path, children, shape):
    done = subprocess.run(
        [sys.executable, "-c", READER, REPO, str(children), str(tmp_path / f"{children}.log"), shape],
        capture_output=True,
        text=True,
        check=True,
        timeout=280,
    )
    growth, found = done.stdout.split(" ", 1)
    assert found.strip() == "{}", found
    return int(growth)


@pytest.mark.parametrize("shape", ["flat", "live make", "pinned", "parents", "sandboxes"])
def test_the_readers_memory_follows_live_processes_not_finished_ones(tmp_path, shape):
    """Codex on #365: 200,000 finished children under one inherited auth added 208,140 KiB of peak RSS; a live make
    between them and the root (`live make`), or one sibling that never ENDs (`pinned`), held 803,308 blocks at
    `bf8343552`; a shell per child (`parents`) kept 198,999 ghosts, a sandbox per child (`sandboxes`) every
    sandbox, at `953e2d438`. Peak RSS moved too little to see one int a child: Python reuses its imports' arenas."""
    small, large = _growth_blocks(tmp_path, 20_000, shape), _growth_blocks(tmp_path, 200_000, shape)
    assert large < MEMORY_BOUND, f"{large} blocks at 200,000 children"
    assert large < 2 * max(small, MEMORY_BOUND // 4), f"{small} blocks at 20,000, {large} at 200,000"


def _pinned_samu(tools, pin):
    """A samu escape whose recipe shell runs `tools` in sequence, beside one early child that never ENDs."""
    auth, heads = "5,5@9:100", []
    heads += [("e", 2, 1, 0.0, "sh -c samu", auth), ("e", 3, 2, 0.1, "samu -C b", auth)]
    heads += [("e", 4, 3, 0.2, "sh -c loop", auth)] + ([("e", 5, 4, 0.3, "sh -c a;b", auth)] if pin else [])
    events = [("S", head) for head in heads]
    for i in range(tools):
        pid, ts = 1000 + i, 1.0 + i * 1e-3
        events += [("S", ("e", pid, 4, ts, "cc", auth)), ("E", (pid, ts + 5e-4, 500))]
    events += [("E", (pid, 1.0 + tools * 1e-3 + k, 1)) for k, pid in enumerate((4, 3, 2))]
    return events


def _feed(fold, events, sandbox="i"):
    for kind, payload in events:
        fold.start(sandbox, payload) if kind == "S" else fold.end(sandbox, *payload)
    return fold.escapes()


def test_tools_beside_a_child_that_never_ends_read_in_linear_time():
    """Verifier, round 189: 40,000 tools beside one unended child took 59.4 s (each fold rebuilt the list); 0.77 s
    now, 0.19 s for 10,000. The bound is 10 s of CPU (bst-tests read 2.42) and 8x for 4x the tools (quadratic: 16x)."""
    elapsed = {}
    for tools in (10_000, 40_000):
        began = time.process_time()  # CPU: a loaded runner read 2.17 s of wall here (UX-1670)
        rows = _feed(pool_escapes.Fold(slack=pool_escapes.SLACK), _pinned_samu(tools, pin=True))
        elapsed[tools] = time.process_time() - began
    want = _feed(frozen.Fold(), _pinned_samu(2_000, pin=True))
    assert [row["width_used"] for row in rows["e"]] == [row["width_used"] for row in want["e"]] == [1]
    assert elapsed[40_000] < 10.0 and elapsed[40_000] < 8 * elapsed[10_000], elapsed


def _stale_pid_end():
    """A bash recipe of `make -j8` whose forked subshell wrote `END pid=<bash>` (UX-1620) at once; bash runs on,
    300 other recipes finish, then bash runs `make -C sub -j4` under its own pipe."""
    main, sub = "fifo:/p@9:200", "fifo:/q@9:300"
    events = [
        ("S", ("e.bst", 2, 1, 0.0, "sh -c make", "5,5@9:100")),
        ("S", ("e.bst", 3, 2, 0.1, "make -j8", "5,5@9:100")),
    ]
    events += [("S", ("e.bst", 10, 3, 1.0, "bash -c echo x | cat; make -C sub -j4", main)), ("E", (10, 1.001, 300))]
    events += [("S", ("e.bst", 11, 10, 1.002, "cat", main)), ("E", (11, 1.003, 100))]
    pid, ts = 1000, 1.1
    for _ in range(300):
        events += [
            ("S", ("e.bst", pid, 3, ts, "sh -c cc", main)),
            ("S", ("e.bst", pid + 1, pid, ts + 1e-4, "cc", main)),
        ]
        events += [("E", (pid + 1, ts + 0.01, 5000)), ("E", (pid, ts + 0.011, 100))]
        pid, ts = pid + 2, ts + 0.012
    events += [("S", ("e.bst", 12, 10, 6.0, "make -C sub -j4", main))]
    events += [("S", ("e.bst", 20 + k, 12, 6.1, "cc -c s.c", sub)) for k in range(4)]
    events += [("E", (20 + k, 9.0, 3_000_000)) for k in range(4)]
    return events + [("E", (pid, 9.1 + k / 10, 1000)) for k, pid in enumerate((12, 10, 3, 2))]


def test_a_child_of_a_released_process_finds_its_ghost():
    """Verifier, round 189: bash, released after its stale END, made its late sub-make a root: a false escape, and
    the enclosing escape lost 5 descendants and 12 s of CPU."""
    twin = Twin(slack=pool_escapes.SLACK)
    rows = _feed(twin, _stale_pid_end())
    assert [(row["pid"], row["descendants"]) for row in rows["e.bst"]] == [(3, 607)], rows


def test_an_exec_of_a_released_process_is_its_ghosts_exec():
    """Codex, PR 371: a shell with no END, released when its tool ENDed a slack before, then exec'd: it was counted
    twice (4 descendants) and its CPU unmeasured, the row's CPU None."""
    main = "fifo:/p@9:200"
    events = [("S", ("e", 2, 1, 0.0, "sh -c make", "5,5@9:100")), ("S", ("e", 3, 2, 0.1, "make -j8", "5,5@9:100"))]
    events += [("S", ("e", 10, 3, 1.0, "sh -c tool a; exec tool c", main)), ("S", ("e", 11, 10, 1.01, "tool a", main))]
    events += [("E", (11, 1.1, 100)), ("S", ("e", 12, 3, 2.5, "tool b", main))]  # tool b's START sweeps the shell
    events += [("S", ("e", 10, 3, 3.5, "tool c", main)), ("E", (10, 4.0, 150)), ("E", (12, 5.0, 100))]
    rows = _feed(Twin(slack=pool_escapes.SLACK), events + [("E", (3, 6.0, 1)), ("E", (2, 6.1, 1))])
    assert [(row["pid"], row["descendants"], row["descendant_cpu_us"]) for row in rows["e"]] == [(3, 3, 350)], rows


def _late_logged(late):
    """A samu escape with 5,000 sequential jobs and one more, X, beside them at 1.0-1.1 s (the one overlap, 2 at
    once), X's START and END logged `late` seconds after later-stamped lines."""
    auth = "5,5@9:100"
    events = [("S", ("e", 2, 1, 0.0, "sh -c samu", auth)), ("S", ("e", 3, 2, 0.1, "samu -C b", auth))]
    timed = []
    for i in range(5000):
        pid, start = 1000 + i, 0.5 + i * 1e-3
        timed += [(start, ("S", ("e", pid, 3, start, "cc", auth))), (start + 3e-4, ("E", (pid, start + 3e-4, 100)))]
    timed.sort(key=lambda item: item[0])
    at = 1 + next(k for k, (ts, event) in enumerate(timed) if ts >= 1.1 + late and event[0] == "S")  # after a START
    timed[at:at] = [(None, ("S", ("e", 9, 3, 1.0, "cc", auth))), (None, ("E", (9, 1.1, 100)))]
    return events + [event for _ts, event in timed] + [("E", (3, 6.0, 1)), ("E", (2, 6.1, 1))]


@pytest.mark.parametrize("late", [0.0, 0.5, 0.9])
def test_a_line_logged_within_the_slack_is_swept_in_its_order(late):
    rows = _feed(Twin(slack=pool_escapes.SLACK), _late_logged(late))
    assert [row["width_used"] for row in rows["e"]] == [2], rows


def test_gain_bound_takes_the_longest_job_by_keyword():
    assert pool_escapes.gain_bound(4_000_000, 2_000_000, 2, idle=1, longest_us=1_500_000) == (2.0, 500_000)
    assert pool_escapes.gain_bound(4_000_000, 2_000_000, 2, longest_us=None) == (2.0, None)
    with pytest.raises(TypeError):
        pool_escapes.gain_bound(4_000_000, 2_000_000, 2, 1_500_000)


@pytest.mark.parametrize(
    ("orphan", "longest"), [(None, 3_000_000), ((7.0, 30.0), 12_000_000), ((25.0, 30.0), 3_000_000)]
)
def test_the_longest_job_is_the_longest_leaf_inside_the_escapes_life(orphan, longest):
    """A 9 s job (an unnamed pool client, as cargo is) running 2 s and 3 s leaves: 3 s, not 9 s; an orphan leaf
    outliving the make counts to its END at 19 s, one wholly after it 0."""
    fold = pool_escapes.Fold()
    rows = [(2, 1, 0.0, 40.0, "sh -c make", "5,5@9:100"), (3, 2, 0.1, 19.0, "make", "5,5@9:100")]
    rows += [(4, 3, 1.0, 10.0, "cargo build", "fifo:/g@9:7"), (5, 4, 2.0, 4.0, "rustc a", "fifo:/g@9:7")]
    rows += [(6, 4, 5.0, 8.0, "rustc b", "fifo:/g@9:7")]
    rows += [(7, 4, *orphan, "rustc c", "fifo:/g@9:7")] if orphan else []
    for pid, ppid, start, _end, cmd, auth in rows:
        fold.start("inv", ("e.bst", pid, ppid, start, cmd, auth))
    for pid, _ppid, _start, end, _cmd, _auth in rows:
        fold.end("inv", pid, end, 1000)
    [row] = fold.escapes()["e.bst"]
    assert (row["pid"], row["longest_job_us"]) == (3, longest), row


def _undecided(case):
    """Four processes at once that run 5 s, past the slack, their END the first line that decides them: samu's jobs
    (`jobs`), cargo's rustc leaves (`leaves`), or samu's dash recipe shells, which never END, each running a cc."""
    auth, own = "5,5@9:100", "fifo:/g@9:7"
    escape = "cargo build" if case == "leaves" else "samu"
    events = [("S", ("e", 2, 1, 0.0, "sh -c make", auth)), ("S", ("e", 3, 2, 0.1, escape, auth))]
    for k in range(8):
        start = 1.0 + (k // 4) * 6.0 + k % 4 * 0.1
        if case == "dash":
            events += [
                ("S", ("e", 10 + k, 3, start, "sh -c cc", auth)),
                ("S", ("e", 20 + k, 10 + k, start, "cc", auth)),
            ]
            events += [("E", (20 + k, start + 5.0, 1000))]
        else:
            events += [
                ("S", ("e", 10 + k, 3, start, "rustc" if case == "leaves" else "cc", own if case == "leaves" else auth))
            ]
            events += [("E", (10 + k, start + 5.0, 1000))]
    events.sort(key=lambda event: event[1][3] if event[0] == "S" else event[1][1])
    return events + [("E", (3, 20.0, 1)), ("E", (2, 21.0, 1))]


@pytest.mark.parametrize("case", ["jobs", "leaves", "dash"])
def test_a_process_running_past_the_slack_counts_from_its_start(case):
    rows = _feed(Twin(slack=pool_escapes.SLACK), _undecided(case))
    assert [row["width_used"] for row in rows["e"]] == [4], rows


def test_an_exec_into_a_driver_past_the_slack_makes_its_children_jobs():
    """`sh -c 'tool a & sleep 2; exec make'` under samu, its START swept before its exec is logged: tool a, the
    make's two tools and tool b run at once, 4."""
    auth = "5,5@9:100"
    events = [("S", ("e", 2, 1, 0.0, "sh -c samu", auth)), ("S", ("e", 3, 2, 0.1, "samu -C b", auth))]
    events += [
        ("S", ("e", 10, 3, 1.0, "sh -c tool a & sleep 2; exec make", auth)),
        ("S", ("e", 11, 10, 1.01, "tool a", auth)),
    ]
    events += [("S", ("e", 20, 3, 1.0, "tool b", auth)), ("S", ("e", 14, 3, 2.5, "tool c", auth)), ("E", (14, 2.6, 1))]
    events += [("S", ("e", 10, 3, 3.0, "make -C sub", auth))]  # the exec, swept after its START
    events += [("S", ("e", 12, 10, 3.1, "tool x", auth)), ("S", ("e", 13, 10, 3.1, "tool y", auth))]
    events += [("E", (pid, 5.0, 1000)) for pid in (11, 12, 13, 20)]
    events += [("E", (10, 5.1, 1000)), ("E", (3, 5.2, 1000)), ("E", (2, 5.3, 1000))]
    rows = _feed(Twin(slack=pool_escapes.SLACK), events)
    assert [row["width_used"] for row in rows["e"]] == [4], rows


def test_a_leaf_logged_before_its_escapes_end_is_still_clipped_to_it():
    """A leaf ENDing 0.5 s past its make, its END logged first (within `SLACK`): its span stops at the make's END."""
    fold = pool_escapes.Fold(slack=pool_escapes.SLACK)
    fold.start("inv", ("e.bst", 2, 1, 0.0, "sh -c make", "5,5@9:100"))
    fold.start("inv", ("e.bst", 3, 2, 0.1, "make", "5,5@9:100"))
    for i in range(4):
        fold.start("inv", ("e.bst", 10 + i, 3, 1.0 + i, "cc", "fifo:/g@9:7"))
        fold.end("inv", 10 + i, 1.5 + i, 1000)
    fold.start("inv", ("e.bst", 20, 3, 4.0, "ld", "fifo:/g@9:7"))
    fold.end("inv", 20, 10.5, 1000)
    fold.end("inv", 3, 10.0, 1000)
    fold.end("inv", 2, 11.0, 1000)
    [row] = fold.escapes()["e.bst"]
    assert row["longest_job_us"] == 6_000_000, row
