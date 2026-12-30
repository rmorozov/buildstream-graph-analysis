"""UX-4143, UX-4142, UX-4144: a build is judged by what it built, not by how much.

The first class reads the element times of round 344's 38 real builds. The others build a store: ten builds of six
elements, whose machine is slower or faster each day.
"""

import json
import re
from pathlib import Path

import pytest

from bga import by_element
from bga.exceptions import EXIT_BAND_UNAVAILABLE, EXIT_EFFICIENCY_REGRESSION, EXIT_GENERAL, EXIT_OK, EXIT_REGRESSION
from tests.unit.test_the_band_comes_from_the_class import GOLDEN, REPO, REVIEW, SECOND, _compare
from tests.unit.test_the_band_is_drawn_on_the_candidates_host import HOST_A, HOST_B

REAL = json.loads((REPO / "docs/audits/data/round-347/element_times.json").read_text(encoding="utf-8"))
SLOWED = sorted(name for name in REAL["reviews"] if re.search(r"slow(50|100)$", name))
NORMAL = sorted(name for name in REAL["reviews"] if "slow" not in name)


def _real(name):
    return by_element.judge(REAL["reviews"][name], list(REAL["history"].values()))


class TestTheRehearsal:
    def test_it_holds_what_the_round_built(self):
        assert (len(REAL["history"]), len(NORMAL), len(SLOWED)) == (15, 16, 6)

    @pytest.mark.parametrize("name", NORMAL)
    def test_no_review_that_nothing_slowed_fails(self, name):
        assert not by_element.failed(_real(name))

    @pytest.mark.parametrize("name", SLOWED)
    def test_each_one_slowed_by_half_or_more_fails(self, name):
        assert by_element.failed(_real(name))

    def test_the_limit_is_over_each_history_build_judged_by_the_others(self):
        """It was read off these, and not off the reviews."""
        times = REAL["history"]
        found = [by_element.judge(own, [t for name, t in times.items() if name != one]) for one, own in times.items()]
        assert max(row["ratio"] for row in found) < 1 + by_element.LIMIT_PCT / 100

    def test_the_one_slowed_element_is_named(self):
        found = _real("0dfe9dce-slow50")
        assert "`components/pygobject.bst` 247." in by_element.named_line(found)
        assert "gtk3" not in by_element.named_line(found), "an element at its usual time is not why"

    def test_an_element_a_little_slow_is_not_named_beside_the_slow_one(self):
        usual = {"wide.bst": 1000 * SECOND, "slow.bst": 500 * SECOND, "c.bst": 10 * SECOND, "d.bst": 10 * SECOND}
        usual["e.bst"] = 10 * SECOND
        found = by_element.judge({**usual, "wide.bst": 1100 * SECOND, "slow.bst": 1000 * SECOND}, [usual] * 10)
        assert by_element.failed(found) and "`slow.bst`" in by_element.named_line(found)
        assert "wide.bst" not in by_element.named_line(found), "x1.10 is inside the limit"


USUAL = {"a.bst": 60, "b.bst": 50, "c.bst": 40, "d.bst": 30, "e.bst": 20, "f.bst": 10}
SPEEDS = (1.0, 0.7, 1.5, 1.1, 0.9, 1.0, 1.3, 0.8, 1.0, 1.2)


def _run(home, day, took, host=HOST_A, together=False, reached=(), settings=None):
    """A stored review: `took` seconds of each element it built, one after the other, or all at once."""
    run = home / f"202609{day:02d}T000000Z" / "run"
    run.mkdir(parents=True)
    from bga import buildclass

    trace, context = (json.loads((GOLDEN / name).read_text()) for name in ("trace.json", "run-context.json"))
    at, spans = 0, []
    for uid, seconds in took.items():
        us = int(seconds * SECOND)
        spans.append(
            {**trace["spans"][0], "task_key": f"{uid}|BUILD|BUILD|0", "ts_us": at, "dur_us": us, "status": "SUCCESS"}
        )
        at += 0 if together else us
    end = max(span["ts_us"] + span["dur_us"] for span in spans)
    known = {**USUAL, **took}
    elements = [
        {"uid": uid, "cache_key": f"{uid}-{day if uid in took else 0}", "requested_target": uid == "a.bst"}
        for uid in known
    ]
    edges = [{"predecessor": one, "successor": other, "dependency_type": "build"} for one, other in reached]
    context["wall_clock"] = {**context["wall_clock"], "start_us": 0, "end_us": end}
    context.update(
        build_class=buildclass.declare("review", REVIEW),
        host_manifest=host,
        resource_capacities={"PROCESS": 6, "DOWNLOAD": 4},
        queue_summary={"build": {"processed": len(took), "skipped": 1, "failed": 0}},
        **(settings or {}),
    )
    graph = {**json.loads((GOLDEN / "graph.json").read_text()), "elements": elements, "dependencies": edges}
    for name, body in (
        ("graph.json", graph),
        ("trace.json", {**trace, "spans": spans, "phases": []}),
        ("run-context.json", context),
    ):
        (run / name).write_text(json.dumps(body))
    return run


