"""UX-1437: the fold derives a record's command facts once, not once per accumulator.

3,335 elements, 246,603 processes, one core: the fold's `add` 4.1 s -> 3.6 s,
the report's sorted-key sha256 unchanged.
"""

import hashlib
import json

import pytest

from tests.unit.test_the_records_parse_in_pid_shards import _log, _serial
from tools import bst_native_build_tracer as tracer

# `summarize` over `_log`'s records, taken on 46463db6 before the change (b8012b98f62fdd60); UX-1439's one
# re-baseline, integer-nanosecond sums, moved it - the task file lists each field. UX-1524's `plane2/v4`
# stamp moved it again (83e4e78c3c0c633a with the stamp put back); UX-1571's `uncontended_reference` again
# (94daedc2678ae016 without it); UX-1577's `serial_wall_under_jobs_one_s` again (d63bddb0917fae31 without it);
# UX-1573's compiler-proper records in `_log` and `compile_cost_by_subtree` (4e8cff0d353bf51a without both);
# UX-2283's `runq` keys in `cpu_time` (b663bafbad60b775 without them);
# UX-3042's job sizes in `peak_memory` (cc6e1711bb7cc654 without them);
# UX-4320's kernel's count in `cpu_time` (731e951613bc254b without it), and UX-3770's join
# by the last image, which counts one `cc` per element once and not twice (3872fc52545d3338 before both);
# UX-4321's `left_cpu_us` (46614385ee34108f without it); UX-4463's `forks_cpu_us` (aabeab295a81753b without it).
_SHA_BEFORE = "96ae73b3ed7fa2af"
# `_report` over `_with_odd_commands(...)`, taken on 46463db6 (a05e1baca430f38c); re-baselined as above
# (d1f567707aa1ca32 under `plane2/v3`); UX-1571 gave `layer0/e0.bst` 100 s alone so its reference is computed, and
# sampled the others over their own processes - a new fixture, re-pinned (f9f43872238d2c3c before); UX-1577's added
# field again (cf658ab0ed4c0bdd without it); UX-1573's records and block again (c78877d6eb4c5766 without both);
# UX-2283's keys again (4e234dec8ad1450d without them);
# UX-3042's job sizes again (f6e881d824c7ca3d without them); UX-4320's count again
# (b570528ec9b71f4b without it), and UX-3770's join (8ff4d5e69e356d6b before both);
# UX-4321's key again (4f7ecac522e24cf4 without it); UX-4463's again (082cc7d3dd65c537 without it).
_SHA_ODD_BEFORE = "68e5b0c2bddbe3f1"


class _CountingPattern:
    """A regex that counts the substitutions run through it: runs of the work, not calls of the function."""

    def __init__(self, pattern):
        self.pattern = pattern
        self.runs = 0

    def sub(self, replacement, text):
        self.runs += 1
        return self.pattern.sub(replacement, text)


_ODD_COMMANDS = (
    "",
    " /usr/bin/cc -c lead.c",
    "/usr/bin/cc\t-c\ttab.c",
    "cc\t-c tab2.c",
    "/usr/bin/cc1 -c " + "x" * 300 + ".c",
    "/usr/bin/ld -o out  ",
    "/usr/bin/",
)
_ELEMENTS = ("layer0/e0.bst", "layer1/e1.bst")


def _with_odd_commands(records):
    """The log's records plus, per odd command and element, a process and a child that waits on it."""
    template = next(r for r in records if not r["open"] and r.get("cpu_us"))
    out = list(records)
    for i, cmd in enumerate(_ODD_COMMANDS):
        for j, element in enumerate(_ELEMENTS):
            pid, at, length = 5000 + 10 * i + 2 * j, 1000.0 + 1000 * i, {1: 700.0, 4: 900.0, 5: 800.0}.get(i, 500.0)
            box = {"element": element, "invocation": f"odd-{j}", "cpu_us": 1000}
            out.append(
                dict(template, pid=pid, ppid=1, cmd=cmd, start_ts=at, end_ts=at + length, duration_s=length, **box)
            )
            child = dict(template, pid=pid + 1, ppid=pid, cmd="/usr/bin/cc -c child.c", **box)
            out.append(dict(child, start_ts=at + 1, end_ts=at + 2, duration_s=1.0))
    return out


def _report(records):
    """The fold over `records`, `layer0/e0.bst` sampled serial from 100 s before the log, where it runs alone, to past
    the last process, so its starved reference is computed (UX-1571); every other element sampled over its own
    processes."""
    template = next(r for r in records if r["element"] == _ELEMENTS[0] and not r["open"])
    records = [dict(template, pid=4999, cmd="/usr/bin/cc -c early.c", start_ts=-100.0, end_ts=-1.0)] + list(records)
    windows: dict = {}
    for r in records:
        if not r["open"] and r["end_ts"] is not None:
            windows.setdefault(r["element"], []).append((r["start_ts"], r["end_ts"], 0.5, 3.0, 4.0))
    windows = {element: _disjoint(rows) for element, rows in windows.items()}
    windows[_ELEMENTS[0]] = [(-100.0, 9000.0, 0.5, 3.0, 4.0)]
    fold = tracer.Plane2Fold(cpu_windows=windows)
    for r in records:
        fold.add(r)
    return fold.report()


