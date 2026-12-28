"""UX-3042: `bga snapshot --jobserver-fit`, off by default, sizes the patched pool from this command's own captures."""

import json
import os
import pathlib
import random

import pytest

from bga import disclosure, run_store, slot_memory
from bga.correlate import resource_profile
from tests.unit.test_a_capture_says_what_memory_a_slot_needs import _process
from tools import bga_snapshot
from tools import bst_native_build_tracer as tracer
from tools.native_trace import slot_memory as recorded

GB = 1 << 30
KB = 1 << 20  # a GiB in KiB
BUILD = ["bst", "build", "all.bst"]
PEAKS = {"per_element": {"a.bst": {"peak_rss_kb": 5}}}
SIZES = {"link.bst": [[30 * KB, 1]], "cc.bst": [[3 * KB, 40]]}


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    return str(tmp_path)


def _capture(project, sizes, unsized=(), command=BUILD, whole=True, cached=0, failed=(), **context):
    """A stored capture; `sizes` None: one taken before the sizes were kept."""
    stamp = f"2026010{len(run_store.list_snapshots(project)):03d}T000000Z"
    snapshot = os.path.join(run_store.runs_dir(project), stamp)
    os.makedirs(os.path.join(snapshot, "run"))
    with open(os.path.join(snapshot, bga_snapshot.CONTEXT_NAME), "w", encoding="utf-8") as handle:
        handle.write(f"project={project}\ncommand={' '.join(command)}\n")
    context |= {"queue_summary": {"build": {"processed": 3, "skipped": cached}}}
    context |= {"build_outcome": {"failed_elements": list(failed)}}
    with open(os.path.join(snapshot, "run", "run-context.json"), "w", encoding="utf-8") as handle:
        json.dump(context, handle)
    memory = dict(PEAKS)
    if sizes is not None:
        memory |= {"element_job_sizes": sizes, "unsized_binaries": list(unsized)}
    profile = resource_profile({"peak_memory": memory, "lost_records": [] if whole else ["trace.log"]})
    if sizes is None:
        profile = {"peak_rss_bytes": 5}
    with open(os.path.join(snapshot, run_store.RESOURCE_NAME), "w", encoding="utf-8") as handle:
        json.dump(profile, handle)
    return stamp


def _fit(project, slots=32, memory=118 * GB, command=BUILD):
    return bga_snapshot.fit_from_history(project, command, slots, memory)


def test_a_full_capture_gives_the_ceiling(project):
    stamp = _capture(project, SIZES)
    fit, said = _fit(project)
    assert fit == 29
    assert said == (
        "29 of 32 jobs fit in the 118.0 GiB free, whichever meet, by 1 capture of this command, "
        f"{stamp} the last full one; the largest job counted, 30.0 GiB, is link.bst's."
    )


@pytest.mark.parametrize(
    ("captures", "why"),
    [
        ([], "of 0 captures of this command, none is of a full build"),
        ([{"sizes": SIZES, "cached": 5}], "of 1 capture of this command, none is of a full build"),
        ([{"sizes": SIZES, "failed": ["a.bst"]}], "none is of a full build"),
        ([{"sizes": SIZES, "whole": False}], "none is of a full build"),
        ([{"sizes": SIZES, "unsized": ["ld.lld"]}], "the last full one has no memory size of ld.lld"),
        ([{"sizes": None}], "of 0 captures"),
        ([{"sizes": SIZES, "command": ["bst", "build", "other.bst"]}], "of 0 captures"),
    ],
    ids=["none", "cached", "failed", "cut trace", "unsized", "older tool", "other target"],
)
def test_a_history_that_does_not_say_leaves_the_pool_as_typed(project, captures, why):
    for capture in captures:
        _capture(project, **capture)
    fit, said = _fit(project)
    assert fit is None and why in said, said


def test_unknown_free_memory_says_so(project):
    _capture(project, SIZES)
    assert _fit(project, memory=None) == (None, "no pool size from history: the free memory could not be read.")


@pytest.mark.parametrize("budget_mb", [None, 0, 64 * 1024])
def test_no_free_memory_leaves_one_job(project, budget_mb):
    _capture(project, SIZES, memory_budget_mb=budget_mb)
    fit, said = _fit(project, memory=0)
    assert fit == 1 and "1 of 32 jobs fit in the 0 B free" in said, said
    assert _fit(project, memory=118 * GB)[0] > 1


