"""UX-1432: the Plane 2 records are parsed and paired in shards - by pid, then
by sandbox (UX-1439) - each a process of its own on a large log, and the result
is the one-pass result.

3,335 elements, 248,545 processes, spine on, four cores: the report
26.0 s -> 15.5 s, its sorted-key sha256 unchanged.
"""

import heapq
import itertools
import json
import pickle
import random

import pytest

from tools import bst_native_build_tracer as tracer
from tools.native_trace import source_subtree

MAKES = "shared/make.bst"
#: UX-1577 review: built in sandbox `inv-7` alone, never shard 0 at 2, 3 or 5 shards - the merge's first-seen branch.
ONCE, ONCE_BOX = "shared/once.bst", 7


CC1PLUS = "/usr/libexec/gcc/cc1plus"
#: UX-1573: two subtrees, a `..`, one basename twice, a relative input, a cut argv, a pathless one, an exec chain
#: from the driver and a compiler that never ends: `(input, argv=, fault)`.
_PROPERS = (
    ("/src/llvm/lib/a.cpp", "whole", None),
    ("/src/clang/lib/a.cpp", None, None),
    ("/src/llvm/build/../tools/t.cpp", "whole", "chain"),
    ("rel/r.cpp", None, None),
    ("/src/llvm/lib/cut.cpp", "cut", None),
    ("-", None, None),
    ("/src/clang/tools/o.cpp", None, "open"),
)


_CLANGS = (
    (720, 2, "/usr/bin/clang++ -c -MD /src/llvm/lib/d.cpp -o d.o", 0.004),
    (721, 2, "/usr/bin/clang-18 -c /src/clang/lib/k.cpp -o k.o", 0.0001),
    (722, 721, "/usr/bin/clang -cc1 -triple x86_64 -main-file-name k.cpp -x c++ /src/clang/lib/k.cpp", 0.002),
)


