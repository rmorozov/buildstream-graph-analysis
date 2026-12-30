"""UX-4344: a dependency nobody was seen to open is no candidate where the element's CPU says that a process left no record.

holds: from 0.25 s on, from 5% of the kernel's count where that is over 50 ms, from half of it, and where the count is not known; one
that was read stands; an element whose every process the spine saw, one whose missed CPU is a shell's own forks and one with no CPU
figure keep the candidate.
Live: a static program and the same one linked dynamically, through the whole report and `bga correlate`'s view.
"""

import os
import shutil
import subprocess

import pytest

from bga.correlate import _plane2_view
from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
ELEMENT = "app.bst"
SECOND = 1_000_000


def _cpu(missed, whole, measured=3):
    return {ELEMENT: {"measured": measured, "missed_cpu_us": missed, "kernel_cpu_us": whole}}


def _verdict(cpu, coverage=None):
    opens = {ELEMENT: {"paths": {"/usr/include/a.h"}, "dropped": 0}}
    staged = {name: {f"/usr/{name}/{n}" for n in range(9)} for name in ("read.bst", "unread.bst")}
    staged["read.bst"].add("/usr/include/a.h")
    tracer._doubt_the_unseen(opens, cpu, coverage or {})
    verdict = tracer.compute_declared_vs_used(opens, {ELEMENT: sorted(staged)}, staged, opens_coverage=coverage)
    assert [row["dependency"] for row in verdict["used"]] == ["read.bst"]
    return verdict


@pytest.mark.parametrize(
    ("missed", "whole", "said"),
    [
        (3_440_000, 3_440_000, "3,440 of the 3,440 ms of CPU of app.bst went to processes that left no record"),
        (100_000, 2 * SECOND, "100 of the 2,000 ms"),
        (50_000, 400_000, "50 of the 400 ms"),
        (30_000, 60_000, "30 of the 60 ms"),
        (250_000, 900 * SECOND, "250 of the 900,000 ms"),
        (None, None, "how much CPU of app.bst no record holds is not known"),
    ],
    ids=["all-of-its-work", "a-twentieth", "fifty-ms", "half", "a-quarter-second-of-many", "not-known"],
)
def test_the_pair_is_skipped_with_the_figure(missed, whole, said):
    verdict = _verdict(_cpu(missed, whole))
    assert verdict["unused_candidates"] == []
    ((dependency, reason),) = [(row["dependency"], row["reason"]) for row in verdict["skipped"]]
    assert dependency == "unread.bst" and said in reason and "--trace-spine=on" in reason


@pytest.mark.parametrize(
    ("cpu", "coverage"),
    [
        (_cpu(0, SECOND), None),
        (_cpu(99_999, 2 * SECOND), None),
        (_cpu(35_000, 418_000), None),
        (_cpu(249_999, 900 * SECOND), None),
        (_cpu(0, 0), None),
        (_cpu(None, None, measured=0), None),
        ({}, None),
        (_cpu(SECOND, 2 * SECOND), {ELEMENT: {"processes": 4, "opens_covered": 4, "hook_only": 0}}),
    ],
    ids=["seen-whole", "under-a-twentieth", "forks-of-a-short-build", "under-a-quarter-second", "no-cpu-at-all", "an-old-hook", "no-row", "the-spine-saw-all"],
)  # fmt: skip
def test_the_pair_stays_a_candidate(cpu, coverage):
    assert [row["dependency"] for row in _verdict(cpu, coverage)["unused_candidates"]] == ["unread.bst"]


BURN = """
#include <stdio.h>
#include <time.h>
int main(void) {
    fopen("tools/2", "r");
    while (clock() < CLOCKS_PER_SEC / 10) { }
    return 0;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    top = tmp_path_factory.mktemp("built")
    (top / "burn.c").write_text(BURN)
    for folder in ("tools", "data"):
        (top / folder).mkdir()
        for n in range(9):
            (top / folder / str(n)).write_text("")
    subprocess.run([CC, "-o", top / "dynamic", top / "burn.c"], check=True)
    if subprocess.run(
        [CC, "-static", "-o", top / "static", top / "burn.c"], check=False, capture_output=True
    ).returncode:
        pytest.skip("no libc.a to link a static program with")
    cc, reason = prebuilt.compiler()
    assert cc, reason
    subprocess.run(prebuilt.hook_argv(cc, str(top / "hook.so")), check=True, capture_output=True)
    return top


@pytest.mark.parametrize(
    ("program", "unread"),
    [("static", None), ("dynamic", ["data.bst"])],
)
def test_the_whole_report_asks_the_cpu(built, tmp_path, monkeypatch, program, unread):
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=str(built / "hook.so"), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT=ELEMENT)
    env.update(BST_TRACE_INVOCATION="1", BST_TRACE_OPENS="1")
    subprocess.run(["/bin/sh", "-c", f"cat burn.c; ./{program}; true"], env=env, cwd=built, check=True)
    log.write_text(log.read_text().replace(f" ppid={os.getpid()} ", " ppid=1 "))  # as in a sandbox
    staged = {f"{name}.bst": {str(built / name / str(n)) for n in range(9)} for name in ("tools", "data")}
    monkeypatch.setattr(tracer, "read_declared_build_deps", lambda _dir, _names: {ELEMENT: sorted(staged)})
    monkeypatch.setattr(tracer, "read_artifact_contents", lambda _dir, _deps: staged)
    monkeypatch.setattr(tracer, "read_element_kinds", lambda _dir: {})
    monkeypatch.setattr(tracer, "discover_element_names", lambda _dir: [])
    report = tracer.load_and_summarize(str(log), project_dir=str(tmp_path))
    assert _plane2_view(report)[ELEMENT].get("unused_dependencies") == unread


def test_the_spine_of_another_element_vouches_for_none():
    """`--trace-spine=auto` attaches it to some sandboxes only."""
    records = [{"element": "other.bst", "coverage": tracer.COVERAGE_BOTH}, {"element": ELEMENT, "coverage": "hook"}]
    coverage = tracer.compute_element_opens_coverage(records)
    assert _verdict(_cpu(SECOND, 2 * SECOND), coverage)["unused_candidates"] == []
