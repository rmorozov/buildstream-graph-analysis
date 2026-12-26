"""UX-3041: the sizes of a capture's jobs give the pool's ceiling and slot size, and the pool they leave holds any of the jobs."""

import random
from types import SimpleNamespace

import pytest

from bga import cli, findings, slot_memory
from tests.unit.test_the_patched_pool_fits_the_memory import World
from tools import bst_native_build_tracer as tracer
from tools.native_trace import slot_memory as recorded

GB = 1 << 30
KB = 1 << 20  # a GiB in KiB


def _process(pid, ppid, binary, size=None, children=None, sandbox="1", **more):
    """A record; sizes in GiB, None for a process that left none."""
    sizes = {"max_rss_kb": size, "children_max_rss_kb": children}
    sizes = {key: int(value * KB) for key, value in sizes.items() if value is not None}
    return {"pid": pid, "ppid": ppid, "invocation": sandbox, "cmd": f"/usr/bin/{binary}"} | sizes | more


def _rows(*jobs):
    """The rows of `(GiB, binary, how many)` jobs."""
    fold = recorded.SlotMemory()
    for size, binary, count in jobs:
        for _ in range(count):
            fold.add(_process(2, 1, binary, size, 0), binary)
    return fold.report_keys().get("job_sizes")


#: What was recorded; the largest job seen before the lull.
MIXES = {
    "one 30 GiB job after a 5 GiB one": ([(5, "ld", 1), (30, "ld", 1), (3.5, "cc1plus", 40)], 5),
    "two 20 GiB jobs after one": ([(20, "ld", 2), (3.9, "cc1plus", 40)], 20),
    "compiles, then a 30 GiB link": ([(30, "ld", 1), (3.5, "cc1plus", 40)], 3.5),
    "24 links of 6.5 GiB": ([(6.5, "ld", 24), (0.8, "cc1plus", 200)], 6.5),
}


@pytest.mark.parametrize("mix", MIXES)
def test_the_advised_flags_leave_a_pool_the_recorded_jobs_fit(tmp_path, mix):
    """The ceiling holds the largest jobs though none was seen; the slot size keeps the pool at it once one was."""
    jobs, seen = MIXES[mix]
    advice = slot_memory.advise(_rows(*jobs), 118 * GB, 32)
    fit = advice["jobs_that_fit"]
    assert sum(sorted((size for size, _b, count in jobs for _ in range(count)), reverse=True)[:fit]) <= 118
    world = World(tmp_path, fit, fit - 1, 118 * GB, slot_bytes=advice["slot_memory_bytes"])
    world.build("e0.bst", 100, 4096, seen * GB)
    assert max(pool for pool in range(fit) if not world.gate.over(pool)) == fit - 1


@pytest.mark.parametrize(
    ("jobs", "memory", "slots", "expected"),
    [
        ([], 118, 32, None),
        ([(0.4, "cc1plus", 40)], 8, 32, None),  # under the floor: no reason to narrow
        ([(3, "cc1plus", 40)], 118, 32, None),  # every slot fits at the largest
        ([(5, "cc1plus", 40)], 166, 32, None),  # the default's 4 GiB leaves them too
        ([(20, "ld", 1)], 16, 8, None),  # a job past the memory has no pool that holds it
        ([(15.5, "ld", 1)], 16, 8, None),  # and none within the reserve
        ([(16, "ld", 1), (0.8, "cc1plus", 40)], 28, 16, 14),
        ([(16, "ld", 1), (0.8, "cc1plus", 4)], 28, 16, 16),  # no more than five exist; the rest are small
        ([(16, "ld", 1)], 20, 16, 7),  # a job not listed is taken at the floor
        ([(4.25, "cc1plus", 40)], 118, 32, 26),
        ([(6, "ld", 9), (0.8, "cc1plus", 60)], 118, 32, 32),  # every slot, at less than the default's size
        ([(4.25, "cc1plus", 40)], 118, "auto", None),
        ([(4.25, "cc1plus", 40)], None, 32, None),
    ],
)
def test_how_many_jobs_fit(jobs, memory, slots, expected):
    advice = slot_memory.advise(_rows(*jobs), memory and int(memory * GB), slots)
    assert (advice and advice["jobs_that_fit"]) == expected