@pytest.mark.parametrize(
    ("sizes", "memory", "fit", "aside"),
    [
        ({"cc.bst": [[KB, 4]]}, 118, 32, "."),
        ({}, 118, 32, "."),
        (
            {"link.bst": [[62 * KB, 1]]},
            64,
            1,
            "; the largest job counted, 62.0 GiB, is link.bst's.",
        ),  # it fits alone, not beside BuildStream's own reserve
        (
            {"link.bst": [[64 * KB, 1]]},
            63,
            1,
            "; the largest job counted, 64.0 GiB, is link.bst's.",
        ),  # a recorded size is rounded up
        (
            SIZES | {"huge.bst": [[200 * KB, 1]]},
            118,
            29,
            "; huge.bst's job of 200.0 GiB fits in no pool and is left out; the largest job counted, 30.0 GiB, is link.bst's.",
        ),
    ],
)
def test_a_job_the_memory_cannot_hold_leaves_the_others_their_ceiling(project, sizes, memory, fit, aside):
    _capture(project, sizes)
    got, said = _fit(project, memory=memory * GB)
    assert got == fit and said.endswith(f"the last full one{aside}"), said


def test_the_history_goes_back_to_the_last_full_capture_and_twenty_at_least(project):
    _capture(project, {"old.bst": [[90 * KB, 1]]}, cached=5)
    _capture(project, SIZES)
    for _ in range(25):
        _capture(project, {}, cached=5)
    assert _fit(project)[0] == 29  # the full one is 26 back, and nothing before it counts
    _capture(project, {"mid.bst": [[60 * KB, 1]]}, cached=5)
    _capture(project, SIZES)
    assert _fit(project)[0] < 29  # one before it, but of the last twenty
    for _ in range(20):
        _capture(project, SIZES)
    assert _fit(project)[0] == 29
    _capture(project, {"new.bst": [[60 * KB, 1]]}, cached=5)
    assert _fit(project)[0] < 29
    for _ in range(bga_snapshot.FIT_LOOKBACK):
        _capture(project, {}, cached=5)
    assert "of 100 captures of this command, none is of a full build" in _fit(project)[1]


#: (file under the snapshot, its text) as a full disk, an editor or another tool leaves them.
DAMAGE = {
    "smallest first": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a.bst": [[1048576, 40], [31457280, 3]]}, "unsized_binaries": []}',
    ),
    "context": ("capture-context.txt", b"\xff\xfe command="),
    "a row of null": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [null]}, "unsized_binaries": []}',
    ),
    "one number": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [[1]]}, "unsized_binaries": []}',
    ),
    "a string": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [["9", 1]]}, "unsized_binaries": []}',
    ),
    "nan": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [[NaN, 1]]}, "unsized_binaries": []}',
    ),
    "infinite": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [[Infinity, 1]]}, "unsized_binaries": []}',
    ),
    "huge": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [[1' + b"0" * 400 + b', 1]]}, "unsized_binaries": []}',
    ),
    "zero": (
        "plane2-resource.json",
        b'{"job_sizes_whole": true, "element_job_sizes": {"a": [[0, 1]]}, "unsized_binaries": []}',
    ),
    "names": ("plane2-resource.json", b'{"job_sizes_whole": true, "element_job_sizes": {}, "unsized_binaries": [3]}'),
    "deep": ("plane2-resource.json", b"[" * 100_000),
    "queue": ("run/run-context.json", b'{"queue_summary": [1]}'),
    "outcome": (
        "run/run-context.json",
        b'{"queue_summary": {"build": {"skipped": 0, "processed": 1}}, "build_outcome": "x"}',
    ),
    "budget": ("run/run-context.json", b'{"memory_budget_mb": NaN}'),
    "truncated": ("run/run-context.json", b'{"memory_bu'),
}


@pytest.mark.parametrize("alone", [False, True], ids=["beside a good one", "alone"])
@pytest.mark.parametrize("damage", DAMAGE)
def test_a_damaged_capture_neither_stops_the_build_nor_widens_the_pool(project, damage, alone):
    if not alone:
        _capture(project, SIZES)
    _capture(project, SIZES)
    name, text = DAMAGE[damage]
    with open(os.path.join(run_store.list_snapshots(project)[-1], name), "wb") as handle:
        handle.write(text)
    assert _fit(project)[0] == (None if alone else 29)


