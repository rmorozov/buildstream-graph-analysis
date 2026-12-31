"""UX-1439: each sandbox shard folds its own records and the parent merges the partials.

The report, as built and with sorted keys, equals the serial (one-shard) report
byte for byte for every shard count, with and without an invocation log, and
from one run to the next. 3,335 elements, 2M processes, four cores: the report
row 103.9 s -> see the task file's Outcome.
"""

import datetime
import errno
import gzip
import json
import math
import pathlib
import pickle
import re
import zlib

import pytest

from bga import progress
from tools import bst_native_build_tracer as tracer

T0 = datetime.datetime(2026, 11, 30, 10, 0, tzinfo=datetime.timezone.utc).timestamp()
FIXTURES = pathlib.Path(__file__).parent.parent / "fixtures" / "sandbox_shards"
PRE_REBASELINE = FIXTURES / "pre_rebaseline_report.json"
#: The serial report after the re-baseline, sorted keys, with `OPENS` - what `declared_vs_used` reads - beside it.
REPORT = FIXTURES / "report.json"
OPENS = "_opens_coverage"

#: Three `strip` runs of `strips.bst` in three sandboxes: their float sum rounds to 1.001 in log order and to
#: 1.0 when the 4- or 8-shard partials regroup it, so a running float sum cannot hide behind `round(_, 3)`.
STRIPS = {"lit-a": 0.083880218, "lit-b": 0.186939143, "lit-c": 0.729680639}