def test_any_of_the_jobs_fit_and_one_more_may_not():
    """No reading of what met in the capture: of random builds the largest jobs fit, at their own sizes."""
    rng = random.Random(3041)
    for _ in range(300):
        jobs = [(rng.uniform(0.6, rng.choice((1, 4, 30))), "ld", rng.randint(1, 9)) for _ in range(rng.randint(1, 20))]
        memory = rng.randint(31, 200)
        advice = slot_memory.advise(_rows(*jobs), memory * GB, 32)
        sizes = sorted((size for size, _b, count in jobs for _ in range(count)), reverse=True) + [0.5] * 400
        fit = advice["jobs_that_fit"] if advice else 32
        assert sum(sizes[:fit]) <= memory * 31 / 32 or not advice
        assert fit == 32 or sum(sizes[: fit + 1]) * 17 / 16 > memory * 31 / 32, (jobs, memory)


def test_shards_give_the_rows_of_one_fold():
    rng = random.Random(3041)
    jobs = [(rng.choice((0.6, 1, 2, 5, 9)), rng.choice(("ld", "cc1plus")), 1) for _ in range(200)]
    parts = [recorded.SlotMemory() for _ in range(4)]
    for i, (size, binary, _count) in enumerate(jobs):
        parts[i % 4].add(_process(i, 1, binary, size, 0), binary)
    for part in parts[1:]:
        parts[0].absorb(part)
    rows = parts[0].report_keys()["job_sizes"]
    assert rows == _rows(*jobs)
    assert [row["size_kb"] for row in rows] == sorted((row["size_kb"] for row in rows), reverse=True)
    assert sum(row["jobs"] for row in rows) == 200


def _link(size):
    record = {"element": "e0.bst", "invocation": 1, "pid": 7, "ppid": 1, "cmd": "/usr/bin/ld -o a", "open": False}
    return record | {"start_ts": 1.0, "end_ts": 9.0, "duration_s": 8.0, "max_rss_kb": int(size * KB)}


def test_the_report_carries_the_sizes_from_every_shard():
    folds = [tracer.Plane2Fold() for _ in range(2)]
    for fold, size in zip(folds, (16, 8)):
        fold.add(_link(size))
    sizes = tracer.Plane2Fold.merge([fold.partial(lambda at: at) for fold in folds]).report()["peak_memory"][
        "job_sizes"
    ]
    assert [(row["size_kb"] / KB, row["binary"], row["jobs"]) for row in sizes] == [(16, "ld", 1), (8, "ld", 1)]


def test_a_build_of_small_jobs_has_no_sizes():
    assert "job_sizes" not in tracer.summarize([_link(0.25)])["peak_memory"]


def _finding(mode, *violations, mix="one 30 GiB job after a 5 GiB one", unsized=()):
    advice = slot_memory.advise(_rows(*MIXES[mix][0]), 118 * GB, 32) | {"unsized_binaries": list(unsized)}
    result = SimpleNamespace(slot_memory=advice, confidence={"run_mode": mode}, violations=list(violations))
    return findings._slot_memory_finding(result)


def test_the_finding_names_the_flags_and_what_they_cost():
    (row,) = _finding("full", {"type": "other"})
    assert row["title"] == "24 of 32 jobserver slots fit in memory with this build's job sizes"
    flags = "--bst-patch jobserver --jobserver 24 --jobserver-slot-memory 3.5"
    assert (
        row["step"]["text"]
        == f"Pass {flags} to bga capture run, with `bst` itself after `--`: it refuses them before a script."
    )
    detail = "\n".join(row["detail"])
    assert "The largest job, ld, held 30.0 GiB of 118.0 GiB." in detail
    assert "a build that finishes without it can take longer with it" in detail
    assert "one at a time, 25 would fit" in detail
    (row,) = _finding("full", mix="compiles, then a 30 GiB link")
    assert "one at a time" not in "\n".join(row["detail"])  # there is one


def _life(pid, start, end, **sizes):
    """One use of a pid, from `start` to `end`, by a shell under pid 7."""
    size = 0 if sizes else None
    return _process(pid, 7 if pid == 8 else 1, "sh", size, **sizes, start_ts=start, end_ts=end)


