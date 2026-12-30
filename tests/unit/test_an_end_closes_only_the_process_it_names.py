"""UX-1864: an END closes only the START of the process it names - one `start=`, field 22 of /proc/<pid>/stat.

holds: the hook writes its own start on both heads, `bga-token` its zombie child's before the reap; a START whose
start differs from the open chain's splits it, an equal one never splits on ppid; `_closes` decides every END.
The seeded walk kills reapers between a child's exit and its reap END, drops lines (ENOSPC), reuses pids under
reused reaper pids and adds UX-1861's self END (reparented or killed) and UX-1860's exec after a hook END; every
START lands in one record, a closer END is used at most once and no status reaches the spine's outcomes block. UX-4321's
reading closes a record only where nothing of its process follows, and gives a reaper's END the CPU it lacks.
Live: the start agrees across time namespaces, a `)` in comm, a core dump, SIGCHLD ignored, a foreign /proc, a cut
head, dtlto's one tick. Some walked elements are cut to a START's and an END's lengths (UX-1865). Limit, excluded:
a pid reused in one tick.
"""

import gzip
import hashlib
import json
import os
import pathlib
import random
import resource
import shutil
import signal
import subprocess
import sys
import time

import pytest
import token_fault

from tools.bst_native_build_tracer import (
    _HOOK_C,
    _pair_key,
    _parse_event_head,
    _parse_event_head_fast,
    compute_process_outcomes,
    count_unmatched_ends,
    load_records,
    pair_events,
    parse_trace_log,
    stream_records,
)
from tools.native_trace import slot_memory

REPO = pathlib.Path(__file__).resolve().parents[2]
PIDS = 6  # a pid space this small reuses a pid, and a reaper's, every few jobs

_START = "START pid={pid} ppid={ppid} ts={ts} element=e.bst inv=s start={start} argv=whole cmd=/bin/c{serial}\n"
_HOOK_END = "END pid={pid} ppid={ppid} ts={ts} element=e.bst inv=s utime=0.1 stime=0.0 start={start} cmd=/bin/c\n"
_LEAVE = _HOOK_END.replace("stime=0.0", "stime=0.0 src=leave")
_CUT = ("e" * 8080, "e" * 8060)  # UX-1865: a START and an END past ROW_MAX cut one element to two lengths; inv keys
_REAP = "END pid={pid} ppid={ppid} ts={ts} element=e.bst inv=s src=reap exit=signal:9 start={start} argv=unread cmd=\n"
_SELF = "END pid={pid} ppid={ppid} ts={ts} element=e.bst inv=s src=self exit=5 start={start} argv=unread cmd=\n"


