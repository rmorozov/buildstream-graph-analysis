"""UX-3088: what a reused shim pid costs is said. Every acquire is one element's or `jobserver_tokens_unmapped`'s, and
every element built is in declared against used or listed there as uncovered.
"""

import json
import re

import pytest

from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tests.unit.test_two_sandboxes_of_one_pid_are_two_everywhere import ELEMENTS, ROOT, _capture, _commands, _nameless
from tools import bst_native_build_tracer as tracer
from tools.jobserver.ledger import _credit_held, report_block
from tools.native_trace.bwrap_shim import commands_digest

OWN = {element: element for element in ELEMENTS}


def _clockless(n, row):
    return {key: value for key, value in row.items() if key != "started_monotonic"}


def _verdict(tmp_path, monkeypatch, count=3, shared=True, element_projects=None, **kwargs):
    """`(the elements analysed, {uncovered element: reason})`, over a project whose every element needs `dep.bst`."""
    return _verdict_of(tmp_path, monkeypatch, *_capture(tmp_path / "x", count, shared, **kwargs), element_projects)


def _verdict_of(tmp_path, monkeypatch, trace, named, element_projects=None):
    with open(trace) as handle:
        text = re.sub(r" dropped=\d+", " dropped=0", handle.read())  # a dropped path alone withholds an element
    with open(trace, "w") as out:
        out.write(text)
    monkeypatch.setattr(tracer, "read_declared_build_deps", lambda _dir, names: {name: ["dep.bst"] for name in names})
    monkeypatch.setattr(tracer, "read_artifact_contents", lambda _dir, deps: {dep: {"/usr/none"} for dep in deps})
    monkeypatch.setattr(tracer, "read_element_kinds", lambda _dir: {})
    monkeypatch.setattr(tracer, "discover_element_names", lambda _dir: [])
    named |= {"project_dir": str(tmp_path), "element_projects": element_projects}
    verdict = tracer.load_and_summarize(trace, **named)["declared_vs_used"]
    assert "UNCOVERED" in "\n".join(tracer._format_declared_vs_used(verdict)) or not verdict["uncovered_elements"]
    uncovered = {row["element"]: row["reason"] for row in verdict["uncovered_elements"]}
    judged = ("unused_candidates", "used", "aggregating_dependencies", "skipped")
    return {row["element"] for key in judged for row in verdict[key]} - {ROOT}, uncovered


def test_two_sandboxes_no_clock_tells_apart_leave_their_elements_listed(tmp_path, monkeypatch):
    judged, uncovered = _verdict(tmp_path, monkeypatch, 2, change=_clockless)
    assert judged == set() and set(uncovered) - {ROOT} == {"a.bst", "b.bst"}
    assert "the same process id" in uncovered["a.bst"]


def _second(digest):
    """The second sandbox says `digest` of its commands, which no log records."""
    return lambda n, row: {**row, "commands_digest": digest} if n == 1 else row


def test_only_the_element_whose_sandbox_nothing_names_is_listed(tmp_path, monkeypatch):
    """The others' logs are whole and hold no such command, so it is not theirs."""
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=_second("0" * 64))
    assert judged == {"a.bst", "c.bst"} and set(uncovered) - {ROOT} == {"b.bst"}
    assert "the same process id" in uncovered["b.bst"]


@pytest.mark.parametrize("digest, cut", ((None, ()), ("0" * 64, ("a.bst",))), ids=("no commands", "a log cut short"))
def test_an_element_that_may_own_it_is_not_judged(tmp_path, monkeypatch, digest, cut):
    """What a sandbox no one can name read must not come out as "never read" by the element it was."""
    whole = overlap._element_log
    monkeypatch.setattr(overlap, "_element_log", lambda el, cmds: whole(el, cmds)[: -40 if el in cut else None])
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=_second(digest))
    assert judged == set()  # a log cut short may hold any other one's commands too
    assert "may have been this element's" in uncovered["a.bst"] and "b.bst" in uncovered


