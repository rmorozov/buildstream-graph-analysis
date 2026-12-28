"""UX-3940: elements that share one `build-root` are told apart in the job pool's table by their sandboxes, and a make
that logged no tokens is not said to have held them.
"""

import json

import pytest

from bga.correlate import compute_jobserver_block, compute_jobserver_per_element, jobserver_pinned
from bga.plane2 import jobserver_decisions, name_decisions
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ELEMENTS, ROOT, _capture
from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import report_block
from tools.vcpu.checks import _joined as _joined_there


def _row(pid, decision="joined", **more):
    row = {"pid": pid, "element": None, "candidates": list(ELEMENTS), "build_root": ROOT, "decision": decision}
    return {**row, "kind": None, "max_jobs": 4, **more}


def _report(rows, resolved, peak=8, **more):
    report = {"jobserver": 4, "jobserver_pool": {"mode": "dynamic", "ceiling": 4, "capacity": 4}, "project_max_jobs": 4}
    report["per_element_parallelism"] = [{"element": name, "peak_work_concurrency": peak} for name in ELEMENTS]
    correlation = {"resolved": resolved, "ambiguous": [], "unmatched": []}
    return {**report, "jobserver_decisions": rows, "invocation_correlation": correlation, **more}


def _joined(report, tokens=None):
    return {name: row["joined"] for name, row in _table(report, tokens).items()}


def _table(report, tokens=None):
    return compute_jobserver_block(report, list(ELEMENTS), tokens_by_element=tokens)["per_element"]


def test_elements_of_one_build_root_are_each_told_that_they_joined():
    """The report of a capture taken before the rows were named: its own correlation names them."""
    report = _report([_row(7), _row(8), _row(9, "pinned", max_jobs=1)], {"7": "a.bst", "8": "b.bst", "9": "c.bst"})
    table = _table(report)
    assert {name: row["verdict"] for name, row in table.items()} == {
        "a.bst": "drew",
        "b.bst": "drew",
        "c.bst": "outside the pool",
    }
    assert [row["joined"] for row in table.values()] == ["yes", "yes", "pinned"]


def test_only_the_element_that_is_pinned_is_refused_advice():
    pins = lambda *rows, **named: jobserver_pinned(_report(rows, {key[1:]: name for key, name in named.items()}))
    assert pins(_row(7), _row(9, "pinned"), _7="a.bst", _9="c.bst") == {"c.bst"}
    assert pins(_row(7), _row(9, "pinned"), _7="a.bst") == set(ELEMENTS), "each that may have the pin no one can place"
    nobodys = _row(9, "pinned", candidates=[])
    assert pins(_row(7), nobodys, _7="a.bst") == {"b.bst", "c.bst"}, "a.bst has a row of its own"
    tag = _row(9, "pinned", element="buildstream-build", qualified=False, candidates=[])
    assert pins(_row(7), tag, _7="a.bst") == {"b.bst", "c.bst"}, "the shim's tag holds nobody"
    old = [{k: v for k, v in row.items() if k not in ("candidates", "qualified")} for row in (_row(7), tag)]
    assert pins(*old, _7="a.bst") == {"buildstream-build", "b.bst", "c.bst"}, "an old row does not say that it is one"
    assert jobserver_pinned(None) == set()


def test_a_row_from_before_the_tag_was_told_from_a_name_is_named_by_its_sandbox():
    old = [
        {k: v for k, v in _row(pid, element="buildstream-build").items() if k not in ("candidates", "qualified")}
        for pid in (7, 8)
    ]
    assert _joined(_report(old, {"7": "a.bst", "8": "b.bst"})) == {
        "a.bst": "yes",
        "b.bst": "yes",
        "c.bst": "unknown_kind",
    }
    assert _joined(_report([{**old[0], "element": "c.bst"}], {"7": "a.bst"}))["c.bst"] == "yes", (
        "a name that ran stands"
    )