class _World:
    """Reapers (static: no record) each running one hooked child, under a pid space of `PIDS`."""

    def __init__(self, rng, drop):
        self.rng, self.drop, self.used, self.last, self.clock, self.tick = rng, drop, set(), 1, 0, 0
        self.text, self.truth, self.jobs, self.serial = [], {}, [], 0

    def pid(self):
        for _ in range(PIDS):
            self.last = 2 + (self.last - 1) % PIDS
            if self.last not in self.used:
                self.used.add(self.last)
                return self.last
        return None

    def write(self, shape, kind, job):
        self.clock += 1
        ts = f"{self.clock / 1000:.3f}"
        if self.rng.random() < self.drop:
            return  # ENOSPC: this append is lost
        line = shape.format(ts=ts, pid=job["child"], start=job["start"], serial=job["serial"], **kind[1])
        self.text.append(line.replace("element=e.bst", "element=" + job["element"][shape is not _START]))
        self.truth[float(ts)] = (kind[0], job["serial"])

    def spawn(self):
        reaper = self.pid()
        child = self.pid() if reaper else None
        if child is None:
            self.used.discard(reaper)
            return
        self.tick += 1
        self.serial += 1
        job = {"reaper": reaper, "child": child, "start": self.tick, "serial": self.serial, "ppid": reaper}
        job["element"] = self.rng.choice([("e.bst", "e.bst"), _CUT])
        job["state"] = "running"
        self.jobs.append(job)
        self.write(_START, ("start", {"ppid": reaper}), job)

    def step(self, job):
        moves = ["kill_reaper"] if job["reaper"] else []
        if job["state"] == "token":  # UX-1861: static, so no hook; a SIGKILL of it is exit_killed
            moves += ["exit_self", "exit_killed"]
        elif job["state"] == "running":
            moves += ["exec", "exec_token", "exit_hook", "exit_killed", "end_then_exec", "leave"]
        elif job["state"] == "leaving":
            moves += ["exec", "exit_killed"]  # a thread's exec won, or the process is gone
        elif job["reaper"]:
            moves += ["reap"]
        move = self.rng.choice(moves)
        if move == "end_then_exec":  # UX-1860: a handler's exec after the hook's END lands in its own record
            self.write(_HOOK_END, ("end", {"ppid": job["ppid"]}), job)
            self.write(_START, ("start", {"ppid": job["ppid"]}), job)
        elif move == "leave":
            job["state"] = "leaving"
            self.write(_LEAVE, ("leave", {"ppid": job["ppid"]}), job)
        elif move == "exec":
            job["state"] = "running"
            self.write(_START, ("start", {"ppid": job["ppid"]}), job)
        elif move == "exec_token":
            job["state"] = "token"
        elif move.startswith("exit"):
            if move == "exit_hook":
                self.write(_HOOK_END, ("end", {"ppid": job["ppid"]}), job)
            elif move == "exit_self":
                self.write(_SELF, ("end", {"ppid": job["ppid"]}), job)
            job["state"] = "zombie"
            if not job["reaper"]:
                self.finish(job)  # init reaps it, writing nothing
        elif move == "reap":
            self.write(_REAP, ("end", {"ppid": job["reaper"]}), job)
            self.used.discard(job["reaper"])
            self.finish(job)
        else:  # SIGKILL of the reaper: its parent frees its pid; init adopts the child
            self.used.discard(job["reaper"])
            job["reaper"], job["ppid"] = None, 1
            if job["state"] == "zombie":
                self.finish(job)

    def finish(self, job):
        self.used.discard(job["child"])
        self.jobs.remove(job)


def _walk(seed, steps=80):
    rng = random.Random(seed)
    world = _World(rng, drop=rng.choice([0.0, 0.1, 0.3]))
    for _ in range(steps):
        if not world.jobs or (len(world.jobs) < 3 and rng.random() < 0.3):
            world.spawn()
        elif world.jobs:
            world.step(rng.choice(world.jobs))
    return "".join(world.text), world.truth


