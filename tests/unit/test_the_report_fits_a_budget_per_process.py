"""UX-3782: what the Plane 2 report may cost for each traced process, in bytes and in calls."""

import gc
import json
import os
import pathlib
import pickle
import queue
import random
import re
import subprocess
import sys
import threading
import tracemalloc
import weakref

import pytest

from tools import bst_native_build_tracer as tracer

REPO = pathlib.Path(__file__).resolve().parents[2]
SHARDS = 2
SMALL, LARGE = 1500, 6000
FEWER = 480, 1920  #: for a planted cost, at a third of the time; a slope is a little higher here

#: Bytes a process, as the slope between two logs: a change that needs more has to say why here.
PARENT_BYTES = 255
WORKER_BYTES, STORE_BYTES = 1130, 275
OPENS_BYTES = 35
#: Python and C calls a process, the shards' and the parent's together, then the opens reader's.
FOLD_CALLS = 745
OPENS_CALLS = 128


def write_log(path, processes, elements=8, sandboxes=3, seed=5):
    """Today's format, both writers: each element in several sandboxes, one in four a `make -j1`, a third of the
    commands seen once, a tenth by two elements, the rest by all."""
    rnd = random.Random(seed)
    lines = []
    boxes = [(e, s) for e in range(elements) for s in range(sandboxes)]
    per_box = processes // len(boxes)
    for box, (element, sandbox) in enumerate(boxes):
        name = f"element=layer/mod{element:03d}.bst inv=inv{box}"
        clock = 1000.0 + sandbox * per_box * 0.01
        make = "make -j1" if element % 4 == 0 else "make -j8"
        lines.append((clock, f"START pid=2 ppid=1 ts={clock:.9f} {name} start=1 argv=whole cmd={make}\n"))
        for nth in range(per_box - 1):
            pid, start = 3 + box * per_box + nth, clock + nth * 0.01
            end = start + rnd.choice((0.004, 0.03, 0.2))
            head = f"pid={pid} ppid={2 if nth % 3 == 0 else pid - 1}"
            kind = rnd.random()
            if kind < 0.3:
                cmd = f"/usr/libexec/gcc/cc1 -quiet conftest-{element}-{sandbox}-{nth}.c"
            elif kind < 0.4:  # two elements' own: most pairs are in two shards, one each
                cmd = f"/usr/bin/gcc -O2 -c pair{element // 2}-{sandbox}-{nth % 7}.c"
            else:
                cmd = f"/usr/bin/gcc -O2 -c src/file{nth % 40}.c -o file{nth % 40}.o"
            image = f"img={rnd.randrange(12):016x}"
            usage = "utime=0.010000 stime=0.001000 maxrss_kb=2332 inblock=0 oublock=0 majflt=0 minflt=146"
            for tail in ("argv=whole", "src=spine"):
                lines.append((start, f"START {head} ts={start:.9f} {name} start={nth} {tail} cmd={cmd}\n"))
            seen = f"dropped=0 part=0 relative={2 * (nth % 5 < 2)} dirfd=0"
            lines.append((end, f"OPENS pid={pid} {name} unique=1 {seen} {image} stdio=1\n"))
            lines.append((end, f"/usr/include/h{rnd.randrange(60)}.h\n"))
            lines.append(
                (end, f"END {head} ts={end:.9f} {name} {usage} nvcsw=7 nivcsw=2 start={nth} argv=whole cmd={cmd}\n")
            )
            lines.append((end, f"END {head} ts={end:.9f} {name} {usage} exit=0 start={nth} src=spine cmd={cmd}\n"))
        last = clock + per_box * 0.01 + 1
        lines.append(
            (last, f"END pid=2 ppid=1 ts={last:.9f} {name} utime=0.0 stime=0.0 start=1 argv=whole cmd={make}\n")
        )
    lines.sort(key=lambda entry: entry[0])  # stable: a process's own lines keep their order
    path.write_text("".join(line for _ts, line in lines))
    return str(path)


