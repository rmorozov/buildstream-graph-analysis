"""UX-3088: what a reused shim pid costs is said. Every acquire is one element's or `jobserver_tokens_unmapped`'s, and
every element built is in declared against used or listed there as uncovered.
"""

import json

import pytest

from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ELEMENTS, ROOT, _capture, _nameless
from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import report_block

OWN = {element: element for element in ELEMENTS}


def _clockless(n, row):
    return {key: value for key, value in row.items() if key != "started_monotonic"}


def _verdict(tmp_path, monkeypatch, count=3, shared=True, **kwargs):
    """`(the elements analysed, {uncovered element: reason})`, over a project whose every element needs `dep.bst`."""
    trace, named = _capture(tmp_path / "x", count, shared, **kwargs)
    monkeypatch.setattr(tracer, "read_declared_build_deps", lambda _dir, names: {name: ["dep.bst"] for name in names})
    monkeypatch.setattr(tracer, "read_artifact_contents", lambda _dir, deps: {dep: {"/usr/none"} for dep in deps})
    monkeypatch.setattr(tracer, "read_element_kinds", lambda _dir: {})
    monkeypatch.setattr(tracer, "discover_element_names", lambda _dir: [])
    verdict = tracer.load_and_summarize(trace, **named, project_dir=str(tmp_path))["declared_vs_used"]
    assert "UNCOVERED" in "\n".join(tracer._format_declared_vs_used(verdict)) or not verdict["uncovered_elements"]
    uncovered = {row["element"]: row["reason"] for row in verdict["uncovered_elements"]}
    judged = ("unused_candidates", "used", "aggregating_dependencies", "skipped")
    return {row["element"] for key in judged for row in verdict[key]}, uncovered


def test_two_sandboxes_no_clock_tells_apart_leave_their_elements_listed(tmp_path, monkeypatch):
    judged, uncovered = _verdict(tmp_path, monkeypatch, 2, change=_clockless)
    assert judged - {ROOT} == set() and set(uncovered) - {ROOT} == {"a.bst", "b.bst"}
    assert "the same process id" in uncovered["a.bst"]


def test_only_the_element_whose_sandbox_nothing_names_is_listed(tmp_path, monkeypatch):
    change = lambda n, row: _nameless(n, row) if n == 1 else row
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=change)
    assert {"a.bst", "c.bst"} <= judged | set(uncovered)
    assert [element for element, reason in uncovered.items() if "the same process id" in reason] == ["b.bst"]


@pytest.mark.parametrize("change", (_clockless, lambda n, row: row), ids=("no clock", "a clock"))
def test_under_a_root_each_every_element_stands_under_its_own_name(tmp_path, monkeypatch, change):
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=change, tags=OWN)
    assert judged | set(uncovered) == set(ELEMENTS)
    assert not any("the same process id" in reason for reason in uncovered.values())


def test_an_unnamed_sandbox_of_its_own_pid_is_no_shared_pids_loss(tmp_path, monkeypatch):
    _judged, uncovered = _verdict(tmp_path, monkeypatch, shared=False, change=_nameless)
    assert not any("the same process id" in reason for reason in uncovered.values())


def _tokens(tmp_path, count=3, decisions=None, acquires=(2, 3, 4), **kwargs):
    """The report's token table over a pool's ledger: `acquires[n]` acquires of `n + 1` tokens by the n-th sandbox's `make`."""
    tags = kwargs.get("tags") or {}
    trace, named = _capture(tmp_path / "x", count, True, **kwargs)
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(trace, **named, jobserver_reads=reads)
    tool_pids, ends, pid_to_element = reads.finish()
    ledger, chosen = [], []
    for n, element in enumerate(ELEMENTS[:count]):
        chosen.append({"pid": 7, "element": f"j.bst:{element}", "decision": "joined"})
        for at in range(acquires[n]):
            row = {"pid": 3, "inv": f"{n}", "element": tags.get(element, ROOT), "tool": "gcc", "tokens": n + 1}
            ledger += [{**row, "event": event, "t": 100.0 * n + at + late} for event, late in _HELD]
    paths = {"jobserver_ledger_path": ledger, "jobserver_decisions_path": chosen if decisions is None else decisions}
    for name, rows in paths.items():
        paths[name] = str(tmp_path / name)
        with open(paths[name], "w") as out:
            out.writelines(json.dumps(row) + "\n" for row in rows)
    capture = dict.fromkeys(("jobserver_status_path", "plan_path", "broker_status_path"))
    capture |= {"jobserver": 4, "jobserver_seed": 3, "jobserver_auth": "fd", "jobserver_pool_mode": "fixed"}
    capture |= {"capacity": 4, "element_kinds_present": True, "jobserver_wrappers": [], **paths}
    capture |= {"pid_to_element": pid_to_element, "tool_pids": tool_pids, "element_ends": ends}
    block = report_block({**capture, **reads.held()})
    held = {name: record["tokens_held_max"] for name, record in block["jobserver_tokens_by_element"].items()}
    credited = sum(acquires[at] for at, element in enumerate(ELEMENTS) if f"j.bst:{element}" in held)
    assert credited + block["jobserver_tokens_unmapped"] == sum(acquires[:count]), "an acquire is lost"
    return held, block["jobserver_tokens_unmapped"], block["jobserver_tokens_withheld"]


_HELD = (("acquire", 0.1), ("release", 0.6))


@pytest.mark.parametrize("count", (2, 3))
def test_sandboxes_told_apart_are_each_credited(tmp_path, count):
    held, unmapped, withheld = _tokens(tmp_path, count, tags=OWN)
    assert held == dict(zip([f"j.bst:{element}" for element in ELEMENTS[:count]], (1, 2, 3)))
    assert (unmapped, withheld) == (0, 0)


def test_sandboxes_no_clock_tells_apart_are_counted_as_unmapped(tmp_path):
    assert _tokens(tmp_path, 2, change=_clockless, tags=OWN) == ({}, 5, 2)


def test_a_name_every_sandbox_has_is_counted_as_unmapped(tmp_path):
    assert _tokens(tmp_path) == ({}, 9, 1)


def test_a_pid_that_lacks_a_decision_row_credits_no_sandbox(tmp_path):
    two = [{"pid": 7, "element": element, "decision": "joined"} for element in ELEMENTS[:2]]
    assert _tokens(tmp_path, decisions=two, tags=OWN) == ({}, 9, 3)