def _stamp(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


def _process(lines, box, element, pid, ppid, start, end, cmd, cpu=0.1, spine=None, rss=0):
    """One process's lines: a hook START and END, and with `spine=(exit, cpu)` the spine's too."""
    head = f"pid={pid} ppid={ppid} ts={{:.9f}} element={element} {'inv=' + box if box else ''}".rstrip()
    lines.append((start, f"START {head.format(start)} cmd={cmd}"))
    if end is not None:
        lines.append((end, f"END {head.format(end)} utime={cpu} stime=0.0 maxrss_kb={pid * 10 + rss} cmd={cmd}"))
    if spine:
        status, spine_cpu = spine
        lines.append((start, f"START {head.format(start)} src=spine cmd={cmd}"))
        if end is not None:
            lines.append((end, f"END {head.format(end)} src=spine exit={status} utime={spine_cpu} stime=0.0 cmd={cmd}"))


def _sandbox(lines, box, element, status="0", rank=0, spine=True):
    """Every sandbox runs this at the same monotonic stamps, so starts tie across shards.

    A configure root with a child and a grandchild under another pid, a driver whose children it waits on, a pid
    recycled under a new parent with a child of its own, two unclassified binaries once each, an exec chain, and a
    spine view of the probe whose CPU disagrees with the hook's by the same 0.2 s in every sandbox. `rank` moves
    what a merge must take from whichever shard holds it, not the first: a higher rank asks `make` for more jobs,
    peaks higher, and runs its temp-file compile and its own tool earlier."""
    run = lambda *a, **k: _process(lines, box, element, *a, rss=1000 * rank, **k)
    seen = (lambda view: view) if spine else (lambda view: None)
    lead = 0.01 * (20 - rank)
    run(2, 1, 0.0, 10.0, "sh -c -e make", cpu=0.01)
    run(3, 2, 0.5, 3.0, "/bin/sh ./configure --prefix=/usr", cpu=0.2)
    run(4, 3, 1.0, 1.1, "/usr/libexec/gcc/cc1 conftest.c -o conftest", spine=seen((status, 0.3)))
    run(5, 3, 1.6, 2.0, "gcc conftest.c", cpu=0.05)
    run(6, 5, 1.7, 1.8, "/usr/libexec/gcc/cc1 probe.c", spine=seen(("0", 0.1)))
    run(7, 2, 3.0, 9.0, f"make -j{2 + rank}", cpu=0.05)
    for n in range(4):
        run(8 + n, 7, 3.1 + n, 3.3 + n * 1.1, f"/usr/libexec/gcc/cc1 -o u{n}.o u{n}.c", cpu=0.15)
    run(6, 7, 4.0, 4.5, "as -o x.o x.s", spine=seen(("0", 0.1)))  # pid 6 again, another parent
    run(12, 6, 4.1, 4.2, "/usr/bin/mytool x", cpu=0.01)
    run(13, 7, 5.0, 5.3, "/usr/bin/othertool y", cpu=0.01)
    run(14, 7, 5.5, None, "sh -c 'lost'")
    run(15, 7, 6.0 + lead, 6.200000007 + lead, f"/usr/libexec/gcc/cc1 /tmp/cc{rank:02d}x.c -o /tmp/cc{rank:02d}x.o")
    run(16, 7, 6.3 + lead, 6.4 + lead, f"/usr/bin/tool{rank:02d}", cpu=0.01)
    run(17, 7, 6.5, None, "sh -c 'gcc -c x.c'")
    run(17, 7, 6.51, 6.9, "gcc -c x.c")  # exec'd in place: one END for both images


def _cpu_samples(path, elements):
    """One sampled root per element at 0.05 cores from 0 to 20 s, beside a host with ~3.9 cores idle: all serial."""
    rows = [{"t": t, "host_busy_jiffies": t * 5, "host_total_jiffies": t * 400, "host_cores": 4} for t in (0, 20)]
    rows += [
        {"pid": 1, "root": f"root-{e}", "element": e, "t": t, "cpu_us": t * 50_000} for e in elements for t in (0, 20)
    ]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return str(path)


def _capture(tmp_path):
    """The log, the invocation and Plane 1 logs the correlation relabels it with, and CPU samples.

    `inv-k`/`inv-kb` are collapsed sandboxes the correlation names `ek.bst` - two each, so a relabelled element
    spans shards; `lit-*` keep their written `shared.bst`; `inv=none` and a pre-UX-56 line with no `inv` go to
    shard 0. `lit-*` also run `STRIPS` from stamp 0, and `spine-0`'s three processes start there too, each
    spine-led, so `spine0.bst` and `strips.bst` tie on count and only the order key's kind ranks them. `inv-3b`
    holds the trace's first start and last end; `hook-only`, alone in shard 1 of 6, has no spine record."""
    lines, invocations, plane1, rank = [], [], [], iter(range(2, 100))
    for k in range(4):
        for suffix, status in (("", "0"), ("b", "signal:9")):
            box = f"inv-{k}{suffix}"
            _sandbox(lines, box, "buildstream-build", status, next(rank))
            _process(lines, box, "buildstream-build", 19, 7, 7.0, 7.5, "/usr/bin/ld -o prog")  # e0-e3 tie
            invocations.append({"invocation_id": box, "started_at": T0 + 100 * k + 1 + (suffix == "b")})
        tag = f"[--:--:--][0000abcd][build:e{k}.bst]"
        plane1.append(f"[wrapper][{_stamp(T0 + 100 * k)}] INFO: {tag} START   Building")
        plane1.append(f"[wrapper][{_stamp(T0 + 100 * k + 50)}] INFO: {tag} SUCCESS Building")
    _process(lines, "inv-3b", "buildstream-build", 18, 1, -1.0, 30.0, "/usr/bin/dawn", cpu=0.01)
    for box, status in zip(STRIPS, ("2", "1", "signal:15")):
        _sandbox(lines, box, "shared.bst", status, next(rank))
        _process(lines, box, "strips.bst", 40, 2, 0.0, STRIPS[box], "strip libfoo.so")
    for pid, end in ((2, 0.9), (3, 0.95), (4, 0.99)):
        _process(lines, "spine-0", "spine0.bst", pid, 1, 0.0, end, "/usr/bin/ld -o a", spine=("0", 0.1))
    _sandbox(lines, "hook-only", "hook.bst", rank=next(rank), spine=False)
    _sandbox(lines, "none", "loose.bst", rank=0)
    _sandbox(lines, None, "old.bst", rank=1)
    lines.sort(key=lambda entry: entry[0])
    (tmp_path / "plane2.log").write_text("".join(text + "\n" for _, text in lines))
    (tmp_path / "invocations.jsonl").write_text("".join(json.dumps(i) + "\n" for i in invocations))
    (tmp_path / "build.log").write_text("\n".join(plane1) + "\n")
    samples = _cpu_samples(tmp_path / "cpu.jsonl", ("strips.bst", "shared.bst"))
    return str(tmp_path / "plane2.log"), str(tmp_path / "invocations.jsonl"), str(tmp_path / "build.log"), samples


class _InProcessPool:
    """`_Workers` without the processes: each shard's phases run here, every handoff pickled as a worker's is."""

    def __init__(self, path):
        self.path = path

    def start(self, job, shard=0, shards=1):
        return None if job == "opens" else tracer._FoldShard(self.path, shard, shards)

    @staticmethod
    def parsed(work):
        return pickle.loads(pickle.dumps(work.parse()))

    @staticmethod
    def share(value):
        return pickle.dumps(value)

    @staticmethod
    def send(work, shared):
        work.resolved = pickle.loads(shared)

    @staticmethod
    def result(work):
        return None if work is None else pickle.loads(pickle.dumps(work.fold(work.resolved)))

    def close(self):
        pass


def _report(monkeypatch, capture, shards, invocation_log, pool=_InProcessPool):
    """The report, and under `OPENS` the merged fold's opens coverage, which reaches it only with a project."""
    log, invocations, plane1, samples = capture
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: shards)
    if pool is not None:
        monkeypatch.setattr(tracer, "_Workers", pool)
    finish, opens = tracer._ElementOpensCoverage.finish, []
    monkeypatch.setattr(tracer._ElementOpensCoverage, "finish", lambda self: opens.append(finish(self)) or opens[-1])
    seen = dict(invocation_log_path=invocations, plane1_log_path=plane1) if invocation_log else {}
    report = tracer.load_and_summarize(log, cpu_samples_path=samples, **seen)
    return {**report, OPENS: json.loads(json.dumps(opens[-1]))}