@pytest.mark.parametrize("lag, says", ((11.5, False), (41.5, True)), ids=("nameless", "by its own commands"))
def test_a_sandbox_that_began_well_before_its_elements_logged_start_raises_the_doubt(tmp_path, monkeypatch, lag, says):
    """a.bst's two sandboxes began 10 and 30 s in, and a loaded wrapper logged its BUILD START `lag` s in."""
    own, spans = commands_digest(overlap._argv(_commands("a.bst"))), tracer.build_spans_from_wrapped_log

    def change(n, row):
        return {**row, "commands_digest": own if n or says else None}

    def late(path):
        [first, *_others] = spans(path)
        return [{**first, "start": first["start"] + lag}]

    third = {"tags": {"b.bst": "a.bst"}}  # the second sandbox's records name a.bst themselves
    trace_named = _capture(tmp_path / "x", 2, True, change=change, **third)
    monkeypatch.setattr(tracer, "build_spans_from_wrapped_log", late)
    _judged, uncovered = _verdict_of(tmp_path, monkeypatch, *trace_named)
    assert "may have been this element's" in uncovered["a.bst"]


def test_a_tag_that_a_junctions_element_has_too_names_neither(tmp_path, monkeypatch):
    project = {**OWN, "j.bst:a.bst": "sub"}
    spans = tracer.build_spans_from_wrapped_log
    twin = lambda path: [*spans(path), {**spans(path)[0], "element": "j.bst:a.bst"}]
    monkeypatch.setattr(tracer, "build_spans_from_wrapped_log", twin)
    _judged, uncovered = _verdict(tmp_path, monkeypatch, change=_clockless, tags=OWN, element_projects=project)
    assert "the same process id" in uncovered["j.bst:a.bst"]


def test_that_tag_names_neither_with_a_clock_too(tmp_path, monkeypatch):
    spans = tracer.build_spans_from_wrapped_log
    twin = lambda path: [*spans(path), {**spans(path)[0], "element": "j.bst:a.bst"}]
    monkeypatch.setattr(tracer, "build_spans_from_wrapped_log", twin)
    bare = lambda n, row: {key: value for key, value in row.items() if n or key != "commands_digest"}
    _judged, uncovered = _verdict(tmp_path, monkeypatch, change=bare, tags=OWN)
    assert "the same process id" in uncovered["a.bst"] and "the same process id" in uncovered["j.bst:a.bst"]


def test_with_no_plane_1_every_element_may_own_it(tmp_path, monkeypatch):
    trace, named = _capture(tmp_path / "x", 2, True, change=_clockless)
    alone = {key: value for key, value in named.items() if key not in ("plane1_log_path", "element_logs_dir")}
    judged, uncovered = _verdict_of(tmp_path, monkeypatch, trace, alone)
    assert not judged and set(uncovered) == {ROOT}


def test_rows_with_no_id_are_no_reused_pid():
    assert tracer._reused_shim_pids([{"invocation_id": None}, {}], [], None, None) == {}


def test_an_element_whose_whole_log_ran_no_commands_is_not_listed(tmp_path, monkeypatch):
    whole = overlap._element_log
    ran_none = "[--:--:--] START   [0000abcd] a.bst: Build\n[00:00:06] SUCCESS [0000abcd] a.bst: Build\n"
    monkeypatch.setattr(overlap, "_element_log", lambda el, cmds: ran_none if el == "a.bst" else whole(el, cmds))
    _judged, uncovered = _verdict(tmp_path, monkeypatch, change=_second("0" * 64))
    assert "b.bst" in uncovered and "a.bst" not in uncovered


def test_a_named_element_whose_opens_are_lost_is_listed(tmp_path, monkeypatch):
    read = tracer.read_opens

    def less_a(lines, windows=None):
        reader = read(lines, windows)
        for key in [key for key in reader._keys if key[1] == "7.1"]:
            del reader._keys[key]
        return reader

    monkeypatch.setattr(tracer, "read_opens", less_a)
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=_second("0" * 64))
    assert judged == {"c.bst"} and {"a.bst", "b.bst"} <= set(uncovered)