_OTHER, _OTHERS = _process(3, 1, "ld", 2, 0), (2, False, "ld", 1)
_LATE = _process(9, 8, "ld.lld", start_ts=5, end_ts=None)
#: `clang` starts a threaded lld that leaves no size; what `sh` started held 5 GiB at most.
_LINK = [_process(9, 8, "ld.lld"), _process(8, 7, "clang", 0.2, 5), _process(7, 1, "sh", 0, 5)]


@pytest.mark.parametrize(
    ("records", "rows", "unknown"),
    [
        (_LINK, [(5, True, "ld.lld", 1)], []),
        ([*_LINK, _process(10, 8, "ld.lld", 0.01, 0)], [(5, True, "ld.lld", 1)], []),  # `ld.lld --version` hides none
        ([*_LINK, _process(9, 8, "ld", 5, 0)], [(5, False, "ld", 1), (5, True, "ld.lld", 1)], []),  # a pid used again
        # through a parent with no size either, to one that has; a reaper's figure holds the children
        (
            [_process(9, 8, "ld.lld"), _process(8, 6, "clang"), _process(6, 7, "clang"), _LINK[2]],
            [(5, True, "clang", 2), (5, True, "ld.lld", 1)],
            [],
        ),
        (
            [_process(9, 8, "ld.lld"), _process(8, 7, "x", 6, end_source="reap")],
            [(6, False, "x", 1), (6, True, "ld.lld", 1)],
            [],
        ),
        # the wrapper that became bga-token is no job, and its unsized child looks past it
        ([_process(9, 8, "ld.lld"), _process(8, 7, "sh", end_source="self"), _LINK[2]], [(5, True, "ld.lld", 1)], []),
        # a child of small processes; one whose parent left no record, or is another sandbox's, or says nothing of its children
        ([_process(9, 7, "ld", 2, 0), _process(3, 2, "yes"), _process(2, 7, "sh", 0, 0.1)], [(2, False, "ld", 1)], []),
        ([_process(9, 7, "ld", 2, 0), _process(3, 2, "yes")], [(2, False, "ld", 1)], ["yes"]),
        ([*_LINK, _process(3, 7, "mold", sandbox="2")], [(5, True, "ld.lld", 1)], ["mold"]),
        ([_process(9, 8, "ld.lld"), _process(8, 7, "clang", 2)], [(2, False, "clang", 1)], ["ld.lld"]),
        # a pid used again: only the life that the link began in speaks for it
        ([_life(8, 0, 2, children=5), _LATE, _OTHER], [_OTHERS], ["ld.lld"]),  # that one ended before
        (
            [_life(8, 0, 2, children=0), _life(8, 6, 9, children=9), _LATE, _OTHER],
            [_OTHERS],
            ["ld.lld"],
        ),  # and that began after
        ([_life(8, 0, 2, children=5), _life(8, 3, 9, children=7), _LATE], [(7, True, "ld.lld", 1)], []),
        (
            [_life(8, 0, 9, children=7), _life(8, 6, 9, children=1), _LATE],
            [(7, True, "ld.lld", 1)],
            [],
        ),  # it became another
        ([_life(8, 0, 1), _life(8, 3, 9, children=7), _LATE], [(7, True, "ld.lld", 1)], ["sh"]),
        # the unsized one above it, and the one above that, each at its own start
        ([_life(8, 0, None), _LATE, _life(7, 0, 9, children=6)], [(6, True, "ld.lld", 1), (6, True, "sh", 1)], []),
        (
            [_life(8, 3, None), _LATE, _life(7, 0, 2, children=6), _life(7, 4, 9, children=7), _OTHER],
            [_OTHERS],
            ["ld.lld", "sh"],
        ),
        # two of one pid alive at once are of two pid namespaces, and no record says which began the link
        ([_life(8, 0, 9, children=7), _life(8, 3, 9, children=0), _LATE, _OTHER], [_OTHERS], ["ld.lld"]),
        ([_life(8, 0, 9, children=0), _life(8, 3, 6, children=7), _LATE, _OTHER], [_OTHERS], ["ld.lld"]),
        ([_life(8, 0, None), _life(8, 3, 9, children=0), _LATE, _OTHER], [_OTHERS], ["ld.lld", "sh"]),
        (
            [_life(8, 0, 6, children=7), _life(8, 1, 9, children=7), _life(8, 2, 3, children=7), _LATE, _OTHER],
            [_OTHERS],
            ["ld.lld"],
        ),
        (
            [_life(8, 0, 2), _LATE, _life(7, 0, 9, children=6)],
            [(6, True, "sh", 1)],
            ["ld.lld"],
        ),  # one, and it had ended
        # one process: a script that became `make`, and was killed
        (
            [_life(8, 0, None), _life(8, 1, None), _LATE, _life(7, 0, 9, children=6)],
            [(6, True, "ld.lld", 1), (6, True, "sh", 2)],
            [],
        ),
        (
            [_life(8, 0, 2), _life(8, 3, None), _LATE, _life(7, 0, 9, children=6)],
            [(6, True, "ld.lld", 1), (6, True, "sh", 2)],
            [],
        ),
        # one of them had ended
        ([_life(8, 0, 9, children=7), _life(8, 3, 4, children=0), _LATE], [(7, True, "ld.lld", 1)], []),
        # a size, but no word on its children
        (
            [_life(8, 0, 2, children=7), _process(8, 7, "sh", 0, start_ts=3, end_ts=9), _LATE, _OTHER],
            [_OTHERS],
            ["ld.lld"],
        ),
        # the sized one above ended before the link began, so it waited for no such child
        ([_life(8, 1, None), _LATE, _life(7, 0, 4, children=6), _OTHER], [(6, True, "sh", 1), _OTHERS], ["ld.lld"]),
        ([_process(9, 9, "ld.lld"), _LINK[2]], [], ["ld.lld"]),  # UX-3042: a history cannot build on it
    ],
)
def test_a_process_without_a_size_is_taken_at_what_its_ancestor_saw(records, rows, unknown):
    """The kernel's count of the largest child waited for; across shards, in any order."""
    for order in (records, records[::-1]):
        folds = [recorded.SlotMemory() for _ in order]
        for fold, record in zip(folds, order):
            fold.add(record, record["cmd"])
        for fold in folds[1:]:
            folds[0].absorb(fold)
        keys = folds[0].report_keys()
        got = [(row["size_kb"] / KB, row["at_most"], row["binary"], row["jobs"]) for row in keys.get("job_sizes", [])]
        assert (got, keys.get("unsized_binaries", [])) == (rows, unknown)