@pytest.fixture
def capture(tmp_path):
    return _capture(tmp_path)


class TestEveryShardCountGivesTheSerialReport:
    @pytest.mark.parametrize("invocation_log", [True, False], ids=["invocation-log", "none"])
    @pytest.mark.parametrize("shards", [2, 3, 4, 5, 6, 7, 8])
    def test_the_bytes_match_as_built_and_sorted(self, capture, monkeypatch, shards, invocation_log):
        serial = _report(monkeypatch, capture, 1, invocation_log)
        report = _report(monkeypatch, capture, shards, invocation_log)
        assert json.dumps(report) == json.dumps(serial)
        assert json.dumps(report, sort_keys=True) == json.dumps(serial, sort_keys=True)

    def test_the_fixture_holds_each_hazard(self, capture, monkeypatch):
        serial = _report(monkeypatch, capture, 1, True)
        assert serial["invocation_correlation"]["relabelled_processes"] > 0
        assert {"e0.bst", "shared.bst", "loose.bst", "old.bst"} <= set(serial["by_element"])
        assert len(set(serial["by_element"].values())) < len(serial["by_element"]), "no tie in the counts"
        assert serial["configure_phase"]["configure_cpu_us"] > 0
        assert any(entry.get("blocked_us") for e in serial["binary_cost"].values() for entry in e["binaries"])
        deltas = [d["delta_us"] for d in serial["stream_coverage"]["cpu_disagreements"]]
        assert len(deltas) > len(set(deltas)), "no tie among the disagreements"
        assert list(serial["process_outcomes"]["per_element"]["shared.bst"]["statuses"]) == ["2", "1", "15"]
        strip = next(b for b in serial["binary_cost"]["strips.bst"]["binaries"] if b["binary"] == "strip")
        assert strip["wall_s"] == round(sum(int(round(s * 1e9)) for s in STRIPS.values()) / 1e9, 3) == 1.0
        owners = {e["element"]: e["serial_owners"] for e in serial["per_element_parallelism"]}
        assert [o["signature"] for o in owners["strips.bst"]] == ["strip libfoo.so"]
        counts = list(serial["by_element"].items())
        assert counts.index(("spine0.bst", 3)) == counts.index(("strips.bst", 3)) - 1
        assert serial["stream_coverage"]["exec_chains_collapsed"] == 14
        assert serial["wall_span_s"] == 31.0
        assert serial["peak_memory"]["per_element"]["e0.bst"]["peak_rss_kb"] == 17 * 10 + 1000 * 3
        jobs = {e["element"]: e["requested_jobs"] for e in serial["per_element_parallelism"]}
        assert jobs["e0.bst"] == 5 and jobs["shared.bst"] == 14
        found = {f["signature"]: f for f in serial["redundant_operations"]}
        assert "/tmp/cc13x.c" in found["/usr/libexec/gcc/cc1 /tmp/<tmp> -o /tmp/<tmp>"]["example_cmd"]
        assert found["/usr/libexec/gcc/cc1 /tmp/<tmp> -o /tmp/<tmp>"]["total_duration_s"] == 14 * 0.200000007
        assert found["/usr/bin/ld -o prog"]["worst_element"] == "e0.bst", "a tie, first seen"
        assert serial[OPENS]["hook.bst"]["spine_only"] == 0 and serial[OPENS]["spine0.bst"]["processes"] == 3
        spined = {tracer._shard_of_sandbox(box, 6) for box in [f"inv-{k}{s}" for k in range(4) for s in ("", "b")]}
        spined |= {tracer._shard_of_sandbox(box, 6) for box in (*STRIPS, "spine-0", None)}
        assert tracer._shard_of_sandbox("hook-only", 6) not in spined, "a shard with no spine record"
        for shards in (4, 8):
            routes = {tracer._shard_of_sandbox(box, shards) for box in ("inv-0", "inv-0b")}
            assert len(routes) == 2 or shards == 8, "a relabelled element must span shards"
            assert len({tracer._shard_of_sandbox(box, shards) for box in STRIPS}) > 1