def _log(path, seed=3, sandboxes=12, processes=60, makes=False):
    """Every pairing class: exec chains, a reused pid under a new parent, ENDs
    with no START from either stream, processes still open at the end, both
    streams, `inv=none`, OPENS blocks, a multi-line command and equal stamps.
    `makes`: each sandbox also runs a 3 s `make -j1` (odd) or `make -j4` (even) of `MAKES`, and `inv-7` a 3 s
    `make -j1` of `ONCE`, each `-j1` over a `strip` child (UX-1577)."""
    rnd = random.Random(seed)
    lines = []
    for box in range(sandboxes):
        inv = "none" if box == 3 else f"inv-{box}"
        built = [(MAKES, box * 10 + 1.0, f"make -j{1 if box % 2 else 4} install", 600)] if makes else []
        if makes and box == ONCE_BOX:
            built.append((ONCE, box * 10 + 5.0, "make -j1", 601))
        for owner, t0, cmd, pid in built:
            head = f"pid={pid} ppid=1 element={owner} inv={inv}"
            lines.append((t0, f"START {head.replace(' element', f' ts={t0:.6f} element')} cmd={cmd}"))
            end = f"END {head.replace(' element', f' ts={t0 + 3:.6f} element')} exit=0 utime=0.1 stime=0.0 cmd={cmd}"
            lines.append((t0 + 3, end))
            if "-j1" in cmd:  # the stretch's owner; a -j4 has none, so a shard's rows are not another's
                child = f"pid={pid + 10} ppid={pid} ts={{:.6f}} element={owner} inv={inv}"
                lines += [
                    (t0, f"START {child.format(t0)} cmd=strip a.so"),
                    (t0 + 3, f"END {child.format(t0 + 3)} cmd=strip a.so"),
                ]
        element = f"layer{box % 3}/e{box}.bst"
        for n in range(processes):
            pid = 2 + n % 23  # reused within the sandbox
            ppid = 1 if n % 7 else 2
            t0 = round(box * 10 + n * 0.5 + rnd.choice((0, 0, 0.25)), 6)  # equal stamps on purpose
            head = f"pid={pid} ppid={ppid} ts={t0:.6f} element={element} inv={inv}"
            for src in ("hook", "spine") if n % 5 else ("hook",):
                lines.append((t0, f"START {head} src={src} cmd=/usr/bin/cc -c u{n}.c"))
                if n % 11 == 0:
                    lines.append((t0 + 0.01, f"START {head} src={src} cmd=/usr/bin/cc1 u{n}.c"))  # exec chain
                if n % 13 == 4:
                    continue  # never ends
                end = (
                    f"END pid={pid} ppid={ppid} ts={t0 + 0.2:.6f} element={element} inv={inv} src={src} "
                    f"exit=0 utime=0.1 stime=0.0 maxrss_kb={1000 + n} cmd=/usr/bin/cc -c u{n}.c"
                )
                lines.append((t0 + 0.2, end))
            if n % 9 == 0:
                lines.append((t0 + 0.3, f"OPENS pid={pid} element={element} inv={inv} unique=2 dropped=0"))
                lines.append((t0 + 0.3, f"/usr/include/h{n}.h\n/buildstream/{element}/u{n}.c"))
            if n % 17 == 0:
                lines.append(
                    (
                        t0 + 0.1,
                        f"END pid=900 ppid=1 ts={t0 + 0.1:.6f} element={element} inv={inv} src=spine exit=0 cmd=sh",
                    )
                )
                lines.append((t0 + 0.1, f"END pid=901 ppid=1 ts={t0 + 0.1:.6f} element={element} inv={inv} cmd=sh"))
        lines.append(
            (box * 10.0, f"START pid=99 ppid=1 ts={box * 10.0:.6f} element={element} inv={inv} cmd=sh -c 'a\nb'")
        )
        for k, (source, argv, fault) in enumerate(_PROPERS):  # UX-1573: the compiler proper, under the faults above
            t0, cmd = box * 10 + 0.05 * k, f"{CC1PLUS} -quiet {source} -dumpbase u.cpp -o /tmp/cc{k}.s"
            cpu = f"utime={0.001 * (box + 1) * (k + 1):.6f} stime=0.000001"
            for src in ("hook", "spine") if k % 2 else ("hook",):  # a spine-led entry keys on the spine's argv
                frame = f" argv={argv}" if argv and src == "hook" else ""
                head = f"pid={700 + k} ppid=2 ts={{:.6f}} element={element} inv={inv} src={src}"
                if fault == "chain":
                    lines.append((t0 - 0.01, f"START {head.format(t0 - 0.01)} cmd=/usr/bin/g++ -c {source}"))
                lines.append((t0, f"START {head.format(t0)}{frame} cmd={cmd}"))
                if fault != "open":
                    lines.append((t0 + 0.4, f"END {head.format(t0 + 0.4)} exit=0 {cpu}{frame} cmd={cmd}"))
        for pid, ppid, cmd, cpu in _CLANGS:  # an in-process clang, and a driver whose `-cc1` child holds its CPU
            t0, end = box * 10 + 0.5 + (pid - 720) * 0.01, box * 10 + 0.9 - (pid - 720) * 0.01
            head = f"pid={pid} ppid={ppid} ts={{:.6f}} element={element} inv={inv}"
            lines.append((t0, f"START {head.format(t0)} cmd={cmd}"))
            lines.append((end, f"END {head.format(end)} exit=0 utime={cpu * (box + 1):.6f} stime=0.0 cmd={cmd}"))
    lines.sort(key=lambda entry: entry[0])
    path.write_text("".join(text + "\n" for _, text in lines))
    return str(path)


def _serial(path):
    """The one-pass shape this row replaced: stream, pair, pack."""
    counts = {}
    with open(path) as handle:
        records = tracer.PackedRecords.of(tracer.stream_records(tracer.stream_trace_events(handle), counts))
    return list(records.merged()), counts


def _sharded(path, shards):
    """The shards as a worker hands them back, merged on each entry's order key (UX-1436, UX-1439)."""
    stores, durations, counts = [], tracer._SandboxDurations(), {"fork_only": 0, "unmatched": 0}
    for shard in range(shards):
        part, part_durations, part_counts, _ = pickle.loads(pickle.dumps(tracer.shard_records(path, shard, shards)))
        stores.append(part)
        durations.merge(part_durations)
        counts = {key: counts[key] + part_counts[key] for key in counts}
    keyed = [
        zip(map(store.order_key, range(len(store))), itertools.repeat(n), range(len(store)))
        for n, store in enumerate(stores)
    ]
    return [stores[n].record(i) for _key, n, i in heapq.merge(*keyed)], counts


@pytest.fixture
def log(tmp_path):
    return _log(tmp_path / "plane2.log")