def test_a_process_of_unknown_size_gives_no_flags():
    peaks = {"job_sizes": _rows((30, "ld", 1)), "unsized_binaries": ["ld.lld", "mold"]}
    context = SimpleNamespace(memory_budget_mb=None, host_memory_mb=118 * 1024, host_cpu_count=32)
    advice = cli._slot_memory(SimpleNamespace(read_host_samples=dict), {"peak_memory": peaks}, context)
    assert advice["unsized_binaries"] == ["ld.lld", "mold"]
    (row,) = _finding("full", unsized=advice["unsized_binaries"])
    assert "no memory size of ld.lld, mold" in row["step"]["why_none"]
    assert row["title"].endswith("fit in memory with this build's known job sizes")
    detail = "\n".join(row["detail"])
    assert "The largest job of known size, ld, held" in detail
    assert "so any 24 of the jobs of known size the capture saw do." in detail


def test_a_bound_is_said_to_be_one():
    fold = recorded.SlotMemory()
    for record in (_process(9, 8, "ld.lld"), _process(8, 7, "clang", 0.2, 30)):
        fold.add(record, record["cmd"])
    advice = slot_memory.advise(fold.report_keys()["job_sizes"], 58 * GB, 32) | {"unsized_binaries": []}
    result = SimpleNamespace(slot_memory=advice, confidence={"run_mode": "full"}, violations=[])
    (row,) = findings._slot_memory_finding(result)
    assert "The largest job, ld.lld, held at most 30.0 GiB" in row["detail"][0]


def test_a_common_binary_is_not_offered_one_at_a_time():
    advice = slot_memory.advise(_rows((12, "cc1plus", 1), (3.5, "cc1plus", 500)), 58 * GB, 32) | {
        "unsized_binaries": []
    }
    result = SimpleNamespace(slot_memory=advice, confidence={"run_mode": "full"}, violations=[])
    (row,) = findings._slot_memory_finding(result)
    assert advice["jobs_that_fit_with_one_of_it"] == 32 and "one at a time" not in "\n".join(row["detail"])


@pytest.mark.parametrize("case", [("incremental",), ("unknown",), ("full", {"type": "build_failed"})])
def test_a_build_that_ran_only_some_jobs_gives_no_flags(case):
    (row,) = _finding(*case)
    assert "a full one that finished" in row["step"]["why_none"], row