def _at(speed, only=USUAL, **slowed):
    return {uid: USUAL[uid] * speed * slowed.get(uid[0], 1) for uid in only}


@pytest.fixture
def home(tmp_path):
    (tmp_path / "project.conf").write_text("name: ux4143\n", encoding="utf-8")
    return tmp_path / ".bga" / "runs"


def _history(home, speeds=SPEEDS, host=HOST_B, **more):
    for day, speed in enumerate(speeds, 1):
        _run(home, day, _at(speed), host, **more)


GATE = ("--elements-from-class", "--fail-on-regression")
COMMENT = ("--format", "ci-comment")


def _row(output, gate):
    return re.search(rf"^\| {gate} \| ([^|]+) \| (.+) \|$", output, re.M).groups()


class TestTheGate:
    def test_a_slow_element_fails_a_build_shorter_than_all_before_it(self, home):
        """Three of six elements, so the total is under every earlier one, on a machine that none of them had."""
        _history(home)
        candidate = _run(home, 20, _at(0.8, ("c.bst", "d.bst", "e.bst"), c=2))

        code, output = _compare("@class", candidate, *GATE, *COMMENT)

        assert code == EXIT_REGRESSION, output
        assert output.count("**REGRESSED** — 3 of 3 built elements have earlier times, and took x1.44") == 1, output
        assert "Slower: `c.bst` 64.0s, usually 32.0s on this machine (x2.00)" in output
        assert _row(output, "Element times") == (
            "FAIL",
            "x1.44 of the expected time, limit x1.15; by the clock, for this build has no CPU times",
        )
        assert _row(output, "Wall-clock regression")[0] == "not applied"

    @pytest.mark.parametrize("speed", [0.5, 1.0, 2.0])
    def test_a_build_that_only_its_machine_slowed_passes(self, home, speed):
        _history(home)
        code, output = _compare("@class", _run(home, 20, _at(speed)), *GATE, *COMMENT)

        assert code == EXIT_OK and _row(output, "Element times")[0] == "pass", output
        assert ("The median element took x" in output) == (speed == 2.0)

    def test_a_small_element_much_slower_is_named_and_passes(self, home):
        _history(home)
        code, output = _compare("@class", _run(home, 20, _at(1, f=2.5)), *GATE, *COMMENT)

        assert code == EXIT_OK, output
        assert (
            "though the elements together are within the limit: `f.bst` 25.0s, usually 10.0s on this machine (x2.50)"
            in output
        )

    @pytest.mark.parametrize("builds, only, why", [
        (9, USUAL, "9 earlier builds of its class can be read, 10 are needed"),
        (10, ("a.bst", "b.bst"), "2 of its 2 elements of 2 s or more took that long before, 3 are needed"),
    ])  # fmt: skip
    def test_with_too_little_to_go_by_it_says_so_and_passes(self, home, builds, only, why):
        _history(home, SPEEDS[:builds])
        code, output = _compare("@class", _run(home, 20, _at(1, only, a=3)), *GATE, *COMMENT)

        assert code == EXIT_OK, output
        assert f"**NOT JUDGED** — {why}" in output and f"Element gate NOT APPLIED: {why}. This is not a pass." in output
        assert _row(output, "Element times") == ("not applied", why)

    def test_builds_with_other_settings_are_left_out(self, home):
        _history(home, settings={"native_max_jobs": 2})
        candidate = _run(home, 20, _at(1), settings={"native_max_jobs": 8})
        code, output = _compare("@class", candidate, *GATE, *COMMENT)

        assert (
            code == EXIT_OK and "0 earlier builds of its class can be read, 10 are needed, 10 more had other" in output
        )

    def test_the_threshold_moves_the_limit(self, home):
        _history(home)
        candidate = _run(home, 20, _at(1, b=1.5))  # 25 s over 210
        assert _compare("@class", candidate, *GATE)[0] == EXIT_OK
        assert _compare("@class", candidate, *GATE, "--regression-threshold", "10")[0] == EXIT_REGRESSION

    def test_without_the_gate_nothing_fails_and_the_document_holds_the_reading(self, home):
        _history(home)
        candidate = _run(home, 20, _at(1, a=2))
        code, output = _compare("@class", candidate, "--elements-from-class", "--format", "json")

        found = json.loads(output[output.index("{") :])["element_history"]
        assert code == EXIT_OK and found["verdict_kind"] == "regressed"
        assert (found["builds_n"], found["judged_n"], found["total_withheld"]) == (10, 6, "other-host")
        assert found["elements"][0]["element_uid"] == "a.bst" and found["beyond_us"] == pytest.approx(
            60 * SECOND, rel=0.01
        )
        text = _compare("@class", candidate, "--elements-from-class")[1]
        assert "By element: 6 of 6 built elements have earlier times" in text

    @pytest.mark.parametrize("slow, only, verdict", [
        (2, ("c.bst", "d.bst", "e.bst"), "REGRESSED"),
        (1, ("c.bst", "d.bst", "e.bst"), "NO SIGNIFICANT CHANGE"),
        (1, ("c.bst", "d.bst"), "NOT JUDGED"),
    ])  # fmt: skip
    def test_the_text_and_the_comment_give_one_verdict(self, home, slow, only, verdict):
        """The total of each is far under the baseline's, and is no verdict."""
        _history(home)
        candidate = _run(home, 20, _at(0.8, only, c=slow))
        text = _compare("@class", candidate, *GATE)[1]
        assert f"Verdict: {verdict}\n" in text and "IMPROVED" not in text and "The total is not judged: " in text
        assert f"**{verdict}** — " in _compare("@class", candidate, *GATE, *COMMENT)[1]

    @pytest.mark.parametrize("slow, named", [(3, ["c.bst"]), (1.3, [])])
    def test_the_next_step_is_of_the_elements_and_not_of_the_total(self, home, slow, named):
        """Both totals are called slower than the baseline's, by an element that alone is not over the limit in the second."""
        _history(home)
        output = _compare("@class", _run(home, 20, _at(1.2, c=slow)), *GATE, "--format", "json")[1]
        found = json.JSONDecoder().raw_decode(output[output.index("{") :])[0]
        steps = [step for step in found["next_steps"] if step["argv"][1] == "blast"]
        assert found["verdict_kind"] == "regressed" and [step["argv"][2] for step in steps] == named
        assert {step["follows_from"] for step in steps} <= {"element_history"}

    def test_a_window_under_what_it_needs_is_a_usage_error(self, home):
        _history(home)
        assert _compare("@class", _run(home, 20, _at(1)), "--elements-from-class", "9")[0] == EXIT_GENERAL

    def test_a_class_with_no_earlier_build_is_refused(self, home):
        assert _compare("@class", _run(home, 20, _at(1)), *GATE)[0] == EXIT_BAND_UNAVAILABLE


