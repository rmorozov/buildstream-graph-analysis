"""UX-3782: what the Plane 2 report may cost for each traced process, in bytes and in calls."""

import gc
import json
import os
import pickle
import random
import sys
import tracemalloc
import weakref

import pytest

from tools import bst_native_build_tracer as tracer

SHARDS = 2
SMALL, LARGE = 1500, 6000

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


def peak_of(call, *args):
    """The most bytes `call` had at once, and what a call may pass out: the bytes held at a point of its own choosing."""
    held = []
    gc.collect()
    tracemalloc.start()
    try:
        call(*args, *([held.append] if call is worker else []))
        return tracemalloc.get_traced_memory()[1], sum(held)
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


def costs(tmp_path, processes):
    scratch = tmp_path / str(processes)
    scratch.mkdir()
    log = write_log(scratch / "plane2.log", processes)
    outs = [os.path.join(scratch, f"fold-{shard}.pickle") for shard in range(SHARDS)]
    workers = [peak_of(worker, log, shard, str(scratch)) for shard in range(SHARDS)]
    folds = sum(calls_of(worker, log, shard, str(scratch)) for shard in range(SHARDS))
    return {
        "worker": sum(peak for peak, _held in workers),
        "worker's store": sum(held for _peak, held in workers),
        "parent": peak_of(parent, outs)[0],
        "opens": peak_of(opens, log)[0],
        "fold calls": folds + calls_of(parent, outs),
        "opens calls": calls_of(opens, log),
    }


@pytest.fixture(scope="module")
def slope(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("budget")
    costs(tmp_path, SMALL - 24)  # what is imported and compiled once is not a process's
    small, large = costs(tmp_path, SMALL), costs(tmp_path, LARGE)
    return {key: (large[key] - small[key]) / (LARGE - SMALL) for key in small}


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
def test_a_process_costs_no_more_than_its_budget(slope, part, budget):
    assert slope[part] <= budget, slope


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