@pytest.mark.parametrize(
    ("samples", "host_mb", "budget_mb", "expected"),
    [
        (None, 118 * 1024, None, 118),
        (None, 118 * 1024, 64 * 1024, 64),
        ({"header": {"mem_total_kb": 118 * KB}, "samples": [{"mem_available_kb": 100 * KB}]}, 1, None, 100),
        ({"header": {"mem_total_kb": 118 * KB}, "samples": [{"mem_available_kb": 100 * KB}]}, 1, 64 * 1024, 64),
        ({"header": {"mem_total_kb": 118 * KB}, "samples": [{}, {"mem_available_kb": 70 * KB}]}, 1, None, 70),
        (
            {
                "header": {"mem_limit_kb": 64 * KB, "mem_headroom_kb": 30 * KB},
                "samples": [{"mem_available_kb": 90 * KB}],
            },
            1,
            None,
            30,
        ),
        ({"header": {"mem_total_kb": 118 * KB}, "samples": []}, 1, None, 118),
        (
            {"header": {"mem_total_kb": 200 * KB, "mem_limit_kb": 64 * KB}, "samples": [{"mem_available_kb": 90 * KB}]},
            1,
            None,
            64,
        ),
    ],
)
def test_the_memory_is_what_the_build_had(samples, host_mb, budget_mb, expected):
    report = {"peak_memory": {"job_sizes": _rows((4, "cc1plus", 40))}}
    context = SimpleNamespace(memory_budget_mb=budget_mb, host_memory_mb=host_mb, host_cpu_count=64)
    advice = cli._slot_memory(SimpleNamespace(read_host_samples=lambda: samples), report | {"jobserver": 32}, context)
    assert (advice["host_memory_bytes"] / GB, advice["slots"]) == (expected, 64)


@pytest.mark.parametrize("budget_mb", [None, 64 * 1024])
@pytest.mark.parametrize(
    ("header", "available_kb"),
    [({"mem_headroom_kb": 0, "mem_limit_kb": 16 * KB}, 100 * KB), ({"mem_total_kb": 118 * KB}, 0)],
)
def test_no_free_memory_is_a_reading_and_gives_no_advice(header, available_kb, budget_mb):
    samples = {"header": header, "samples": [{"mem_available_kb": available_kb}]}
    context = SimpleNamespace(memory_budget_mb=budget_mb, host_memory_mb=118 * 1024, host_cpu_count=64)
    report = {"peak_memory": {"job_sizes": _rows((2, "cc1plus", 40))}}
    assert cli._slot_memory(SimpleNamespace(read_host_samples=lambda: samples), report, context) is None


def test_the_slots_are_the_pool_or_the_cpus_the_build_may_use(monkeypatch):
    seen = []
    monkeypatch.setattr(slot_memory, "advise", lambda *args: seen.append(args[2]))
    for pool, header in ((8, {}), (96, {}), ("auto", {}), (4, {"usable_cpus": 2}), (None, {"usable_cpus": 6})):
        analyzer = SimpleNamespace(read_host_samples=lambda header=header: {"header": header})
        cli._slot_memory(analyzer, {"jobserver": pool}, SimpleNamespace(host_cpu_count=64))
    assert seen == [64, 96, 64, 4, 6]


def test_the_header_says_what_the_pool_gets(monkeypatch):
    monkeypatch.setattr(tracer, "read_build_memory", lambda active=False: ((30 if active else 9) * GB, "cgroup"))
    monkeypatch.setattr(tracer, "usable_cpus", lambda: 2)
    header = tracer.read_host_memory_bound()
    assert (header["mem_headroom_kb"], header["mem_bound_by"], header["usable_cpus"]) == (30 * KB, "cgroup", 2)


def test_the_step_says_which_command_takes_its_flags():
    """UX-3741: the capture refuses `--bst-patch` where a script and not `bst` itself follows `--`."""
    (row,) = _finding("full")
    assert "--bst-patch jobserver" in row["step"]["text"] and "with `bst` itself after `--`" in row["step"]["text"]
    refused = tracer.bst_patch_refusal("24", "dynamic", None, ["sh", "ci.sh"])
    assert "needs `bst` itself after --" in refused