def test_a_capture_keeps_each_elements_sizes():
    """Largest first, across shards, a lost size at its bound under its own element; the pool knows no junction."""
    folds = [recorded.SlotMemory(), recorded.SlotMemory()]
    link = [_process(9, 8, "ld.lld", element="b.bst"), _process(8, 1, "clang", 0.2, 5, element="b.bst")]
    small = [_process(5 + i, 1, "cc1plus", size, 0, element="s.bst:a.bst") for i, size in enumerate((1, 2, 1))]
    for i, record in enumerate([*small, *link]):
        folds[i % 2].add(record, record["cmd"])
    folds[0].absorb(folds[1])
    assert folds[0].report_keys()["element_job_sizes"] == {
        "b.bst": [[5 * KB, 1]],
        "s.bst:a.bst": [[2 * KB, 1], [KB, 2]],
    }


def test_the_captures_small_file_holds_them_and_names_nothing_a_bundle_would_not(tmp_path):
    """From a report's fold to the file `--jobserver-fit` reads, every key of it known to the disclosure policy."""
    fold = tracer.Plane2Fold()
    for pid, more in ((7, {"max_rss_kb": 16 * KB}), (8, {})):
        record = {"element": "e0.bst", "invocation": 1, "pid": pid, "ppid": 1, "cmd": "/usr/bin/ld -o a", "open": False}
        fold.add(record | {"start_ts": 1.0, "end_ts": 9.0, "duration_s": 8.0} | more)
    run_store.write_resource_profile(str(tmp_path / run_store.RESOURCE_NAME), fold.report())
    assert run_store.read_job_sizes(str(tmp_path)) == ({"e0.bst": [[16 * KB, 1]]}, ["ld"], True)
    profile = json.loads((tmp_path / run_store.RESOURCE_NAME).read_text())
    assert disclosure.gaps(run_store.RESOURCE_NAME, None, [profile]) == []


@pytest.mark.parametrize(
    "report",
    [
        {"lost_records": ["trace.log"]},
        {"unreadable": {"trace_lines": 1}},
        {"unreadable": {"trace_lines": 0, "opens_blocks": 1}},
        {"peak_memory": PEAKS | {"element_job_sizes": {"a.bst": [], "buildstream-build": [[KB, 1]]}}},
    ],
)
def test_a_report_read_short_or_under_shared_names_is_not_whole(report):
    memory = {"peak_memory": PEAKS | {"element_job_sizes": {"p/a.bst": [[KB, 1]]}}}
    assert resource_profile(memory)["job_sizes_whole"] and not resource_profile(memory | report)["job_sizes_whole"]


def test_a_name_several_elements_share_counts_in_each_capture(project):
    """Two captures' "buildstream-build" may be two elements, each with its own link."""
    _capture(project, SIZES)
    for _ in range(3):
        _capture(project, {"buildstream-build": [[24 * KB, 1]]}, cached=5)
    assert (
        _fit(project)[0]
        == slot_memory.ceiling(
            {"link.bst": [30 * KB], "cc.bst": [3 * KB] * 32, "a": [24 * KB], "b": [24 * KB], "c": [24 * KB]},
            118 * GB,
            32,
        )[0]
    )


def test_a_later_full_capture_without_a_size_is_named(project):
    _capture(project, SIZES, unsized=["mold"])
    _capture(project, SIZES)
    assert "mold" not in _fit(project)[1]
    _capture(project, SIZES, unsized=["ld.lld"])
    assert "; a later full one has no memory size of ld.lld" in _fit(project)[1]


@pytest.mark.parametrize("name", ["capture-context.txt", "plane2-resource.json", "run/run-context.json"])
@pytest.mark.parametrize("make", [os.mkfifo, os.mkdir])
def test_what_is_no_file_holds_nothing_up(project, name, make):
    _capture(project, SIZES)
    _capture(project, SIZES)
    path = os.path.join(run_store.list_snapshots(project)[-1], name)
    os.unlink(path)
    make(path)
    assert _fit(project)[0] == 29


@pytest.mark.parametrize("text", [b'{"build_outcome": "x"}', b"[" * 100_000, b"[1]"])
def test_a_damaged_context_is_no_baseline(tmp_path, text):
    """The baseline's choice reads the same file, with the flag or without."""
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "run-context.json").write_bytes(text)
    assert bga_snapshot._snapshot_failed(str(tmp_path))


def test_later_captures_only_add(project):
    """An incremental or failed one, or one with a missing size, that saw a larger job counts; one that saw less does not."""
    _capture(project, SIZES)
    alone = _fit(project)[0]
    _capture(project, {"cc.bst": [[KB, 2]]}, cached=5)
    assert _fit(project)[0] == alone
    _capture(project, {"cc.bst": [[20 * KB, 2]]}, unsized=["ld"], cached=5, failed=["cc.bst"])
    fit = _fit(project)[0]
    assert fit < alone
    _capture(project, SIZES, memory_budget_mb=64 * 1024)
    assert _fit(project)[0] < fit