def write_nested(path, processes, deep=8):
    """One element's `make -j1` under `make -j1`, `deep` of them, one process under each, the rest under them all."""
    head, make = "element=e.bst inv=1", "/usr/bin/make -j1"
    lines = []
    for n in range(2, 2 + deep):  # each with a process of its own before the next make starts
        lines.append(f"START pid={n} ppid={n - 1} ts={n * 1e-3:.6f} {head} argv=whole cmd={make}\n")
        own = f"pid={40 + n} ppid={n}"
        lines.append(f"START {own} ts={n * 1e-3 + 2e-4:.6f} {head} argv=whole cmd=/usr/bin/cc1 a.c\n")
        lines.append(f"END {own} ts={n * 1e-3 + 8e-4:.6f} {head} utime=0.0 stime=0.0 argv=whole cmd=/usr/bin/cc1 a.c\n")
    for nth in range(processes):
        pid, start = 100 + nth, 1 + nth * 0.01
        own = f"pid={pid} ppid={1 + deep} "
        lines.append(f"START {own}ts={start:.6f} {head} argv=whole cmd=/usr/bin/cc1 a.c\n")
        lines.append(f"END {own}ts={start + 0.009:.6f} {head} utime=0.0 stime=0.0 argv=whole cmd=/usr/bin/cc1 a.c\n")
    for n in range(1 + deep, 1, -1):
        end = 2 + processes * 0.01 - n * 1e-3
        lines.append(f"END pid={n} ppid={n - 1} ts={end:.6f} {head} utime=0.0 stime=0.0 argv=whole cmd={make}\n")
    path.write_text("".join(lines))
    return str(path)


def worker(log, shard, scratch, held=None, shards=SHARDS):
    """One fold worker's work, as `_shard_main` does it, its partial left on disk."""
    out = os.path.join(scratch, f"fold-{shard}.pickle")
    work = tracer._FoldShard(log, shard, shards)
    answer = work.parse()  # what the parent gets, still held as the store is
    if held is not None:
        gc.collect()
        held(tracemalloc.get_traced_memory()[0])
    del answer
    partial = work.fold({}, out)
    with open(out, "wb") as handle:
        pickle.dump(partial, handle, protocol=pickle.HIGHEST_PROTOCOL)
    return out


def partials(outs):
    for out in outs:
        with open(out, "rb") as handle:
            yield pickle.load(handle)


def parent(outs, windows=None):
    return tracer.Plane2Fold.merge(partials(outs), windows).report()


def opens(log):
    with open(log, encoding="utf-8", errors="ignore") as handle:
        return tracer.read_opens(handle, None)


def by_line(lines):
    """The bytes held now, of any thread, added to `lines` under the line that allocated them."""
    traces = tracemalloc.take_snapshot().filter_traces([tracemalloc.Filter(False, tracemalloc.__file__)])
    for stat in traces.statistics("lineno"):
        at = f"{stat.traceback[0].filename}:{stat.traceback[0].lineno}"
        lines[at] = lines.get(at, 0) + stat.size


def interned(log):
    """The names a parse interns, held already: a new one may double the interpreter's table of them, 3.8 MB in a full worker (UX-4443)."""
    with open(log, encoding="utf-8") as handle:
        return [sys.intern(word) for word in set(re.findall(r" (?:element|inv|src|exit)=(\S+)", handle.read()))]


def peak_of(lines, call, *args):
    """The most bytes `call` had at once, and what a worker held once its log was parsed. `lines`: `by_line`, then."""
    held, peaks = [], []

    def parsed(size):
        held.append(size)
        peaks.append(tracemalloc.get_traced_memory()[1])
        by_line(lines)
        gc.collect()
        tracemalloc.reset_peak()  # the snapshot's own bytes are not the report's

    gc.collect()
    tracemalloc.start()
    try:
        answer = call(*args, *([parsed] if call is worker else []))
        peaks.append(tracemalloc.get_traced_memory()[1])
        by_line(lines)  # `answer` is still held, and whatever another thread kept
        del answer
        return max(peaks), sum(held)
    finally:
        tracemalloc.stop()