BOTH = (*GATE, "--band-from-class")


class TestTheTotalBesideIt:
    def test_every_element_slower_at_once_fails_by_the_builds_of_the_same_elements(self, home):
        _history(home, (1.0, 1.01, 0.99, 1.0, 1.01, 0.99, 1.0, 1.02, 0.98, 1.0), HOST_A)
        code, output = _compare("@class", _run(home, 20, _at(1.5)), *BOTH, *COMMENT)

        assert code == EXIT_REGRESSION, output
        assert _row(output, "Element times")[0] == "pass" and _row(output, "Wall-clock regression")[0] == "FAIL"

    def test_a_slow_element_is_named_and_not_called_a_pass_where_the_total_fails(self, home):
        _history(home, (1.0,) * 10, HOST_A)
        code, output = _compare("@class", _run(home, 20, _at(1.5, f=2.5)), *BOTH, *COMMENT)

        assert code == EXIT_REGRESSION and "**REGRESSED**" in output, output
        assert _row(output, "Element times")[0] == "pass" and "`f.bst` 37.5s, usually 15.0s" in output
        assert "whole passes" not in output

    def test_a_band_that_the_caller_picked_is_refused(self, home):
        """Nothing says that its builds built these elements."""
        _history(home, (1.0,) * 10, HOST_A)
        picked = [f"--baseline-run={home / f'202609{day:02d}T000000Z' / 'run'}" for day in (1, 2, 3)]
        code, output = _compare("@class", _run(home, 20, {**_at(1), "wide.bst": 500}), *GATE, *picked)

        assert code == EXIT_GENERAL and "Pass --band-from-class" in output, output

    def test_builds_of_other_elements_draw_no_band(self, home):
        _history(home, (1.0,) * 10, HOST_A)
        candidate = _run(home, 20, {**_at(1), "wide.bst": 500})
        code, output = _compare("@class", candidate, *BOTH, *COMMENT)

        assert code == EXIT_OK, output
        why = "0 earlier builds on this kind of machine built the same elements, 4 are needed"
        assert _row(output, "Wall-clock regression") == ("not applied", why)
        assert "REGRESSED" not in output and "fixed 1% rule" not in output

    def test_the_baseline_is_one_that_built_the_same_where_there_is_one(self, home):
        _history(home, (1.0,) * 4, HOST_A)
        _run(home, 11, _at(1, ("a.bst",)), HOST_A)
        output = _compare("@class", _run(home, 20, _at(1)), *BOTH)[1]
        assert "Baseline: 20260904T000000Z" in output

    def test_a_little_more_work_is_the_same_work(self):
        assert by_element.did_one_work({"a": 100, "b": 1}, {"a": 100})
        assert not by_element.did_one_work({"a": 100, "b": 2}, {"a": 100})
        assert not by_element.did_one_work({"a": 100}, {"a": 100, "b": 2})
        assert not by_element.did_one_work({"a": 100}, None)