def _check(text, truth):
    events = parse_trace_log(text)
    counts = {}
    records = list(stream_records(iter(events), counts))
    shuffled = list(events)
    random.Random(0).shuffle(shuffled)
    assert sorted(records, key=lambda r: r["start_ts"]) == pair_events(shuffled)
    assert counts == count_unmatched_ends(events)
    starts, where = {}, {}
    for ev in events:
        if ev["event"] == "START":
            where[ev["ts"]] = (_pair_key(ev), len(starts.setdefault(_pair_key(ev), [])))
            starts[_pair_key(ev)].append(ev["ts"])
    covered, closers = [], []
    for record in records:
        key, at = where[record["start_ts"]]
        chain = starts[key][at : at + record["exec_chain"]]
        covered += chain
        assert len({truth[ts][1] for ts in chain}) == 1, ("a record spans two processes", record)
        if not record["open"]:
            closers.append(record["end_ts"])
            assert truth[record["end_ts"]][1] == truth[chain[0]][1], ("an END closed another's START", record)
    assert sorted(covered) == sorted(ts for chain in starts.values() for ts in chain), "a START in no or two records"
    assert len(closers) == len(set(closers)), "an END closed two records"
    own = {ev["ts"] for ev in events if ev["event"] == "END" and ev["src"] == "hook"}
    assert all(r.get("exit_status") is None for r in records if r["end_ts"] in own), "a reap END's status on a hook END"
    selfs = {ev["ts"] for ev in events if ev["event"] == "END" and ev["src"] == "self"}
    assert all(r.get("end_source") == "self" for r in records if r["end_ts"] in selfs), "a self END lost its source"
    assert not compute_process_outcomes(records)["available"], "a hook, reap or self exit= counted as the spine's"
    hook_ends = [ev["ts"] for ev in events if ev["event"] == "END" and ev["src"] == "hook"]
    running, last, lost = set(), {}, 0  # by process: whether an image of it is open, and its last START or reading
    for ev in events:
        serial = truth[ev["ts"]][1]
        lost += ev["src"] == "leave" and serial not in running
        if ev["event"] == "START" or (ev["src"] == "leave" and serial in running):
            running.add(serial)
            last[serial] = ev
        elif ev["src"] == "hook":
            running.discard(serial)
    unmatched = len(set(hook_ends) - set(closers)) + lost
    assert counts == {"fork_only": 0, "unmatched": unmatched}, "a dropped reap END counted"
    by_reading = {truth[r["start_ts"]][1] for r in records if r.get("cpu_left")}
    assert by_reading == {serial for serial in running if last[serial]["src"] == "leave"}, "a reading lost, or outlived"
    assert all(r["cpu_us"] == 100_000 and not r["open"] for r in records if r.get("cpu_left"))
    seen = {truth[ts][1] for chains in starts.values() for ts in chains}
    first_end, first_start = {}, {}
    for ev in events:  # the first END after the first surviving START: a dropped START misleads an earlier one
        if ev["event"] == "START":
            first_start.setdefault(truth[ev["ts"]][1], ev["ts"])
        if ev["event"] == "END" and ev["src"] != "leave" and truth[ev["ts"]][1] in first_start:
            first_end.setdefault(truth[ev["ts"]][1], ev["ts"])
    for serial in seen & first_end.keys():
        assert first_end[serial] in closers, ("a process's own END closed nothing", serial)
    return records


@pytest.mark.parametrize("seed", range(300))
def test_the_seeded_walk_lands_every_start_in_one_record(seed):
    _check(*_walk(seed))


def test_the_walk_reaches_a_reused_reaper_whose_child_start_was_lost():
    """The shape `_closes` alone stops: an END of a START-less child, its pid and its reaper's both reused."""
    reached = 0
    for seed in range(300):
        text, truth = _walk(seed)
        open_start = {}
        for ev in parse_trace_log(text):
            key = _pair_key(ev)[:2]
            if ev["event"] == "START":
                open_start[key] = ev
            elif (
                key in open_start and open_start[key]["ppid"] == ev["ppid"] and open_start[key]["start"] != ev["start"]
            ):
                reached += ev["src"] == "reap"
    assert reached >= 5, reached


def test_the_walk_reaches_a_self_end_after_its_token_was_reparented():
    """UX-1861: the reaper killed between the wrapper's START and the token's own END - one start, another ppid."""
    reached = 0
    for seed in range(300):
        open_start = {}
        for ev in parse_trace_log(_walk(seed)[0]):
            key = _pair_key(ev)[:2]
            if ev["event"] == "START":
                open_start[key] = ev
            elif ev["src"] == "self" and key in open_start and open_start[key]["start"] == ev["start"]:
                reached += open_start[key]["ppid"] != ev["ppid"]
    assert reached >= 5, reached


def test_a_reparented_self_end_closes_on_start_alone_and_a_later_reap_is_dropped():
    text = _START.format(pid=9, ppid=5, ts=1.0, start=7, serial=1) + _SELF.format(pid=9, ppid=1, ts=2.0, start=7)
    events = parse_trace_log(text + _REAP.format(pid=9, ppid=1, ts=3.0, start=7))
    (record,) = stream_records(iter(events))
    assert (record["open"], record["end_source"], record["exit_status"]) == (False, "self", "5"), record
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}


def test_a_self_end_of_another_start_closes_nothing_and_is_not_counted():
    text = _START.format(pid=9, ppid=5, ts=1.0, start=7, serial=1) + _SELF.format(pid=9, ppid=5, ts=2.0, start=8)
    events = parse_trace_log(text)
    assert [r["open"] for r in stream_records(iter(events))] == [True]
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}