def calls_of(call, *args):
    seen = [0]

    def count(_frame, event, _arg):
        seen[0] += event in ("call", "c_call")

    before = sys.getprofile()
    sys.setprofile(count)
    try:
        call(*args)
    finally:
        sys.setprofile(before)
    return seen[0]


def costs(tmp_path, processes, lines=None, calls=True):
    """Each part's bytes, and `calls`, over a log of `processes`; `lines[part]` gets the bytes each line held."""
    lines = {} if lines is None else lines
    at = {part: lines.setdefault(part, {}) for part in ("worker", "parent", "opens")}
    scratch = tmp_path / str(processes)
    scratch.mkdir()
    log = write_log(scratch / "plane2.log", processes)
    names = interned(log)
    outs = [os.path.join(scratch, f"fold-{shard}.pickle") for shard in range(SHARDS)]
    workers = [peak_of(at["worker"], worker, log, shard, str(scratch)) for shard in range(SHARDS)]
    held = {
        "worker": sum(peak for peak, _held in workers),
        "worker's store": sum(held for _peak, held in workers),
        "parent": peak_of(at["parent"], parent, outs)[0],
        "opens": peak_of(at["opens"], opens, log)[0],
    }
    del names
    if not calls:
        return held
    folds = sum(calls_of(worker, log, shard, str(scratch)) for shard in range(SHARDS))
    return {**held, "fold calls": folds + calls_of(parent, outs), "opens calls": calls_of(opens, log)}


def slopes(tmp_path, calls=True, few=SMALL, many=LARGE):
    """`(each part's cost a process, each line's bytes a process by part, the threads alive)`."""
    costs(tmp_path, few - 24, calls=calls)  # what is imported and compiled once is not a process's
    before, after = {}, {}
    small, large = costs(tmp_path, few, before, calls), costs(tmp_path, many, after, calls)
    grown = {
        part: {at: (size - before[part].get(at, 0)) / (many - few) for at, size in lines.items()}
        for part, lines in after.items()
    }
    alive = [f"{thread.name} ({type(thread).__name__})" for thread in threading.enumerate()]
    return {key: (large[key] - small[key]) / (many - few) for key in small}, grown, alive


def why(slope, grown, alive, part, scratch, few=SMALL, many=LARGE):
    """What a red says (`UX-3980`): the lines whose bytes grew most, who was alive, and the same cost with nobody else in the process."""
    lines = sorted(grown[part.split("'")[0]].items(), key=lambda line: -line[1])[:12]
    said = [f"{part}: {slope[part]:.0f} bytes a process", "held by line, bytes a process:"]
    said += [f"  {size:7.0f}  {at}" for at, size in lines]
    said.append(f"threads alive: {', '.join(alive)}")
    asked = f"import json, pathlib; from tests.unit import {pathlib.Path(__file__).stem} as t"
    asked += f"; print(json.dumps(t.slopes(pathlib.Path({str(scratch)!r}), False, {few}, {many})[0]))"
    alone = subprocess.run([sys.executable, "-c", asked], cwd=REPO, capture_output=True, text=True, timeout=300)
    said.append(f"in an interpreter of its own: {alone.stdout.strip() or alone.stderr[-600:]}")
    return "\n".join(said)


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    return slopes(tmp_path_factory.mktemp("budget"))


@pytest.mark.parametrize(
    ("part", "budget"),
    [
        ("parent", PARENT_BYTES),
        ("worker", WORKER_BYTES),
        ("worker's store", STORE_BYTES),
        ("opens", OPENS_BYTES),
        ("fold calls", FOLD_CALLS),
        ("opens calls", OPENS_CALLS),
    ],
)
def test_a_process_costs_no_more_than_its_budget(measured, part, budget, tmp_path):
    slope = measured[0]
    if slope[part] > budget:
        pytest.fail(f"{slope}\n" + ("" if "calls" in part else why(*measured, part, tmp_path)))