EFFICIENCY = ("--fail-on-efficiency-regression", *COMMENT)


class TestOccupancyIsOfOneSetOfElements:
    """UX-4142."""

    def test_a_build_of_a_few_in_a_row_does_not_fail(self, home):
        baseline = _run(home, 1, _at(1), together=True)
        code, output = _compare(baseline, _run(home, 2, _at(1, ("d.bst", "e.bst"))), *EFFICIENCY)

        assert code == EXIT_OK, output
        status, why = _row(output, "Whole-build efficiency")
        assert status == "not applied" and "the two runs built different elements" in why
        assert (
            "Efficiency gate NOT APPLIED" in output
            and "the two runs built different elements" in output.split("NOT APPLIED")[1]
        )

    def test_one_that_builds_more_is_not_judged_either(self, home):
        baseline = _run(home, 1, _at(1, ("a.bst", "b.bst")), together=True)
        assert _compare(baseline, _run(home, 2, _at(1)), *EFFICIENCY)[0] == EXIT_OK

    def test_the_same_elements_one_after_another_still_fail(self, home):
        baseline = _run(home, 1, _at(1), together=True)
        candidate = _run(home, 2, _at(1), reached=[("a.bst", "b.bst")])
        assert _compare(baseline, candidate, *EFFICIENCY)[0] == EXIT_EFFICIENCY_REGRESSION

    def test_an_element_new_in_the_project_still_counts(self, home):
        baseline = _run(home, 1, _at(1), together=True)
        candidate = _run(home, 2, {**_at(1), "new.bst": 30})
        assert _compare(baseline, candidate, *EFFICIENCY)[0] == EXIT_EFFICIENCY_REGRESSION


class TestTheRowSaysWhyItPassed:
    """UX-4144."""

    def _said(self, home, seconds):
        """Four earlier builds near 100 s, one of 300 s that built another element, and a candidate."""
        for day, took in enumerate((98, 100, 102, 101), 1):
            _run(home, day, {"a.bst": took})
        _run(home, 5, {"b.bst": 300})
        baseline = _run(home, 6, {"a.bst": 100})
        candidate = _run(home, 20, {"a.bst": 100, "c.bst": seconds - 100} if seconds > 100 else {"a.bst": seconds})
        code, output = _compare(baseline, candidate, "--band-from-class", "--fail-on-regression", *COMMENT)
        assert code == EXIT_OK, output
        return _row(output, "Wall-clock regression")[1]

    def test_over_the_band_it_names_the_build_that_took_as_long(self, home):
        said = self._said(home, 250)
        assert "passes because the earlier build `20260905T000000Z` took 300.0s; it is over the band" in said
        assert "within" not in said

    def test_inside_the_band_it_says_within(self, home):
        assert "— within the band from baseline 5 runs" in self._said(home, 100)

    def test_under_the_band_it_says_under(self, home):
        assert "— under the band from baseline 5 runs" in self._said(home, 50)


def test_the_guides_and_the_kit_state_the_numbers_the_code_has():
    for name in ("pilot.md", "ci-comment.md"):
        text = " ".join((Path(REPO) / "docs/guides" / name).read_text(encoding="utf-8").split())
        assert (
            f"over {1 + by_element.LIMIT_PCT / 100:.2f} times" in text
            and f"{by_element.MIN_BUILDS} earlier builds" in text
        )
    kit = (REPO / "examples/ci/bga-pilot.sh").read_text(encoding="utf-8")
    assert f"PILOT_ELEMENT_WINDOW:={by_element.DEFAULT_WINDOW}" in kit