class TestShardsAreTheOnePassResult:
    @pytest.mark.parametrize("shards", [1, 2, 3, 5, 8])
    def test_every_shard_count_gives_the_same_records_and_counts(self, log, shards):
        records, counts = _sharded(log, shards)
        want, want_counts = _serial(log)
        assert counts == want_counts
        assert counts["fork_only"] and counts["unmatched"], "the log lost its orphan ENDs"
        assert any(r["open"] for r in want) and any(r.get("exec_chain", 1) > 1 for r in want)
        assert records == want

    def test_equal_stamps_keep_the_log_order(self, tmp_path):
        """The tie-break is the record's place in the log, not the shard's."""
        log = _log(tmp_path / "ties.log", seed=11)
        starts = [r["start_ts"] for r in _serial(log)[0]]
        assert len(starts) != len(set(starts)), "no equal stamps to order"
        assert _sharded(log, 4)[0] == _serial(log)[0]

    def test_worker_processes_give_the_same_report(self, log, monkeypatch):
        serial = tracer.load_and_summarize(log)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
        started = []
        real_start = tracer._Workers.start
        monkeypatch.setattr(tracer._Workers, "start", lambda self, *a: started.append(a) or real_start(self, *a))
        assert tracer.load_and_summarize(log) == serial
        assert sorted(job for job, *_ in started) == ["fold", "fold", "fold", "opens"]

    @pytest.mark.parametrize("collapsed", [False, True], ids=["per-sandbox", "one-element"])
    @pytest.mark.parametrize("shards", [2, 3, 5])
    def test_the_subtree_split_is_one_shards_and_conserves(self, log, shards, collapsed):
        """UX-1573: N shards' split is one shard's, and each element's parts sum to its compiler-proper CPU.
        `one-element` relabels every named sandbox to `all.bst`, so one element's directories meet in every shard."""
        resolved = {f"inv-{box}": "all.bst" for box in range(12)} if collapsed else {}

        def folded(count):
            parts = []
            for shard in range(count):
                work = tracer._FoldShard(log, shard, count)
                work.parse()
                parts.append(pickle.loads(pickle.dumps(work.fold(resolved))))
            return tracer.Plane2Fold.merge(parts).report()

        serial = folded(1)
        assert folded(shards)["compile_cost_by_subtree"] == serial["compile_cost_by_subtree"]
        blocks = serial["compile_cost_by_subtree"]
        assert len(blocks) == (2 if collapsed else 12)
        for element, block in blocks.items():
            assert source_subtree.invariant_holds(block), element
            rows = {r["binary"]: r["cpu_us"] for r in serial["binary_cost"][element]["binaries"]}
            proper = sum(rows.get(name, 0) for name in ("cc1", "cc1plus", "clang", "clang++"))  # not clang-18
            assert block["compiler_cpu_us"] == proper, element
            assert all(block["unkeyed"][reason] for reason in ("relative", "argv_cut", "pathless")), block
            boxes = 11 if collapsed and element == "all.bst" else 1
            depth_2 = [(r["subtree"], r["processes"]) for r in block["depth_2"]]
            # the in-process clang++ joins llvm/lib; clang-18, whose -cc1 child is counted, does not join clang/lib
            assert depth_2 == [
                ("llvm/lib", 2 * boxes),
                ("clang/lib", 2 * boxes),
                ("llvm/tools", boxes),
                ("clang/tools", boxes),
            ]

    def test_a_failed_worker_is_done_in_process(self, log, monkeypatch):
        serial = tracer.load_and_summarize(log)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 2)
        monkeypatch.setattr(tracer._Workers, "result", staticmethod(lambda started: (started[0].wait(), None)[1]))
        assert tracer.load_and_summarize(log) == serial


def _samples(path):
    """`MAKES` and `ONCE` sampled at half a core beside three idle host cores, every 2 s from 0 to 130 s: all serial."""
    stamps = range(0, 132, 2)
    rows = [{"t": t, "host_busy_jiffies": t * 100, "host_total_jiffies": t * 400, "host_cores": 4} for t in stamps]
    for root, element in (("root-m", MAKES), ("root-o", ONCE)):
        rows += [{"pid": 1, "root": root, "element": element, "t": t, "cpu_us": t * 500_000} for t in stamps]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return str(path)