def test_worker_processes_give_the_serial_report_run_after_run(capture, monkeypatch):
    serial = json.dumps(_report(monkeypatch, capture, 1, True, pool=None))
    for shards in (2, 5, 5):
        assert json.dumps(_report(monkeypatch, capture, shards, True, pool=None)) == serial, shards


def test_a_sandbox_routes_as_its_parsed_pairing_key(capture):
    """Every parsed START/END line's shard is its `_pair_key` sandbox's, `inv=none` and no `inv` both shard 0."""
    with open(capture[0]) as handle:
        lines = [line for line in handle if line.startswith(("START ", "END "))]
    lines += [
        "START pid=1 ppid=0 ts=1.0 inv=bare cmd=cc\n",
        "START pid=1 ppid=0 ts=1.0 element=e.bst inv=last\n",
        "START pid=1 ppid=0 ts=1.0 element=e.bst src=spine inv=late cmd=cc\n",
        "START pid=1 ppid=0 ts=1.0 src=spine inv=late cmd=cc\n",
        "START pid=1 ppid=0 ts=1.0 element=e.bst inv=x cmd=cc inv=y\n",
        "END pid=1 ppid=0 ts=1.0 element=e.bst cmd=a inv=y b\n",
    ]
    routed = 0
    for shards in (2, 3, 5, 8):
        for line in lines:
            events = list(tracer.stream_trace_events([line]))
            if not events:
                continue
            sandbox = events[0].get("invocation")
            want = 0 if sandbox is None else zlib.crc32(sandbox.encode()) % shards
            assert tracer._route(line, shards) == want, line
            assert tracer._pair_key(events[0])[0] == (sandbox or events[0]["element"])
            routed += 1
    assert routed > 4 * 200


#: The fields UX-1439 re-baselined: seconds summed in integer nanoseconds or with `math.fsum`; a rounded one may move
#: by one unit of its last place, at a rounding boundary, and every other leaf of the report is unchanged.
REBASELINED = {
    r"redundant_operations\[\]\.(total_duration_s|max_element_duration_s)": None,
    r"binary_cost\..+\.single_process_costs\[\]\.wall_s": None,
    r"binary_cost\..+\.by_cpu\[\]\.wall_s": 1,
    r"binary_cost\..+\.binaries\[\]\.wall_s": 3,
    r"per_element_parallelism\[\]\.(work_process_lifetime_s|observed_process_concurrency"
    r"|observed_process_concurrency_in_serial)": None,
    r"per_element_parallelism\[\]\.serial_owners\[\]\.wall_s": None,
}


#: Lists ranked by a re-baselined figure, most first: `(identity, figure)`. Exact sums can tie where the floats
#: did not, so such a list may reorder - only among entries whose new figures tie.
RANKED = {"redundant_operations": ("signature", "max_element_duration_s"), "serial_owners": ("signature", "wall_s")}


def _in_old_order(before, after):
    """`after` with each `RANKED` list put in `before`'s order, once that order is shown to rank `after` too."""
    if isinstance(before, dict):
        for key, inner in before.items():
            if key in RANKED and isinstance(inner, list):
                identity, figure = RANKED[key]
                by_id = {entry[identity]: entry for entry in after[key]}
                assert sorted(by_id) == sorted(entry[identity] for entry in inner), key
                reordered = [by_id[entry[identity]] for entry in inner]
                figures = [entry[figure] for entry in reordered]
                assert figures == sorted(figures, reverse=True), f"{key} reordered beyond a tie"
                after[key] = reordered
            if key in after:
                _in_old_order(inner, after[key])
    elif isinstance(before, list) and isinstance(after, list):
        for old, new in zip(before, after):
            _in_old_order(old, new)