def test_r7_a_reused_reaper_pid_closes_only_its_own_child():
    """C1 (201 under reaper 200) killed after its reaper; a new reaper 200 runs C2 on 201 and reaps it."""
    c1 = _START.format(pid=201, ppid=200, ts=1.0, start=10, serial=1)
    c2 = _START.format(pid=201, ppid=200, ts=2.0, start=20, serial=2)
    reap = _REAP.format(pid=201, ppid=200, ts=3.0, start=20)
    records = sorted(stream_records(iter(parse_trace_log(c1 + c2 + reap))), key=lambda r: r["start_ts"])
    assert [(r["start_ts"], r["open"], r["exec_chain"]) for r in records] == [(1.0, True, 1), (2.0, False, 1)]


def test_an_equal_start_chain_whose_parent_died_between_execs_is_one_record():
    text = _START.format(pid=9, ppid=5, ts=1.0, start=7, serial=1) + _START.format(
        pid=9, ppid=1, ts=2.0, start=7, serial=1
    )
    (record,) = stream_records(iter(parse_trace_log(text + _HOOK_END.format(pid=9, ppid=1, ts=3.0, start=7))))
    assert (record["open"], record["exec_chain"]) == (False, 2)


def test_a_start_missing_on_either_side_keeps_the_ppid_split():
    old = "START pid=9 ppid={ppid} ts={ts} element=e.bst inv=s argv=whole cmd=/bin/c\n"
    text = old.format(ppid=5, ts=1.0) + _START.format(pid=9, ppid=6, ts=2.0, start=7, serial=1)
    records = list(stream_records(iter(parse_trace_log(text))))
    assert [r["open_reason"] for r in records] == ["end-lost-pid-reused", "no-observed-exit"]


_NO_START = "START pid=9 ppid=5 ts={ts} element=e.bst inv=s argv=whole cmd=/bin/c\n"


def test_a_start_with_none_and_a_reap_end_with_one_pair():
    """One side unread is unknown, never different: same pid and ppid, so the reap closes it."""
    text = _NO_START.format(ts=1.0) + _REAP.format(pid=9, ppid=5, ts=2.0, start=7)
    events = parse_trace_log(text)
    (record,) = stream_records(iter(events))
    assert (record["open"], record.get("end_source")) == (False, "reap")
    assert count_unmatched_ends(events) == {"fork_only": 0, "unmatched": 0}


def test_a_start_with_one_then_an_exec_with_none_is_one_record():
    text = _START.format(pid=9, ppid=5, ts=1.0, start=7, serial=1) + _NO_START.format(ts=2.0)
    (record,) = stream_records(iter(parse_trace_log(text + _REAP.format(pid=9, ppid=5, ts=3.0, start=7))))
    assert (record["open"], record["exec_chain"]) == (False, 2)


def test_both_parsers_keep_start_src_and_cmd_and_a_start_past_32_bits():
    line = _REAP.format(pid=7, ppid=1, ts=3.0, start=2147483700).rstrip("\n").replace("argv=unread cmd=", "cmd=x y")
    head = _parse_event_head(line)
    assert (head[1]["start"], head[5], head[7]) == ("2147483700", "reap", "x y")
    assert _parse_event_head_fast(line) == head
    (event,) = parse_trace_log(line + "\n")
    assert event["start"] == 2147483700


#: (pid, ppid, start_ts, end_ts, open, exec_chain, end_source) per record, on the recorded traces.
_FIXTURES = {"dtlto": "cfbf09f75bdf4a71", "pin": "da7dff8cf7efcaef", "direct": "9a6ebfe2e2f614f0"}


def _projection(records):
    rows = [
        [r["pid"], r["ppid"], r["start_ts"], r["end_ts"], r["open"], r["exec_chain"], r.get("end_source")]
        for r in records
    ]
    return hashlib.sha256(json.dumps(sorted(rows, key=repr)).encode()).hexdigest()[:16]


@pytest.mark.parametrize("arm", sorted(_FIXTURES))
def test_the_dtlto_fixtures_pair_record_for_record_as_on_the_base(arm):
    assert _projection(load_records(str(REPO / "tests/fixtures/dtlto_link" / f"{arm}.trace"))) == _FIXTURES[arm]