def test_a_red_names_the_line_of_a_thread_that_allocates_beside_the_report(tmp_path, monkeypatch):
    parse, asked, kept = tracer._FoldShard.parse, queue.Queue(), []

    def noise():
        while blocks := asked.get():
            kept.extend(bytes(400) for _ in range(blocks))  # the planted line
            asked.task_done()

    def beside(self):
        asked.put(os.path.getsize(self.path) // 1500)  # as many as the log is long: a slope, on any machine
        asked.join()
        return parse(self)

    planted = threading.Thread(target=noise, name="planted")
    planted.start()
    monkeypatch.setattr(tracer._FoldShard, "parse", beside)
    try:
        slope, grown, alive = slopes(tmp_path, False, *FEWER)
    finally:
        asked.put(0)
        planted.join()
    scratch = tmp_path / "alone"
    scratch.mkdir()
    said = why(slope, grown, alive, "worker's store", scratch, *FEWER)
    line = next(
        n for n, text in enumerate(pathlib.Path(__file__).read_text().splitlines(), 1) if "# the planted line" in text
    )
    assert slope["worker's store"] > STORE_BYTES, said
    assert f"{pathlib.Path(__file__).name}:{line}" in said.splitlines()[2], said
    assert "planted (Thread)" in said
    alone = json.loads(said.rsplit("of its own: ", 1)[1])
    assert alone["worker's store"] < slope["worker's store"] - 400, said  # the budget is for the larger logs


def test_a_cost_in_the_fold_is_over_its_budget_alone_as_well(tmp_path, monkeypatch):
    parse = tracer._FoldShard.parse

    def costly(self):
        answer = parse(self)
        self.planted = [bytes(400) for _ in range(os.path.getsize(self.path) // 1500)]
        return answer

    monkeypatch.setattr(tracer._FoldShard, "parse", costly)
    slope, grown, _alive = slopes(tmp_path, False, *FEWER)
    assert slope["worker's store"] > STORE_BYTES
    assert "test_the_report_fits" in max(grown["worker"], key=grown["worker"].get)


def test_a_measured_parse_interns_no_name_of_its_own(tmp_path, monkeypatch):
    asked, new, written = [], [], write_log

    class Sys:
        def __getattr__(self, name):
            return getattr(sys, name)

        def intern(self, word):
            copy = word[:1] + word[1:]
            asked.append(word)
            if sys.intern(copy) is copy and len(word) > 1:  # nothing equal was in the table
                new.append(word)
            return sys.intern(word)

    def once(path, processes):  # names no other test of this process has used
        log = written(path, processes)
        path.write_text(path.read_text().replace("layer/mod", "once/held").replace("inv=inv", "inv=once"))
        return log

    monkeypatch.setitem(globals(), "write_log", once)
    monkeypatch.setattr(tracer, "sys", Sys())
    costs(tmp_path, FEWER[0], calls=False)
    assert asked and not new


def test_makes_inside_makes_hold_a_process_once(tmp_path):
    """Eight nested `make -j1`: what the parent is handed grows as under one of them, not eight times."""

    def held(deep, processes):
        work = tracer._FoldShard(write_nested(tmp_path / "plane2.log", processes, deep))
        work.parse()
        makes = work.fold({}).parallelism.held["e.bst"]
        return sum(len(side) for sides in makes.values() for side in sides)

    assert held(1, 500) == 2 * 501
    assert held(8, 500) == 2 * 508


def test_makes_of_one_instant_read_alike_in_any_shard():
    """Two sandboxes' `make -j1` with one start and one end: neither's place in the fold decides whose work counts."""
    spans = {"1": (2.0, 4.0), "2": (5.0, 15.0)}

    def record(box, pid, start, end, cmd, ppid=1):
        said = {"element": "e.bst", "invocation": box, "pid": pid, "ppid": ppid, "open": False, "matched": True}
        return {**said, "start_ts": start, "end_ts": end, "duration_s": end - start, "cmd": cmd}

    def shard(*boxes):
        fold = tracer.Plane2Fold()
        for box in boxes:
            fold.add(record(box, 2, 0.0, 20.0, "make -j1"))
            fold.add(record(box, 3, *spans[box], "cc1 a.c", 2))
        return fold.partial()

    windows = {"e.bst": [(float(t), t + 1.0, 1.0, 4.0) for t in range(20)]}
    said = set()
    for partials in ([shard("1", "2")], [shard("2", "1")], [shard("1"), shard("2")], [shard("2"), shard("1")]):
        (row,) = tracer.Plane2Fold.merge(partials, windows).report()["per_element_parallelism"]
        said.add(row["serial_wall_under_jobs_one_s"])
    assert said == {12.0}


@pytest.mark.parametrize("shards", [1, 2, 3, 5])
def test_texts_set_aside_leave_the_report_as_it_was(tmp_path, shards):
    log = write_log(tmp_path / "plane2.log", 1200)
    path = tmp_path / "plane2.log"  # one element's name was never recovered: its commands wait in a bucket
    path.write_text(path.read_text().replace("element=layer/mod003.bst", "element=4f2a"))
    serial = tracer._FoldShard(log)
    serial.parse()
    windows = {f"layer/mod{n:03d}.bst": [(1000.0 + t, 1001.0 + t, 1.0, 4.0) for t in range(8)] for n in range(8)}
    whole = tracer.Plane2Fold.merge([serial.fold({})], windows).report()
    outs = [worker(log, shard, str(tmp_path), shards=shards) for shard in range(shards)]
    assert all(os.path.getsize(out + kind) for out in outs for kind in (".once", ".texts")), "nothing was set aside"
    assert any(row["serial_owners"] for row in whole["per_element_parallelism"]), "no owner's text was needed back"
    assert whole["redundant_operations"], "nothing ran twice, so no text was needed back"
    assert json.dumps(parent(outs, windows)) == json.dumps(whole)


def test_the_partials_are_absorbed_one_at_a_time(tmp_path):
    log = write_log(tmp_path / "plane2.log", 600)
    seen = []

    def one_by_one():
        for shard in range(4):
            assert not any(ref() for ref in seen[1:]), "an absorbed partial is still held"
            work = tracer._FoldShard(log, shard, 4)
            work.parse()
            partial = work.fold({})
            seen.append(weakref.ref(partial))
            yield partial
            del partial

    assert tracer.Plane2Fold.merge(one_by_one()).count
    assert len(seen) == 4


def test_a_partial_a_worker_returns_is_held_by_nobody_else(tmp_path, monkeypatch):
    log, seen = write_log(tmp_path / "plane2.log", 600), []

    class Pool:
        """Workers that answer when asked, as real ones do."""

        def share(self, _resolved):
            return ""

        def send(self, _worker, _path):
            pass

        def result(self, shard):
            assert not any(ref() for ref in seen[1:]), "an absorbed partial is still held"
            work = tracer._FoldShard(log, shard, 4)
            work.parse()
            partial = work.fold({})
            seen.append(weakref.ref(partial))
            return partial

    _one, *rest = tracer.parse_records(log)
    records = tracer.FoldShards(log, [(shard, shard, None) for shard in range(4)], None, Pool())
    monkeypatch.setattr(tracer, "parse_records", lambda *_args, **_asked: (records, *rest))
    assert tracer.load_and_summarize(log)["process_count"]
    assert len(seen) == 4


def test_the_fold_is_gone_before_the_opens_load(tmp_path, monkeypatch):
    log, read = write_log(tmp_path / "plane2.log", 600), tracer.read_opens
    asked = []

    def alone(*args):
        gc.collect()
        asked.append([held for held in gc.get_objects() if type(held) is tracer.Plane2Fold])
        return read(*args)

    monkeypatch.setattr(tracer, "read_opens", alone)
    assert tracer.load_and_summarize(log)["process_count"]
    assert asked == [[]]
