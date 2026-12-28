"""UX-3725: the ready-work line never recommends builders that the same report recommends against."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from bga.ingest.models import AnalysisResult
from bga.report.ready_work import ready_work_lever

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests" / "fixtures" / "macro_micro"
NOT_THE_LEVER = "but more builders is not the lever"


def _lever(**fields):
    result = AnalysisResult.__new__(AnalysisResult)
    for name, value in fields.items():
        setattr(result, name, value)
    return ready_work_lever(result)


def _recommends(recommended, builders=4):
    return {'recommended_builders': recommended, 'builders': builders}


class TestTheLineFollowsTheRecommendation:
    @pytest.mark.parametrize("recommended", [3, 4])
    def test_no_more_builders_than_the_run_had_is_not_the_lever(self, recommended):
        line = _lever(capacity_recommendation=_recommends(recommended))
        assert line == f"{NOT_THE_LEVER}: the capacity recommendation supports {recommended}, and this run had 4."

    def test_more_builders_than_the_run_had_is_a_count_to_time(self):
        line = _lever(capacity_recommendation=_recommends(6))
        assert line.startswith("and more builders may take it: the capacity recommendation supports 6"), line

    def test_the_builders_line_answers_where_the_recommendation_is_withheld(self):
        pool = {'builders': 3, 'configured': (4, 4, 'off')}
        line = _lever(capacity_recommendation=_recommends(None), builder_pool_recommendation=pool)
        assert line == f"{NOT_THE_LEVER}: the Builders line supports 3, and this run had 4."

    def test_one_refusal_outranks_one_proposal(self):
        pool = {'builders': 3, 'configured': (4, 4, 'off')}
        line = _lever(capacity_recommendation=_recommends(6), builder_pool_recommendation=pool)
        assert line.startswith(NOT_THE_LEVER), line

    def test_an_oversubscribed_run_is_not_told_to_add_builders(self):
        line = _lever(capacity_recommendation=_recommends(6), capacity_verdict={'oversubscribed': True})
        assert line.startswith(NOT_THE_LEVER) and "oversubscribed" in line, line

    def test_a_pinned_element_comes_before_more_builders(self):
        line = _lever(capacity_recommendation=_recommends(6), plane2_capacity={'pinned_elements': ['core.bst']})
        assert line.startswith("but more builders is not the first step: core.bst asked"), line

    def test_memory_refuses_builders_that_the_recommendation_supports(self):
        """The envelope alone, with no `plane2_capacity`: one more builder than the run had would swap."""
        envelope = {
            'first_builders_that_does_not_fit': 5,
            'at_observed_builders': {'builders': 4},
            'host_memory_bytes': 16 * 2**30,
            'projections': [{'builders': 5, 'envelope_bytes': 20 * 2**30}],
        }
        line = _lever(capacity_recommendation=_recommends(6), memory_envelope=envelope)
        assert line.startswith("but more builders is not the first step: do NOT raise --builders on this host"), line

    def test_a_run_with_no_recommendation_claims_nothing(self):
        line = _lever()
        assert line.startswith("and nothing here measured whether more builders would take it"), line


@pytest.fixture(scope="module")
def late_start(tmp_path_factory):
    """`macro_micro` (4 builders, 2 recommended) with its last element dispatched 1 s after it was ready."""
    run = tmp_path_factory.mktemp("late-start") / "macro_micro"
    shutil.copytree(FIXTURE, run)
    path = run / "run" / "trace.json"
    trace = json.loads(path.read_text())
    last = max(trace["spans"], key=lambda span: (span["ts_us"] + span["dur_us"], span["dur_us"]))
    assert last["dur_us"] > 1_000_000, last
    last["ts_us"] += 1_000_000
    last["dur_us"] -= 1_000_000
    path.write_text(json.dumps(trace))
    return run


def test_one_report_gives_one_builders_direction(late_start):
    text = subprocess.run(
        [sys.executable, "-m", "bga.cli", "analyze", str(late_start / "run")]
        + ["--plane2", str(late_start / "plane2.json")],
        capture_output=True,
        text=True,
        check=True,
        cwd=REPO,
    ).stdout
    assert "2 builders: graph binds — below the 4 configured" in text, text
    line = re.search(r"-> [\d.]+ slot-s of that idle capacity had work ready, (.*)", text)
    assert line, text
    assert line[1] == f"{NOT_THE_LEVER}: the capacity recommendation supports 2, and this run had 4."


def test_the_page_labels_the_bucket_as_ready_work():
    """The page said "too little parallel work", which reads as nothing ready: the other idle bucket."""
    labels = (REPO / "bga" / "viewer" / "format.js").read_text()
    assert re.search(r'^  idle_underparallel: "Idle, work ready",$', labels, re.M)
