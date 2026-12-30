"""UX-4301: the clock names an element that waited or lost its `-j`, and not one whose extra time was a queue for a CPU.

`queue.json` holds each element of rounds 344, 348 and 352 that the clock put far over its usual time beside a verdict by CPU time:
clock, CPU and queue in us, here and in each earlier build, with the speed of each machine.
"""

import json

import pytest

from bga import by_element
from bga.exceptions import EXIT_OK
from tests.unit.test_a_review_is_judged_by_its_elements import COMMENT, GATE, SPEEDS, _at, _run
from tests.unit.test_cpu_time_judges_a_review import CPU_USUAL, _cpu, _document, _plane2, home
from tests.unit.test_the_band_comes_from_the_class import REPO, SECOND, _compare

__all__ = ["home"]

REAL = json.loads((REPO / "docs/audits/data/round-356/queue.json").read_text(encoding="utf-8"))
WAITS_OR_SERIAL = [case for case in REAL if case["slowed"] in ("wait", "serial")]
CROWDED = [case for case in REAL if case["slowed"] not in ("wait", "serial")]


def _names(case):
    uid = case["element"]
    (us, cpu, queued), host = case["own"], case["host"]
    own = by_element.Cpu({uid: cpu}, "off", queued={uid: queued})
    # Two elements at the machine's usual time beside it, so each build's speed is the one that was measured.
    history = [{uid: row[0], **{f"{n}.bst": round(60 * SECOND * row[3]) for n in "xyz"}} for row in case["before"]]
    past = [by_element.Cpu({uid: row[1]}, "off", queued={uid: row[2]}) for row in case["before"]]
    clock = by_element.judge({uid: us, **{f"{n}.bst": round(60 * SECOND * host) for n in "xyz"}}, history * 4)
    assert clock["elements"][0]["element_uid"] == uid and clock["elements"][0]["stands_out"]
    return bool(by_element._by_the_clock_alone(clock, history * 4, own, past * 4))


def _id(case):
    return f"{case['build']}-{case['element'].split('/')[-1]}"


class TestTheRealBuilds:
    def test_it_holds_both_kinds(self):
        assert (len(WAITS_OR_SERIAL), len(CROWDED)) == (9, 16)

    @pytest.mark.parametrize("case", WAITS_OR_SERIAL, ids=_id)
    def test_one_that_waited_or_lost_its_j_is_named(self, case):
        assert _names(case)

    @pytest.mark.parametrize("case", CROWDED, ids=_id)
    def test_one_that_was_built_beside_more_others_is_not(self, case):
        assert not _names(case)


def _queued(run, seconds, but=(), read=(1, 0)):
    """The queue of each element in its report, `read` of its processes measured and not; an element in `but` has none recorded."""
    path = run.parent / "plane2.json"
    report = json.loads(path.read_text())
    for uid, row in report["cpu_time"]["per_element"].items():
        if uid not in but:
            row.update(runq_us=int(seconds.get(uid, 0) * SECOND), runq_measured=read[0], runq_unmeasured=read[1])
    path.write_text(json.dumps(report))
    return run


def _history(home, but=(), queue=0):
    for day, speed in enumerate(SPEEDS, 1):
        _queued(_plane2(_run(home, day, _at(speed)), _cpu(speed)), {"a.bst": queue * speed}, but)


def _says(candidate):
    code, output = _compare("@class", candidate, *GATE, *COMMENT)
    assert code == EXIT_OK, output
    return next((line for line in output.splitlines() if line.startswith("By the clock alone")), "")