def _disjoint(rows):
    """Overlapping process windows merged, as the sampler's windows are."""
    out = []
    for row in sorted(rows):
        if out and row[0] <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], row[1]), *row[2:])
        else:
            out.append(row)
    return out


@pytest.fixture
def records(tmp_path):
    return _serial(_log(tmp_path / "plane2.log"))[0]


@pytest.fixture
def odd(records):
    return _with_odd_commands(records)


def _reaches_a_signature(r):
    """The two readers, restated from their own guards: the redundancy list and the serial stretches."""
    redundancy = (
        not r["open"]
        and r["element"] != "unknown"
        and not tracer._is_element_command_block(r)
        and (not tracer._is_element_name(r["element"]) or not tracer._is_element_build_driver(r["cmd"]))
    )
    stretches = (
        not r["open"]
        and r["end_ts"] is not None
        and tracer.classify_binary(tracer._binary_name(r["cmd"])) != "orchestration"
    )
    return redundancy, stretches


class TestEachCommandIsReadOnce:
    def test_a_signature_is_normalized_once_per_record_that_reaches_one(self, records, monkeypatch):
        reached = [_reaches_a_signature(r) for r in records]
        wanted = sum(a or b for a, b in reached)
        assert sum(a and b for a, b in reached), "no record reaches both readers"
        assert len({r["cmd"] for r in records}) < wanted, "no repeated command for a memo to hide behind"
        counter = _CountingPattern(tracer._NORMALIZE_PATTERNS[0][0])
        monkeypatch.setattr(tracer, "_NORMALIZE_PATTERNS", [(counter, tracer._NORMALIZE_PATTERNS[0][1])])
        fold = tracer.Plane2Fold()
        for r in records:
            fold.add(r)
        assert counter.runs == wanted

    def test_the_binary_is_split_once_per_record(self, records, monkeypatch):
        splits, names = [], []
        real_split, real_name = tracer._split_binary, tracer._binary_name
        monkeypatch.setattr(tracer, "_split_binary", lambda cmd: splits.append(cmd) or real_split(cmd))
        monkeypatch.setattr(tracer, "_binary_name", lambda cmd: names.append(cmd) or real_name(cmd))
        fold = tracer.Plane2Fold()
        for r in records:
            fold.add(r)
        assert len(splits) == len(records)
        assert names == []

    def test_a_record_with_no_command_keeps_each_spelling(self):
        facts = tracer._CommandFacts("")
        assert (facts.binary, facts.cost_binary) == ("(unknown)", "unknown")
        facts = tracer._CommandFacts("/usr/bin/")
        assert (facts.binary, facts.cost_binary) == ("", "unknown")


class TestTheReportIsTheSame:
    def test_the_sorted_key_sha_is_the_one_before(self, records):
        report = tracer.summarize(records)
        assert hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:16] == _SHA_BEFORE

    def test_odd_commands_give_the_report_before(self, odd):
        report = _report(odd)
        owners = [o["signature"] for e in report["per_element_parallelism"] for o in e["serial_owners"]]
        assert any(len(sig) == tracer._SERIAL_SIGNATURE_CHARS for sig in owners), "no signature hit the cap"
        assert hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()[:16] == _SHA_ODD_BEFORE

    def test_the_cost_accumulators_key_an_odd_command_as_they_always_did(self, odd):
        """The inline expression `_BinaryCost` and `_BlockedTime` each carried before the facts."""

        def keyed(cmd):
            return (cmd or "").split(" ", 1)[0].rpartition("/")[2] or "unknown"

        fold = tracer.Plane2Fold()
        for r in odd:
            fold.add(r)
        want = {}
        for r in odd:
            want.setdefault(r["element"], set()).add(keyed(r["cmd"]))
        assert fold.binary_cost.observed() == want
        assert "unknown" in want["layer0/e0.bst"] and "(unknown)" not in want["layer0/e0.bst"]
        assert set(fold.blocked.pair_names) == {(r["element"], keyed(r["cmd"])) for r in odd}

    def test_an_accumulator_without_facts_reads_the_same(self, records):
        def folded(make, facts):
            state = make()
            for r in records:
                state.add(r, tracer._CommandFacts(r["cmd"])) if facts else state.add(r)
            return state

        for make in (tracer._RedundantOperations, tracer._PerElementParallelism, tracer._BinaryCost):
            with_facts, without = folded(make, True), folded(make, False)
            if make is tracer._BinaryCost:
                assert with_facts.observed() == without.observed()
                assert with_facts.per_element == without.per_element
            else:
                assert with_facts.finish() == without.finish()