_CAPTURES = [
    REPO / "examples/01-resource-contention/.bga/tmp/trace-qmy4cnf0/bind/trace.log",
    REPO / "examples/06-macro-micro-optimization/.bga/runs/20260821T170127Z/plane2.log.gz",
]


@pytest.mark.parametrize("path", _CAPTURES, ids=["examples-01", "examples-06"])
def test_a_real_capture_from_before_carries_no_start_so_pairs_as_it_did(path):
    if not path.exists():
        pytest.skip("no real capture in this tree")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", errors="ignore") as handle:
        assert not [ev for ev in parse_trace_log(handle.read()) if "start" in ev]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: the hook and this tree's token.c must build here")
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out), _HOOK_C, "-ldl"], check=True)
    return out, helper


_KILLED = ["sh", "-c", "kill -9 $$"]


def _run(built, tmp_path, argv, element="e.bst", preexec=None, cwd=None):
    """`argv` with `{token}` for the helper, hooked and traced; the log's events."""
    hook, helper = built
    log = tmp_path / "plane2.log"
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT=element, BST_TRACE_INVOCATION="s")
    argv = [helper if word == "{token}" else word for word in argv]
    subprocess.run(argv, env=env, capture_output=True, timeout=60, check=False, preexec_fn=preexec, cwd=cwd)
    return log.read_text(errors="replace"), parse_trace_log(log.read_text(errors="replace"))


_RUN = ["{token}", "run", "--tool", "t", "--cap", "0", "--budget-ms", "0", "--"]


def _one_reap(events):
    """The one reap END and the starts of its pid's STARTs."""
    (reap,) = [ev for ev in events if ev.get("src") == "reap"]
    return [ev.get("start") for ev in events if ev["event"] == "START" and ev["pid"] == reap["pid"]], reap


def test_a_reap_end_carries_the_start_its_child_wrote(built, tmp_path):
    """The token's own pid began 50 ms (5 ticks) before it forks, so its own start is not its child's."""
    _, events = _run(built, tmp_path, ["sh", "-c", 'sleep 0.05; exec "$0" "$@"', *_RUN, *_KILLED])
    starts, reap = _one_reap(events)
    (token,) = {ev["start"] for ev in events if ev["event"] == "START" and ev["pid"] == reap["ppid"]}
    assert starts == [reap["start"]] and reap["start"] > token and reap["exit_status"] == "signal:9", (starts, reap)


def test_a_comm_holding_a_paren_and_fields_keeps_one_start(built, tmp_path):
    renamed = tmp_path / "x) Z 1 2"
    shutil.copy("/bin/sh", renamed)
    _, events = _run(built, tmp_path, [*_RUN, str(renamed), "-c", "kill -9 $$"])
    starts, reap = _one_reap(events)
    assert starts == [reap["start"]] and reap["start"], (starts, reap)


def test_a_core_dump_reads_as_its_signal(built, tmp_path):
    def cores():
        resource.setrlimit(resource.RLIMIT_CORE, (resource.RLIM_INFINITY, resource.RLIM_INFINITY))

    _, events = _run(built, tmp_path, [*_RUN, "sh", "-c", "kill -ABRT $$"], preexec=cores, cwd=tmp_path)
    _, reap = _one_reap(events)
    assert reap["exit_status"] == "signal:6", reap


def test_a_token_execd_with_sigchld_ignored_still_writes_its_reap_end(built, tmp_path):
    _, events = _run(built, tmp_path, [*_RUN, *_KILLED], preexec=lambda: signal.signal(signal.SIGCHLD, signal.SIG_IGN))
    starts, reap = _one_reap(events)
    assert starts == [reap["start"]] and reap["start"], (starts, reap)


def test_a_cut_head_keeps_its_start(built, tmp_path):
    text, events = _run(built, tmp_path, [sys.executable, "-c", "pass"], element="e" * 9000)
    heads = [line for line in text.splitlines() if line.startswith(("START ", "END "))]
    assert len(heads) == 2 and all(" argv=cut cmd=" in h for h in heads), [h[-80:] for h in heads]
    assert len({ev.get("start") for ev in events}) == 1 and events[0].get("start"), events