class TestTheJobsIntervalsAreTheOnePassOnes:
    def test_every_worker_count_gives_the_serial_j1_cover(self, tmp_path, monkeypatch):
        """UX-1577: each shard keeps its sandboxes' make -jN intervals, and the merge is the one-pass union."""
        log, samples = _log(tmp_path / "makes.log", makes=True), _samples(tmp_path / "cpu.jsonl")
        serial = tracer.load_and_summarize(log, cpu_samples_path=samples)
        (row,) = [row for row in serial["per_element_parallelism"] if row["element"] == MAKES]
        assert row["serial_wall_s"] == pytest.approx(113.0) and row["requested_jobs"] == 4, row
        assert row["serial_wall_under_jobs_one_s"] == pytest.approx(6 * 3.0), row
        (once,) = [row for row in serial["per_element_parallelism"] if row["element"] == ONCE]
        assert once["serial_wall_under_jobs_one_s"] == pytest.approx(3.0), once
        for workers in (2, 3, 5):
            assert len({tracer._shard_of_sandbox(f"inv-{box}", workers) for box in (1, 5, 7, 9, 11)}) > 1
            assert tracer._shard_of_sandbox(f"inv-{ONCE_BOX}", workers) != 0
            monkeypatch.setattr(tracer, "parallel_workers", lambda path, n=workers: n)
            assert tracer.load_and_summarize(log, cpu_samples_path=samples) == serial, workers


class TestTheShardRule:
    def test_one_pairing_key_is_one_shard(self, log):
        """`_pair_key` holds the sandbox, so every event of one process lands together (UX-1439)."""
        with open(log) as handle:
            events = [line for line in handle if line.startswith(("START ", "END "))]
        by_key = {}
        for line in events:
            event = next(tracer.stream_trace_events([line]))
            by_key.setdefault(tracer._pair_key(event), set()).add(tracer._route(line, 5))
        assert all(len(shards) == 1 for shards in by_key.values())
        assert len(set(itertools.chain.from_iterable(by_key.values()))) == 5

    def test_a_small_log_stays_in_process(self, log):
        assert tracer.parallel_workers(log) == 1


class TestAStoreTakesAnotherStoresRecords:
    def test_shapes_met_in_another_order_are_mapped(self):
        first = {"pid": 1, "start_ts": 1.0, "cmd": "cc", "src": "hook"}
        second = {"pid": 2, "start_ts": 2.0, "cmd": "ld", "src": "spine", "exit_status": "0", "big": 1 << 70}
        ours = tracer.PackedRecords.of([first, second])
        theirs = pickle.loads(pickle.dumps(tracer.PackedRecords.of([second, first, second])))
        ours.extend(theirs)
        assert [ours.record(i) for i in range(len(ours))] == [first, second, second, first, second]


class TestTheWorkersAreTheInstalledModule:
    def test_a_wheel_layout_worker_returns_its_shard(self, log, tmp_path):
        """Installed, the module is `bga._tools.bst_native_build_tracer` and `tools.` does not import."""
        import os
        import pathlib
        import subprocess
        import sys

        repo = pathlib.Path(tracer.__file__).resolve().parent.parent
        site = tmp_path / "site"
        (site / "bga").mkdir(parents=True)
        for entry in (repo / "bga").iterdir():
            (site / "bga" / entry.name).symlink_to(entry)
        (site / "bga" / "_tools").symlink_to(repo / "tools")
        probe = (
            "import sys\n"
            "from bga._tools import bst_native_build_tracer as t\n"
            "pool = t._Workers(sys.argv[1])\n"
            "try:\n"
            "    job = pool.start('fold', 0, 2)\n"
            "    pool.parsed(job)\n"
            "    pool.send(job, pool.share({}))\n"
            "    part = pool.result(job)\n"
            "finally:\n"
            "    pool.close()\n"
            "print(pool.module, part is not None and part.count > 0)\n"
        )
        env = dict(os.environ, PYTHONPATH=str(site))
        done = subprocess.run(
            [sys.executable, "-P", "-c", probe, log], cwd=tmp_path, env=env, capture_output=True, text=True, check=False
        )
        assert done.stdout.split() == ["bga._tools.bst_native_build_tracer", "True"], done.stderr[-2000:]


def _cgroup(tmp_path, membership, quotas):
    """A v2 hierarchy at `tmp_path/cg`: `quotas` maps a cgroup path to its `cpu.max`."""
    root = tmp_path / "cg"
    for path, quota in quotas.items():
        directory = root / path.strip("/")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "cpu.max").write_text(quota + "\n")
    self_cgroup = tmp_path / "self.cgroup"
    self_cgroup.write_text(f"0::{membership}\n")
    return str(root), str(self_cgroup)