def test_every_captures_own_jobs_fit():
    """Rank by rank over the captures: no element of any capture held more, and one built many times counts once."""
    rng = random.Random(3042)
    for _ in range(200):
        captures = [
            {
                f"e{i}": [[rng.randint(1, 30) * KB, rng.randint(1, 3)] for _ in range(3)]
                for i in range(rng.randint(1, 6))
            }
            for _ in range(rng.randint(1, 5))
        ]
        for one in captures:
            for rows in one.values():
                rows.sort(reverse=True)
        most = slot_memory.remembered(captures, 32)
        for one in captures:
            for element, rows in one.items():
                jobs = [size for size, n in rows for _ in range(n)]
                assert all(a >= b for a, b in zip(most[element], jobs)) and len(most[element]) >= len(jobs)
        assert slot_memory.remembered(captures * 3, 32) == most
    assert slot_memory.remembered([{"e": [[KB, 10**12]]}], 32) == {"e": [KB] * 32}


def test_the_ceiling_is_the_one_the_finding_advises():
    rng = random.Random(3042)
    seen = 0
    for _ in range(300):
        jobs = {f"e{i}": [rng.randint(1, 30) * KB for _ in range(rng.randint(1, 9))] for i in range(rng.randint(1, 9))}
        rows = sorted(((size, name) for name, sizes in jobs.items() for size in sizes), reverse=True)
        rows = [{"size_kb": size, "at_most": False, "binary": name, "jobs": 1} for size, name in rows]
        memory = rng.randint(32, 200) * GB
        advice = slot_memory.advise(rows, memory, 32)
        seen += advice is not None
        assert advice is None or slot_memory.ceiling(jobs, memory, 32) == (advice["jobs_that_fit"], [])
    assert seen > 200


def test_the_store_listing_carries_no_sizes(project):
    """Every view reads each snapshot's scalars; the sizes grow with the project."""
    _capture(project, SIZES)
    (snapshot,) = run_store.list_snapshots(project)
    assert run_store.read_resource_profile(snapshot) == {"peak_rss_bytes": 5 * 1024}


# -- the capture --


@pytest.fixture
def captured(monkeypatch, project):
    """`capture run` replaced: the pool's ceiling and seed."""
    calls = []

    def fake(argv):
        calls.append((argv[argv.index("--jobserver") + 1], argv[argv.index("--jobserver-seed") + 1]))
        return 0

    monkeypatch.setattr(tracer, "main", fake)
    monkeypatch.setattr(tracer, "bst_patch_refusal", lambda *a: None)
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda *a: ([], "2.8.2"))
    monkeypatch.setattr(tracer, "read_build_memory", lambda active=False: ((118 if active else 2) * GB, "meminfo"))
    monkeypatch.setattr(tracer, "usable_cpus", lambda: 32)
    monkeypatch.setattr(bga_snapshot, "why_the_build_cannot_start", lambda command: None)
    return calls


def _run(project, *flags):
    return bga_snapshot.main(["--project", project, *flags, "--", *BUILD])


def test_only_the_flag_reads_the_history(project, captured, capsys):
    """Then the ceiling is the history's where that is less, and the pool opens under it."""
    _capture(project, SIZES)
    patched = ("--jobserver", "auto", "--bst-patch", "jobserver")
    _run(project, *patched)
    assert captured.pop() == ("32", "31") and "fit" not in capsys.readouterr().err
    _run(project, *patched, "--jobserver-fit")
    context = max(pathlib.Path(project, ".bga", "runs").iterdir()) / "capture-context.txt"
    assert "\njobserver_fit: yes\n" in context.read_text(encoding="utf-8"), "the measure-again step reads it (UX-3223)"
    assert captured.pop() == ("29", "28") and "--jobserver-fit: 29 of 32 jobs" in capsys.readouterr().err
    _run(project, "--jobserver", "8", "--bst-patch", "jobserver", "--jobserver-fit")
    assert captured.pop() == ("8", "7")
    bga_snapshot.take_snapshot(project, BUILD, {}, jobserver="8", bst_patch="jobserver", fit=12)
    assert captured.pop() == ("8", "7")  # never wider than typed


def test_the_flag_is_for_the_patched_pool(project, captured, capsys):
    assert _run(project, "--jobserver", "auto", "--jobserver-fit") == 2
    assert "--jobserver-fit needs --bst-patch jobserver" in capsys.readouterr().err and captured == []