def _leaves(value, path=""):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from _leaves(inner, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for inner in value:
            yield from _leaves(inner, f"{path}[]")
    else:
        yield path, value


def test_the_serial_report_is_the_rebaselined_one(capture, monkeypatch):
    """Exact, every rounded field included: what the shards must equal is itself pinned."""
    assert json.dumps(_report(monkeypatch, capture, 1, True), sort_keys=True, indent=1) + "\n" == REPORT.read_text()


_LATER = ("kernel_cpu_us", "missed_cpu_us", "left_cpu_us", "forks_cpu_us")


def test_the_rebaseline_moved_only_the_summed_seconds(capture, monkeypatch):
    """Against the serial report of `190339bc`, before the fold sharded, on this fixture."""
    before = json.loads(PRE_REBASELINE.read_text())
    after = json.loads(json.dumps(_report(monkeypatch, capture, 1, True), sort_keys=True))
    del after[OPENS]
    del after["compile_cost_by_subtree"]  # UX-1573: a block added after the re-baseline
    for block in (
        after["cpu_time"],
        *after["cpu_time"]["per_element"].values(),
    ):  # UX-2283, UX-4320, UX-4321: so are these
        for key in [key for key in block if "runq" in key or key in _LATER]:
            del block[key]
    for key in [
        key for key in after["peak_memory"] if "job_sizes" in key or key == "unsized_binaries"
    ]:  # UX-3042: and these
        del after["peak_memory"][key]
    _in_old_order(before, after)
    old, new = list(_leaves(before)), list(_leaves(after))
    assert [path for path, _ in old] == [path for path, _ in new]
    moved = set()
    for (path, was), (_, now) in zip(old, new):
        if was == now:
            continue
        rule = [places for pattern, places in REBASELINED.items() if re.fullmatch(pattern, path)]
        assert rule, f"{path}: {was} -> {now}"
        bound = 10.0 ** -rule[0] if rule[0] is not None else 1e-9 * max(abs(was), abs(now))
        assert math.isclose(was, now, rel_tol=0, abs_tol=bound * (1 + 1e-9)), f"{path}: {was} -> {now}"
        moved.add(path)
    assert "binary_cost.strips.bst.binaries[].wall_s" in moved, "the boundary case did not move"


def test_an_unwritable_shared_file_releases_the_workers_and_folds_their_shards_here(capture, monkeypatch):
    """ENOSPC on `resolved.pickle` alone: the serial report, and every waiting worker exited of itself, none killed."""
    serial = json.dumps(_report(monkeypatch, capture, 1, True, pool=None))
    real_open, refused, pools = open, [], []

    def full_disk(path, mode="r", *args, **kwargs):
        if str(path).endswith("resolved.pickle") and "w" in mode:
            refused.append(path)
            raise OSError(errno.ENOSPC, "No space left on device", path)
        return real_open(path, mode, *args, **kwargs)

    class Watched(tracer._Workers):
        def close(self):
            pools.append([proc.poll() for proc in self._running])
            super().close()

    monkeypatch.setattr(tracer, "open", full_disk, raising=False)
    assert json.dumps(_report(monkeypatch, capture, 2, True, pool=Watched)) == serial
    assert refused, "the shared file was never written"
    assert pools == [[0, 1, 1]], "the opens worker, then each fold worker released, not killed at close"


def _one_sandbox(path, processes=400, sandboxes=1):
    """The review's skewed shape, small: one sandbox, distinct pids, a START/END pair each, one repeated `as`.

    With several `sandboxes` they run one after another, so a log's first window holds only the first."""
    lines, each = [], processes // sandboxes
    for pid in range(2, processes + 2):
        box = "inv-only" if sandboxes == 1 else f"inv-{(pid - 2) // each}"
        _process(lines, box, "buildstream-build", pid, 1, pid * 0.01, pid * 0.01 + 0.005, "as -o x.o x.s")
    lines.sort(key=lambda entry: entry[0])
    path.write_text("".join(text + "\n" for _, text in lines))
    return str(path)


class TestADominantSandboxParsesSerially:
    """Sandbox shards cannot split one sandbox: past `PARALLEL_PARSE_MAX_SHARE` the pool is never started."""

    @pytest.fixture(autouse=True, params=[64 * 1024, 512], ids=["whole-file", "windows"])
    def _four_cpus_and_a_large_log(self, request, monkeypatch):
        monkeypatch.setattr(tracer, "PARALLEL_PARSE_MIN_BYTES", 0)
        monkeypatch.setattr(tracer, "usable_cpus", lambda: 4)
        monkeypatch.setattr(tracer, "_SAMPLE_BYTES", request.param)
        monkeypatch.setenv("BGA_NO_PROGRESS", "1")

    def test_one_sandbox_runs_the_serial_path_and_gives_the_sharded_report(self, tmp_path, monkeypatch):
        log = _one_sandbox(tmp_path / "skew.log")
        pools = []
        monkeypatch.setattr(tracer, "_Workers", lambda path: pools.append(path) or _InProcessPool(path))
        progress.reset_ledger()
        with progress.timed("Plane 2 report"):
            report = json.dumps(tracer.load_and_summarize(log))
        records = next(p for p in progress.ledger()["phases"][0]["parts"] if p["name"] == "records")
        assert pools == [] and records["workers"] == 1
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 4)
        assert json.dumps(tracer.load_and_summarize(log)) == report
        assert pools, "the forced shards never ran"

    def test_many_sandboxes_keep_their_shards(self, capture, tmp_path):
        assert tracer.parallel_workers(capture[0]) == 4
        assert tracer.parallel_workers(_one_sandbox(tmp_path / "in-turn.log", sandboxes=16)) == 4