def test_an_element_whose_row_no_one_can_place_is_not_called_outside_the_pool():
    rows = [_row(7), _row(8, candidates=["b.bst"])]
    assert _joined(_report(rows, {"7": "a.bst"})) == {"a.bst": "yes", "b.bst": None, "c.bst": "unknown_kind"}
    anyones = [_row(7), _row(8, candidates=[], build_root=None)]
    assert _joined(_report(anyones, {"7": "a.bst"})) == {"a.bst": "yes", "b.bst": None, "c.bst": None}
    for root in (ROOT, None):
        table = compute_jobserver_per_element(["fetched.bst"], [_row(8, candidates=[], build_root=root)])
        assert table["fetched.bst"]["joined"] == "unknown_kind", "it ran nothing, so the row is not its own"


def test_a_name_that_does_not_own_the_root_is_not_taken():
    [row] = name_decisions([_row(7, candidates=["b.bst", "c.bst"])], {"7": "a.bst"})
    assert row["element"] is None and row["candidates"] == ["b.bst", "c.bst"]
    named = {**_row(7), "element": "b.bst"}
    assert name_decisions([named], {"7": "a.bst"}) == [named], "the root's one owner stands"


def test_an_integration_sandbox_does_not_speak_over_the_elements_own():
    rows = [_row(8, max_jobs=2), _row(9, "pinned", candidates=[], build_root=None, max_jobs=1)]
    for order in (rows, rows[::-1]):
        report = _report(order, {"8": "a.bst", "9": "a.bst"})
        row = _table(report)["a.bst"]
        assert (row["joined"], row["max_jobs"]) == ("yes", 2)
        assert jobserver_pinned(report) == set(), "its build takes advice"
    assert jobserver_pinned(_report(rows[1:], {"9": "a.bst"})) == {"a.bst"}, "the only row it has"


def test_two_rows_of_one_pid_are_named_only_where_each_sandbox_has_one():
    rows = [_row(7), _row(7)]
    named = {"7.1": "a.bst", "7.2": "b.bst"}
    assert [row["element"] for row in name_decisions(rows, named, {"7": 2})] == ["a.bst", "b.bst"]
    assert [row["element"] for row in name_decisions(rows, {**named, "7": "c.bst"})] == [None, None]
    assert [row["element"] for row in name_decisions(rows[:1], named, {"7": 2})] == [None], "whose row is it?"


def test_a_make_that_logged_no_token_did_not_hold_one():
    report = _report([_row(7), _row(8), _row(9)], {"7": "a.bst", "8": "b.bst", "9": "c.bst"})
    ran = {"tokens_held_p50": None, "tokens_held_max": None, "tokens_series_coverage": 0.0}
    held = {**ran, "tokens_held_p50": 2, "tokens_held_max": 3}
    assert _joined(report, {"a.bst": ran, "b.bst": held}) == {"a.bst": "yes", "b.bst": "held", "c.bst": "yes"}