BACKENDS, ROUNDS = 8, 8  # waitpid(-1) after the waitid reddened 1 of 10 runs at 3 backends, 4 of 10 at 8


@pytest.mark.parametrize("round_", range(ROUNDS))
def test_dtlto_backends_exiting_in_one_tick_give_one_reap_end_each(built, tmp_path, round_):
    go = tmp_path / "go"
    script = f"while [ ! -e {go} ]; do :; done; kill -9 $$"
    jobs = tmp_path / "jobs.json"
    jobs.write_text(
        json.dumps({"common": {"args": ["sh", "-c", script]}, "jobs": [{"args": [], "inputs": []}] * BACKENDS})
    )
    hook, helper = built
    log = tmp_path / "plane2.log"
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="s")
    token = subprocess.Popen([helper, "dtlto", f"--slots={BACKENDS}", str(jobs)], env=env, stderr=subprocess.DEVNULL)
    try:
        while not log.exists() or log.read_text().count("START ") < BACKENDS:
            assert token.poll() is None
        go.touch()
        token.wait(timeout=10)
    finally:
        token.kill()
    events = parse_trace_log(log.read_text())
    backends = sorted((ev["pid"], ev["start"]) for ev in events if ev["event"] == "START")
    reaps = sorted((ev["pid"], ev.get("start")) for ev in events if ev.get("src") == "reap")
    assert len(backends) == BACKENDS and reaps == backends, (backends, reaps)


def _unshare(*flags):
    """The first of `flags` this host lets unshare run, or None."""
    for argv in flags:
        if shutil.which("unshare") and subprocess.run([*argv, "true"], capture_output=True).returncode == 0:
            return argv
    return None


def _boottime(offset):
    return _unshare(["unshare", "-T", "--boottime", str(offset)], ["unshare", "-Ur", "-T", "--boottime", str(offset)])


def _ticks_now():
    """CLOCK_BOOTTIME in /proc's ticks, on this (the initial) time namespace's clock."""
    return int(time.clock_gettime(time.CLOCK_BOOTTIME) * 100)


@pytest.mark.parametrize("offset", [100000, 21474837])
@pytest.mark.parametrize("inside", ["child", "token"])
def test_a_time_namespace_reads_one_start_on_the_initial_clock(built, tmp_path, offset, inside):
    """The child alone in the namespace, then the token and the child: one start, the host's reading."""
    timens = _boottime(offset)
    if timens is None:
        pytest.skip("this host cannot make a time namespace (CAP_SYS_ADMIN)")
    argv = [*_RUN, *timens, *_KILLED] if inside == "child" else [*timens, *_RUN, *_KILLED]
    _, events = _run(built, tmp_path, argv)
    starts, reap, now = *_one_reap(events), _ticks_now()
    assert set(starts) == {reap["start"]} and 0 <= now - reap["start"] < 100 * 60, (starts, reap, now)


def _pidns():
    if os.geteuid() == 0:
        return _unshare(["unshare", "-pf"], ["unshare", "-Urpf"])
    return _unshare(["unshare", "-Urpf"])


def test_a_foreign_proc_writes_no_start(built, tmp_path):
    """A pid namespace with the host's /proc: neither side can read itself, so neither writes start=."""
    pidns = _pidns()
    if pidns is None:
        pytest.skip("unshare cannot make a pid namespace on this host")
    text, events = _run(built, tmp_path, [*pidns, *_RUN, *_KILLED])
    starts, reap = _one_reap(events)
    assert starts == [None] and "start" not in reap and reap["exit_status"] == "signal:9", text


_R7 = """
mkfifo "$2"; exec 3<>"$2"
echo 199 > /proc/sys/kernel/ns_last_pid
"$0" run --tool t --cap 0 --budget-ms 0 -- sh -c 'sleep 0.6; kill -9 $$' &
read -r -t 0.3 -u 3; kill -9 $!; read -r -t 0.8 -u 3; wait
echo 199 > /proc/sys/kernel/ns_last_pid
"$0" run --tool t --cap 0 --budget-ms 0 -- "$1" -c 'import os; os.kill(os.getpid(), 9)'
true
"""