class TestAGzippedLogIsInflatedOnceAndSampled:
    """A gzip cannot be sampled in place: it is inflated once into the shard scratch, sampled, and read from there."""

    @pytest.fixture(autouse=True)
    def _four_cpus_and_a_large_log(self, monkeypatch):
        monkeypatch.setattr(tracer, "PARALLEL_PARSE_MIN_BYTES", 0)
        monkeypatch.setattr(tracer, "usable_cpus", lambda: 4)
        monkeypatch.setenv("BGA_NO_PROGRESS", "1")

    @staticmethod
    def _run(log, monkeypatch):
        """The report, the `records` part, and each worker's job with the log it was given."""
        started = []

        class Watched(tracer._Workers):
            def start(self, job, shard=0, shards=1):
                started.append((job, self.path))
                return super().start(job, shard, shards)

        monkeypatch.setattr(tracer, "_Workers", Watched)
        progress.reset_ledger()
        with progress.timed("Plane 2 report"):
            report = json.dumps(tracer.load_and_summarize(log))
        records = next(p for p in progress.ledger()["phases"][0]["parts"] if p["name"] == "records")
        return report, records, started

    @staticmethod
    def _gzipped(plain):
        packed = plain + ".gz"
        with open(plain, "rb") as source, gzip.open(packed, "wb") as out:
            out.write(source.read())
        return packed

    def test_one_sandbox_starts_no_worker_and_gives_the_serial_report(self, tmp_path, monkeypatch):
        log = self._gzipped(_one_sandbox(tmp_path / "skew.log"))
        report, records, started = self._run(log, monkeypatch)
        assert started == [] and records["workers"] == 1
        assert sorted(p.name for p in tmp_path.iterdir()) == ["skew.log", "skew.log.gz"], "the scratch stayed"
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 1)
        assert json.dumps(tracer.load_and_summarize(log)) == report

    def test_many_sandboxes_shard_over_the_inflated_copy(self, capture, monkeypatch):
        log = self._gzipped(capture[0])
        report, records, started = self._run(log, monkeypatch)
        assert records["workers"] == 4 and len(started) == 5
        assert all(path.endswith("plane2.log") and not path.startswith(log) for _job, path in started)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 1)
        assert json.dumps(tracer.load_and_summarize(log)) == report

    def test_a_failed_inflation_reads_the_gzip_as_before(self, capture, monkeypatch):
        log = self._gzipped(capture[0])

        def full_disk(source, out, length=0):
            out.write(source.read(100))
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(tracer.shutil, "copyfileobj", full_disk)
        report, records, started = self._run(log, monkeypatch)
        assert records["workers"] == 4 and {path for _job, path in started} == {log}
        assert not [p for p in pathlib.Path(log).parent.iterdir() if p.name.startswith(".bga-shards-")]
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 1)
        assert json.dumps(tracer.load_and_summarize(log)) == report