@pytest.mark.parametrize("shared", (True, False), ids=("one pid", "a pid each"))
def test_a_capture_publishes_its_rows_named(tmp_path, shared):
    """From the trace, the invocation log and the shim's file, as `run` calls them."""
    trace, named = _capture(tmp_path / "x", 3, shared)
    reads = tracer.JobserverReads()
    report = tracer.load_and_summarize(trace, jobserver_reads=reads, **named)
    path = tmp_path / "decisions.jsonl"
    path.write_text("".join(json.dumps(_row(7 if shared else 7 + n)) + "\n" for n in range(3)))
    capture = dict.fromkeys(("jobserver_ledger_path", "jobserver_status_path", "plan_path", "broker_status_path"))
    capture |= {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fd", "jobserver_pool_mode": "fixed"}
    capture |= {"capacity": 4, "element_kinds_present": True, "jobserver_wrappers": []}
    block = report_block({**capture, "jobserver_decisions_path": str(path), "name_decisions": reads.name_decisions})
    assert [row["element"] for row in block["jobserver_decisions"]] == list(ELEMENTS)
    assert not any("candidates" in row for row in block["jobserver_decisions"])
    assert jobserver_decisions({**report, **block}) == block["jobserver_decisions"]


def test_a_sandbox_that_two_elements_may_own_names_no_row():
    reads = tracer.JobserverReads()
    reads.named = {"7": "unknown"}
    assert reads.name_decisions([_row(7, candidates=[])])[0]["element"] is None


def test_a_run_hands_the_report_its_sandboxes_names(tmp_path, monkeypatch):
    seen = []
    trace, named = _capture(tmp_path / "x", 2, False)

    def build(_project, _cmd, raw, **more):
        with open(raw, "w") as out, open(trace) as lines:
            out.write(lines.read())
        with open(more["jobserver_decisions_path"], "w") as out:
            out.write("".join(json.dumps(_row(pid)) + "\n" for pid in (7, 8)))
        return 0

    real = tracer.load_and_summarize
    sources = {key: named[key] for key in ("invocation_log_path", "plane1_log_path", "element_logs_dir")}
    monkeypatch.setattr(tracer, "run_traced_build", build)
    monkeypatch.setattr(tracer, "load_and_summarize", lambda *a, **k: seen.append(1) or real(*a, **{**k, **sources}))
    (tmp_path / "project.conf").write_text("name: p\n")
    out = tmp_path / "out.json"
    tracer.main(["run", "--jobserver", "4", str(tmp_path), str(out), "--", "bst", "build", "a.bst"])
    rows = json.loads(out.read_text())["jobserver_decisions"]
    assert seen and [row["element"] for row in rows] == ["a.bst", "b.bst"]


def test_a_row_the_capture_could_not_place_stays_unnamed_for_a_reader():
    """One of a reused pid's two rows was lost, and the correlation still says a name for the bare pid."""
    published = name_decisions([_row(7, "pinned")], {}, {"7": 2})
    report = _report(published, {"7": "b.bst"})
    assert jobserver_decisions(report)[0]["element"] is None
    assert _joined(report) == dict.fromkeys(ELEMENTS)


@pytest.mark.parametrize("other", ({}, {"decision": "pinned", "max_jobs": 1}, {"kind": "unknown"}))
def test_an_integration_sandbox_does_not_speak_for_a_build_no_one_could_place(other):
    report = _report([_row(7, "pinned"), _row(8, **{"candidates": [], "build_root": None, **other})], {"8": "a.bst"})
    assert _table(report)["a.bst"]["verdict"] is None and _joined(report)["a.bst"] is None


@pytest.mark.parametrize("resolved", (True, False))
def test_a_run_with_no_bst_show_reads_the_shims_tag_as_no_name(resolved):
    rows = [{**_row(pid), "element": ROOT, "qualified": False} for pid in (7, 8, 9)]
    for row in rows:
        del row["candidates"]
    names = {"7": "a.bst", "8": "b.bst", "9": "c.bst"} if resolved else {}
    assert _joined(_report(rows, names)) == dict.fromkeys(ELEMENTS, "yes" if resolved else None)


def test_naming_the_rows_takes_no_held_token_from_an_element(monkeypatch):
    """Its integration sandbox ran a make that logged none: the tokens of its build stay its own."""
    seen = []
    monkeypatch.setattr(
        "tools.jobserver.ledger._credit_held", lambda _by, _ids, rows, _of: seen.append(rows) or ({}, 0)
    )
    monkeypatch.setattr("tools.jobserver.ledger.summarize_jobserver_tokens_by_element", lambda *_a: ({}, 0))
    monkeypatch.setattr("tools.jobserver.ledger.read_jobserver_decisions", lambda _path: [_row(8)])
    capture = dict.fromkeys(("jobserver_status_path", "plan_path", "broker_status_path", "jobserver_decisions_path"))
    capture |= {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fd", "jobserver_pool_mode": "fixed"}
    capture |= {"capacity": 4, "element_kinds_present": True, "jobserver_wrappers": [], "held_invocations": {}}
    capture |= {
        "jobserver_ledger_path": "/dev/null",
        "name_decisions": lambda rows: name_decisions(rows, {"8": "a.bst"}),
    }
    assert report_block(capture)["jobserver_decisions"][0]["element"] == "a.bst"
    assert seen[0][0]["element"] is None


def test_a_reader_of_the_last_row_reads_the_builds_own():
    rows = [_row(7, element="a.bst"), _row(8, "pinned", element="a.bst", build_root=None)]
    assert _joined_there(rows, "a.bst") and _joined_there(rows[::-1], "a.bst")