@pytest.mark.parametrize("change", (_clockless, lambda n, row: row), ids=("no clock", "a clock"))
def test_under_a_root_each_every_element_stands_under_its_own_name(tmp_path, monkeypatch, change):
    judged, uncovered = _verdict(tmp_path, monkeypatch, change=change, tags=OWN)
    assert judged | set(uncovered) == set(ELEMENTS)
    assert not any("the same process id" in reason for reason in uncovered.values())


def test_an_unnamed_sandbox_of_its_own_pid_is_no_shared_pids_loss(tmp_path, monkeypatch):
    _judged, uncovered = _verdict(tmp_path, monkeypatch, shared=False, change=_nameless)
    assert not any("the same process id" in reason for reason in uncovered.values())


def _stamp(line) -> float:
    found = re.match(r"(?:START|END) .* ts=([\d.]+)", line)
    return float(found[1]) if found else 0.0


def _tokens(tmp_path, count=3, decisions=None, acquires=(2, 3, 4), traced=3, shared=True, **kwargs):
    """The report's token table over a pool's ledger: `acquires[n]` acquires of `n + 1` tokens by the n-th sandbox's `make`."""
    tags = kwargs.get("tags") or {}
    trace, named = _capture(tmp_path / "x", count, shared, **kwargs)
    if traced < count:  # the later sandboxes left no record
        rows = [json.loads(line) for line in open(named["invocation_log_path"])]
        kept = [line for line in open(trace) if _stamp(line) < rows[traced]["started_monotonic"]]
        with open(trace, "w") as out:
            out.writelines(kept)
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(trace, **named, jobserver_reads=reads)
    tool_pids, ends, pid_to_element = reads.finish()
    ledger, chosen = [], []
    for n, element in enumerate(ELEMENTS[:count]):
        chosen.append({"pid": 7 if shared else 7 + n, "element": f"j.bst:{element}", "decision": "joined"})
        chosen[-1]["dir_tag"] = tags.get(element, ROOT)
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


def test_a_sandbox_that_left_no_record_may_hold_any_names_tokens(tmp_path):
    assert _tokens(tmp_path, 2, traced=1) == ({}, 5, 1)


@pytest.mark.parametrize("traced", (1, 2))
def test_a_name_two_sandboxes_had_credits_neither_whichever_left_a_record(tmp_path, traced):
    """UX-3431: with a pid each, the shims' rows say how many sandboxes a name had."""
    assert _tokens(tmp_path, 2, traced=traced, shared=False) == ({}, 5, 1)


@pytest.mark.parametrize("traced, held", ((2, {"j.bst:a.bst": 1, "j.bst:b.bst": 2}), (1, {"j.bst:a.bst": 1})))
def test_a_name_of_its_own_is_credited_when_its_sandbox_left_a_record(tmp_path, traced, held):
    assert _tokens(tmp_path, 2, traced=traced, shared=False, tags=OWN) == (held, 0 if traced == 2 else 3, 2 - traced)


@pytest.mark.parametrize("rows", (1, 2))
def test_a_name_none_of_whose_sandboxes_left_a_record_is_withheld(rows):
    decisions = [{"pid": 7 + n, "element": element, "dir_tag": ROOT} for n, element in enumerate(ELEMENTS[:rows])]
    assert _credit_held({ROOT: {}}, {}, decisions) == ({}, 1)


@pytest.mark.parametrize("key", ("dir_tag", "element"))
def test_a_row_no_show_qualified_counts_by_the_shims_own_spelling(key):
    """Without `bst show` a decision row has no `dir_tag`, and its `element` is the shim's."""
    decisions = [{"pid": pid, "element": "a.bst", key: "a.bst"} for pid in (7, 8)]
    assert _credit_held({"a.bst": {}}, {"a.bst": ["7"]}, decisions) == ({}, 1)
