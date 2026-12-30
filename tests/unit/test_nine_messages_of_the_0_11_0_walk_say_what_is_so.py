"""UX-4343: messages that named the wrong thing, each on the case that printed it.

Three are guarded beside what they speak of: the clock's line and the builds that count in
`test_cpu_time_judges_a_review.py`, both gates failed at once in `test_efficiency_gate_exit_codes.py`."""

import re

import pytest

from bga.compare import _verdict_rule
from bga.ingest.models import AnalysisResult
from bga.report import ci_comment
from bga.report.text import _format_timestamp_resolution
from tests.unit.test_a_pilot_kit_runs_report_only import Pilot
from tools import bst_native_build_tracer as tracer


@pytest.mark.parametrize("candidate, fails", [(110, True), (90, False)])
def test_a_withheld_direction_says_that_the_bands_gate_still_fails(candidate, fails):
    document = {
        "baseline": {"total_duration_us": 100_000_000},
        "candidate": {"total_duration_us": candidate * 1_000_000},
        "baseline_band": {"k": 3.0, "n": 10},
    }
    said = _verdict_rule("within_observed_range", document)["sentence"]
    assert "the duration verdict is withheld" in said
    assert ("a gate by `--band-from-class` fails all the same" in said) is fails


def test_the_column_that_is_missing_names_what_it_was_not_given():
    class Pair:
        element_diff = {"new": [{"element_uid": "a.bst", "duration_us": 1, "on_critical_path": False}]}
        element_deltas = reused = None

    said = " ".join(ci_comment._element_table(Pair(), None))
    assert "No Plane 2 capture" not in said and "no record of the files that the candidate opened" in said


def test_a_build_that_ran_nothing_lacks_no_part_of_its_capture():
    nothing = tracer._ProcessOutcomes().finish(), tracer.compute_cpu_time([])
    assert [block["note"] for block in nothing] == [tracer._NO_PROCESS] * 2
    # A process that said nothing is another matter.
    quiet = tracer.compute_cpu_time([{"element": "a.bst", "start_ts": 0.0, "end_ts": 1.0}])
    assert "predates CPU accounting" in quiet["note"]


@pytest.mark.parametrize("short, said", [(1, "1 task is reported SHORTER"), (2, "2 tasks are reported SHORTER")])
def test_one_task_is_one(short, said):
    result = AnalysisResult()
    result.timestamp_agreement = {
        "tasks_compared": 20,
        "tasks_shorter_than_bst": short,
        "shorter_than_bst": [],
        "resolution_us": 310_000,
        "shortest_task_us": 2_690_000,
        "tasks_measured": 8,
        "tasks_where_material": 0,
        "material_share": 0.05,
    }
    assert said in " ".join(_format_timestamp_resolution(result))


@pytest.fixture
def pilot(tmp_path):
    return Pilot(tmp_path)


def _comparing(pilot, rows, code):
    """The kit's `bga compare` writes a comment of these gate rows, and exits with `code`."""
    canned = pilot.tmp / "canned.md"
    canned.write_text("".join(f"| {gate} | {result} | x |\n" for gate, result in rows.items()))
    shim = pilot.tmp / "bin/bga"
    lines = shim.read_text().splitlines(keepends=True)
    lines.insert(
        1, f'if [ "$1" = compare ]; then while [ "$1" != -o ]; do shift; done; cp {canned} "$2"; exit {code}; fi\n'
    )
    shim.write_text("".join(lines))


ELEMENTS, TOTAL, EFFICIENCY = "Element times", "Wall-clock regression", "Whole-build efficiency"


@pytest.mark.parametrize(
    "rows, code, word, said",
    [
        ({ELEMENTS: "pass", TOTAL: "pass", EFFICIENCY: "pass"}, 0, "elements", "judged by its elements"),
        ({ELEMENTS: "pass", TOTAL: "FAIL", EFFICIENCY: "pass"}, 4, "band", "judged by its total"),
        ({ELEMENTS: "FAIL", TOTAL: "FAIL", EFFICIENCY: "pass"}, 4, "elements", "judged by its elements"),
        ({ELEMENTS: "not applied", TOTAL: "FAIL"}, 4, "band", "judged by its total"),
        (
            {ELEMENTS: "pass", TOTAL: "pass", EFFICIENCY: "FAIL"},
            5,
            "elements",
            "judged by its elements; its efficiency failed",
        ),
        ({ELEMENTS: "not applied", TOTAL: "not applied"}, 0, "none", "not judged"),
    ],
)
def test_the_kit_names_the_gate_that_decided(pilot, rows, code, word, said):
    pilot.keep("20260901T000000Z", 100)
    _comparing(pilot, rows, code)
    assert pilot.run("capture").returncode == 0
    done = pilot.run("report")
    assert f"verdict exit {code} ({said}); PILOT_ENFORCE=off" in done.stderr
    assert (pilot.kept / "verdicts.tsv").read_text().split("\t")[3:] == [word, f"{code}\n"]


def test_the_first_build_of_a_class_says_that_it_was_not_judged(pilot):
    assert pilot.run("capture").returncode == 0
    done = pilot.run("report", PILOT_ENFORCE="on")
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("<!-- bga-ci-comment -->") and "**NOT JUDGED**\n" in done.stdout
    assert "This is the first kept build of the class review/default" in done.stdout


def test_the_capture_step_names_only_a_bundle_that_is_there(pilot):
    done = pilot.run("capture")
    (bundle,) = (pilot.kept / "review/default").glob("*.bga-bundle.tar.gz")
    said = done.stdout + done.stderr
    assert "/.building-" not in said and f"kept {bundle}" in said
    named = re.findall(r"\S+\.tar\.gz", said)
    assert named and set(named) == {str(bundle)}