def test_r7_live_a_reused_reaper_pid_closes_only_its_own_child(built, tmp_path):
    pidns, bash = _unshare(["unshare", "-Urpf", "--mount-proc"]), shutil.which("bash")
    if pidns is None or bash is None:
        pytest.skip("unshare cannot make a pid namespace on this host")
    _, events = _run(built, tmp_path, [*pidns, bash, "-c", _R7, "{token}", sys.executable, str(tmp_path / "fifo")])
    children = [ev for ev in events if ev["event"] == "START" and ev["cmd"].startswith(("sh -c sleep", sys.executable))]
    assert [(ev["pid"], ev["ppid"]) for ev in children] == [(201, 200), (201, 200)], children
    records = sorted((r for r in stream_records(iter(events)) if r["pid"] == 201), key=lambda r: r["start_ts"])
    shape = [(r["cmd"].split()[0], r["open"], r["exec_chain"], r.get("end_source")) for r in records]
    assert shape == [("sh", True, 1, None), (sys.executable, False, 1, "reap")], shape


#: Holds 200 MiB; leaves by `_exit` after a thread, as lld does, or alone.
_HOLDER = """
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void *none(void *arg) { return arg; }
static void *leaves(void *arg) { _exit(arg != NULL); }
int main(int argc, char **argv) {
    size_t size = (size_t)200 << 20;
    char *held = malloc(size);
    memset(held, 1, size);
    pthread_t t;
    if (argc > 2) { pthread_create(&t, NULL, leaves, NULL); pause(); }
    if (argc > 1) { pthread_create(&t, NULL, none, NULL); pthread_join(t, NULL); }
    _exit(held[size / 2] - 1);
}
"""


def test_a_threaded_child_that_leaves_by_exit_has_its_peak_from_the_reaper(built, tmp_path):
    """UX-3044: ld.lld's way out, whose reading (UX-4321) closes nothing. A child that wrote its own END keeps it."""
    source, holder = tmp_path / "holder.c", str(tmp_path / "holder")
    source.write_text(_HOLDER)
    subprocess.run([shutil.which("cc") or shutil.which("gcc"), "-pthread", "-o", holder, source], check=True)
    for words, closer in (([holder, "threaded"], "reap"), ([holder], None)):
        _, events = _run(built, tmp_path, [*_RUN, *words])
        (record,) = [r for r in stream_records(iter(events)) if r["cmd"].startswith(holder)]
        assert record.get("end_source") == closer and 200 << 10 <= record["max_rss_kb"] < 260 << 10, record
        (tmp_path / "plane2.log").unlink()


@pytest.mark.parametrize(("words", "a_bound"), [("threaded", False), ("another thread", True)])
def test_a_threaded_child_no_reaper_sees_is_sized(built, tmp_path, monkeypatch, words, a_bound):
    """UX-4321: lld under clang, or with no jobserver, says its own. UX-3041: one that says nothing, by its parent's count."""
    monkeypatch.setattr(slot_memory, "FLOOR_KB", 100 << 10)
    source, holder = tmp_path / "holder.c", str(tmp_path / "holder")
    source.write_text(_HOLDER)
    subprocess.run([shutil.which("cc") or shutil.which("gcc"), "-pthread", "-o", holder, source], check=True)
    _, events = _run(built, tmp_path, ["sh", "-c", f"{holder} {words}; true"])
    fold = slot_memory.SlotMemory()
    for record in stream_records(iter(events)):
        fold.add(record, record["cmd"].split()[0])
    keys = fold.report_keys()
    # The shell's own row can carry pytest's peak across the exec (UX-3043).
    ((size, bound),) = [(row["size_kb"], row["at_most"]) for row in keys["job_sizes"] if row["binary"] == "holder"]
    assert bound is a_bound and 200 << 10 <= size < 260 << 10 and keys["unsized_binaries"] == [], keys