class TestThePoolIsTheUsableCpus:
    @pytest.fixture(autouse=True)
    def _a_large_log(self, monkeypatch):
        monkeypatch.setattr(tracer, "PARALLEL_PARSE_MIN_BYTES", 0)

    def _point(self, monkeypatch, root, self_cgroup, cpus):
        monkeypatch.setattr(tracer.os, "sched_getaffinity", lambda pid: set(range(cpus)), raising=False)
        monkeypatch.setattr(tracer, "CGROUP_ROOT", root)
        monkeypatch.setattr(tracer, "SELF_CGROUP", self_cgroup)

    def test_one_allowed_cpu_stays_serial(self, log, monkeypatch, tmp_path):
        monkeypatch.setattr(tracer.os, "cpu_count", lambda: 9)
        self._point(monkeypatch, str(tmp_path / "none"), str(tmp_path / "none"), 1)
        assert tracer.parallel_workers(log) == 1

    def test_a_container_root_quota_caps_the_pool(self, log, monkeypatch, tmp_path):
        self._point(monkeypatch, *_cgroup(tmp_path, "/", {"/": "250000 100000"}), 9)
        assert tracer.parallel_workers(log) == 2

    def test_a_parent_slice_quota_caps_a_service_that_says_max(self, log, monkeypatch, tmp_path):
        quotas = {"/": "max 100000", "/build.slice": "100000 100000", "/build.slice/runner.service": "max 100000"}
        self._point(monkeypatch, *_cgroup(tmp_path, "/build.slice/runner.service", quotas), 8)
        assert tracer.parallel_workers(log) == 1

    def test_no_quota_anywhere_is_the_affinity_up_to_the_cap(self, log, monkeypatch, tmp_path):
        self._point(monkeypatch, *_cgroup(tmp_path, "/a", {"/": "max 100000", "/a": "max 100000"}), 9)
        assert tracer.parallel_workers(log) == 8


class TestAWorkerThatCannotStart:
    def test_a_refused_launch_is_parsed_in_process(self, log, monkeypatch):
        serial = tracer.load_and_summarize(log)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)

        def refused(*args, **kwargs):
            raise BlockingIOError(11, "Resource temporarily unavailable")

        passes = []
        real_shard = tracer.shard_records
        monkeypatch.setattr(tracer.subprocess, "Popen", refused)
        monkeypatch.setattr(tracer, "shard_records", lambda *a, **k: passes.append(a[1:]) or real_shard(*a, **k))
        assert tracer.load_and_summarize(log) == serial
        assert passes == [()], f"{len(passes)} passes over the log where one does"

    def test_a_partly_started_batch_reads_only_the_refused_shards(self, log, monkeypatch):
        serial = tracer.load_and_summarize(log)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
        real_start, passes = tracer._Workers.start, []
        real_shard = tracer.shard_records
        monkeypatch.setattr(
            tracer._Workers,
            "start",
            lambda self, job, shard=0, shards=1: None if shard == 1 else real_start(self, job, shard, shards),
        )
        monkeypatch.setattr(tracer, "shard_records", lambda *a: passes.append(a[1:]) or real_shard(*a))
        assert tracer.load_and_summarize(log) == serial
        assert passes == [(1, 3)], passes


class TestTheStoreDiesBeforeTheOpens:
    @pytest.mark.parametrize("workers", [1, 2])
    def test_no_packed_store_is_alive_at_the_report(self, log, monkeypatch, workers):
        import weakref

        refs, alive = [], []
        real_parse, real_report = tracer.parse_records, tracer.Plane2Fold.report

        def parse(*args, **kwargs):
            result = real_parse(*args, **kwargs)
            refs.append(weakref.ref(result[0]))
            return result

        def report(self, *args, **kwargs):
            alive.append(refs[-1]() is not None)
            return real_report(self, *args, **kwargs)

        monkeypatch.setattr(tracer, "parallel_workers", lambda path: workers)
        monkeypatch.setattr(tracer, "parse_records", parse)
        monkeypatch.setattr(tracer.Plane2Fold, "report", report)
        tracer.load_and_summarize(log)
        assert alive == [False]