class TestTheComment:
    """`a.bst` takes 120 s for its usual 60 s and 180 s of CPU: three processes at once."""

    def _twice(self, home, queue, but=()):
        return _queued(_plane2(_run(home, 20, _at(1, a=2)), _cpu(1)), {"a.bst": queue}, but)

    def test_a_queue_that_explains_it_is_not_said(self, home):
        _history(home)
        assert not _says(self._twice(home, 180))

    def test_a_wait_is_said_and_no_queue_is_offered_for_it(self, home):
        _history(home)
        said = _says(self._twice(home, 0))
        assert "`a.bst` 120.0s, usually 60.0s" in said
        assert "did not queue for a CPU that long, so it waited or ran fewer processes at once" in said

    def test_a_wait_in_a_crowd_is_still_said(self, home):
        """Its 30 s of queue is 10 s for three processes; for the 1.75 that it had on average it would be 17 s, and excuse it."""
        _history(home)
        assert "`a.bst`" in _says(self._twice(home, 30))

    @pytest.mark.parametrize("now", [True, False])
    def test_without_the_queue_times_it_is_said_with_every_cause(self, home, now):
        _history(home, () if now else ("a.bst",))
        said = _says(self._twice(home, 180, ("a.bst",) if now else ()))
        assert "`a.bst` 120.0s" in said and "or been built beside more others" in said

    @pytest.mark.parametrize("now", [True, False])
    def test_the_queue_of_a_few_of_its_processes_is_not_its_queue(self, home, now):
        """UX-4301, Codex on PR 608: one of ten measured, and none of the other nine's queue is known."""
        few = (1, 9)
        for day, speed in enumerate(SPEEDS, 1):
            _queued(_plane2(_run(home, day, _at(speed)), _cpu(speed)), {}, read=(10, 0) if now else few)
        run = _queued(_plane2(_run(home, 20, _at(1, a=2)), _cpu(1)), {}, read=few if now else (10, 0))
        assert "or been built beside more others" in _says(run)

    def test_the_queue_of_half_of_them_is(self, home):
        _history(home)
        run = _queued(_plane2(_run(home, 20, _at(1, a=2)), _cpu(1)), {}, read=(5, 5))
        assert "did not queue for a CPU that long" in _says(run)

    def test_the_document_holds_what_the_queue_added(self, home):
        _history(home)
        rows = _document(self._twice(home, 30))["by_clock"]["elements"]
        assert [(row["element_uid"], row["queue_us"]) for row in rows] == [("a.bst", 10 * SECOND)]
        assert CPU_USUAL["a.bst"] == 180

    def test_the_usual_queue_is_the_one_on_this_machine(self, home):
        """On a machine half as fast the usual 60 s of queue are 120 s."""
        _history(home, queue=60)
        run = _queued(_plane2(_run(home, 20, _at(2, a=2)), _cpu(2)), {"a.bst": 120})
        assert [row["queue_us"] for row in _document(run)["by_clock"]["elements"]] == [0]

    def test_the_queue_of_a_linker_that_older_builds_did_not_count_excuses_nothing(self, home):
        """`UX-4321`: the 180 s are the linker's as well, and no older build says what its own queued."""
        _history(home)
        run = self._twice(home, 180)
        report = json.loads((run.parent / "plane2.json").read_text())
        for uid, row in report["cpu_time"]["per_element"].items():
            left = 60 * SECOND if uid == "a.bst" else 0
            row.update(cpu_us=row["cpu_us"] + left, left_cpu_us=left)
        (run.parent / "plane2.json").write_text(json.dumps(report))
        said = _says(run)
        assert "`a.bst` 120.0s" in said and "or been built beside more others" in said

    @pytest.mark.parametrize(("cpu", "grew"), [(1.3, True), (1.2, False)])
    @pytest.mark.parametrize("known", [True, False])
    def test_more_cpu_time_than_usual_is_not_said_to_be_a_wait(self, home, cpu, grew, known):
        """Codex on PR 608: one earlier build used as much, so CPU time does not name it, and it may still be what took the time."""
        for day, speed in enumerate(SPEEDS, 1):
            took = _cpu(speed, a=1.5 if day == 1 else 1)
            _queued(_plane2(_run(home, day, _at(speed)), took), {}, () if known else ("a.bst",))
        said = _says(_queued(_plane2(_run(home, 20, _at(1, a=2)), _cpu(1, a=cpu)), {}))
        assert "`a.bst` 120.0s" in said
        assert ("done more work, waited" in said, "it used no more CPU time" in said) == (grew, known and not grew)
        assert ("built beside more others" in said) == (not known)
