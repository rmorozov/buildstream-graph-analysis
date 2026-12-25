"""UX-3621: an element an action cache answered is named, and its missing time hides no slowdown and is no speedup."""

import json
import pathlib
import re
import subprocess
from types import SimpleNamespace

import pytest

from bga import compare, reused
from bga.cli import main
from tools import _run_context_common as common
from tools import bst_native_build_tracer as tracer
from tools.reuse import log as reuse_log

REPO = pathlib.Path(__file__).resolve().parents[2]
S = 1_000_000
#: One chain on one builder, so the build is as long as the sum: 10 elements of 10 s, `a` and `b` of 40 s.
BASE = {"a.bst": 40 * S, "b.bst": 40 * S, **{f"e{i}.bst": 10 * S for i in range(10)}}
TOOK = {"answered": 1, "ran": 0, "answered_at": [0]}
#: BuildStream runs a dependency's integration commands first: they were answered, and the element's own ran.
PARTLY = {"answered": 1, "ran": 1, "answered_at": [0]}


def _run(tmp_path, name, times, reused=None, keys=None, idle=0, unread=0, beside=None):
    run_dir = tmp_path / name
    run_dir.mkdir()
    identity = {"manifest_hash": "toy", "targets": ["e9.bst"]}
    spans, at = [], 0
    order = sorted(times, key=lambda uid: uid not in ("a.bst", beside)) if beside else list(times)
    for uid in order:
        dur = times[uid]
        together = beside and uid in ("a.bst", beside)  # the two run side by side, before everything else
        spans.append(
            {
                "task_key": f"{uid}|BUILD|BUILD|0",
                "ts_us": 0 if together else at,
                "dur_us": dur,
                "resources": ["PROCESS"],
                "primary_resource": "PROCESS",
            }
        )
        at = max(at, dur) if together else at + dur + idle
    host = {"schema": "host/v2", "cpu_model": "Xeon", "cpu_count": 4, "memory_bytes": 16 << 30}
    context = {
        "trace_epsilon_us": 1000,
        "resource_capacities": {"PROCESS": 2 if beside else 1},
        "max_jobs": 1,
        "native_max_jobs": 4,
        "run_identity": identity,
        "wall_clock": {"start_us": 0, "end_us": at},
        "host_manifest": host,
        **({} if reused is None else {"reused_commands": {"elements": reused, "asked": True, "logs_unread": unread}}),
    }
    (run_dir / "run-context.json").write_text(json.dumps(context))
    chain = [uid for uid in order if not (beside and uid in ("a.bst", beside))]
    pairs = list(zip(chain, chain[1:])) + ([("a.bst", chain[0]), (beside, chain[0])] if beside else [])
    graph = {
        "elements": [
            {"uid": uid, "requested_target": uid == "e9.bst", "cache_key": (keys or {}).get(uid, f"key-{uid}")}
            for uid in order
        ],
        "dependencies": [{"predecessor": a, "successor": b, "type": "build"} for a, b in pairs],
        "run_identity_hash": "toy",
    }
    (run_dir / "graph.json").write_text(json.dumps(graph))
    (run_dir / "trace.json").write_text(json.dumps({"run_identity_hash": "toy", "spans": spans, "phases": []}))
    return str(run_dir)


@pytest.fixture
def compared(tmp_path, capsys):
    """`(document, text, exit code of the gate, what the gate said)` of a baseline against `times`."""

    def go(times, reused, baseline=None, taken=None, flags=(), new=None, **how):
        moved = new or [uid for uid in BASE if times[uid] != BASE[uid] or uid in reused]
        pair = [
            _run(tmp_path, "base", {**BASE, **(baseline or {})}, taken),
            _run(tmp_path, "cand", times, reused, dict.fromkeys(moved, "new"), **how),
        ]
        assert main(["compare", *pair, "--format", "json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert main(["compare", *pair]) == 0
        text = capsys.readouterr().out
        code = main(["compare", *pair, "--fail-on-regression", "--allow-mismatch", *flags])
        return document, text, code, capsys.readouterr()

    return go


def _row(document, uid):
    return next(row for row in document["element_deltas"]["rows"] if row["element_uid"] == uid)


class TestTheComparison:
    def test_a_slower_element_is_seen_behind_two_answered_ones(self, compared):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S, "e3.bst": 30 * S}
        document, text, code, _ = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert document["candidate"]["total_duration_us"] < document["baseline"]["total_duration_us"]
        assert document["verdict_kind"] == "regressed" and code == 4
        assert document["reused"] == {
            "elements": {"a.bst": "candidate", "b.bst": "candidate"},
            "baseline_us": 80 * S,
            "candidate_us": 4 * S,
            "read_total_us": 200 * S,
            "read_delta_us": 20 * S,
            "read_delta_share": pytest.approx(20 / 180),
            "hidden_share": pytest.approx(0.2 * 80 / 200),
            "settles": True,
        }
        assert "the candidate took stored output for 2 elements that the baseline built: a.bst, b.bst" in text
        assert "124.0s is read as 200.0s" in text
        assert re.search(r"REGRESSED.*\+20\.\d+", text) and "(-" not in text.split("Certified Floors")[0]

    def test_the_answered_elements_are_no_speedup(self, compared):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S}
        document, text, code, _ = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert document["verdict_kind"] == "different_work" and code == 0
        assert document["reused"]["read_delta_us"] == 0
        assert "IMPROVED" not in text
        for uid in ("a.bst", "b.bst"):
            row = _row(document, uid)
            assert (row["presence"], row["delta_us"], row["verdict_kind"]) == ("reused", None, "not_comparable")
        assert document["element_deltas"]["counts"]["reused"] == 2
        assert document["element_deltas"]["counts"]["shrank"] == 0

    def test_an_element_that_ran_again_is_no_slowdown(self, compared):
        """The baseline took it from the cache, the candidate built it."""
        document, _, code, _ = compared(dict(BASE), {}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert document["reused"]["elements"] == {"a.bst": "baseline"}
        assert document["reused"]["read_delta_us"] == 0
        assert document["verdict_kind"] == "different_work" and code == 0

    def test_answered_in_both_runs_is_an_ordinary_element(self, compared):
        times = {**BASE, "a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert "reused" not in document and _row(document, "a.bst")["presence"] == "both"
        assert document["verdict_kind"] == "no_significant_change" and code == 0

    @pytest.mark.parametrize("taken", [{}, {"a.bst": PARTLY}])
    def test_an_element_answered_in_part_is_judged(self, compared, taken):
        document, _, code, _ = compared({**BASE, "a.bst": 100 * S}, {"a.bst": PARTLY}, taken=taken)
        assert "reused" not in document and _row(document, "a.bst")["delta_us"] == 60 * S
        assert document["verdict_kind"] == "regressed" and code == 4

    def test_an_element_answered_in_part_is_no_speedup(self, compared):
        document, *_ = compared({**BASE, "a.bst": 5 * S}, {"a.bst": PARTLY})
        assert document["reused"]["elements"] == {"a.bst": "candidate"}
        assert document["verdict_kind"] == "different_work"

    @pytest.mark.parametrize(
        "was, now, before, after, side",
        [
            (PARTLY, TOOK, 39, 2, "candidate"),
            (TOOK, PARTLY, 2, 39, "baseline"),
            ({**PARTLY, "answered_at": [1]}, PARTLY, 39, 4, "candidate"),
            (PARTLY, PARTLY, 39, 4, None),
            (TOOK, TOOK, 30, 3, None),
            (None, PARTLY, 40, 37, None),
            (PARTLY, None, 40, 90, None),
        ],
    )
    def test_the_same_number_answered_is_not_the_same_commands(self, was, now, before, after, side):
        assert reused._side(was, now, before, after) == side

    def test_what_was_lost_between_elements_is_judged_by_neither(self, compared):
        """The verdict and the gate agree: idle time is in no element, and the total alone cannot be read."""
        document, _, code, _ = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, idle=8 * S)
        assert document["verdict_kind"] == "different_work" and code == 0

    @pytest.mark.parametrize("answered_in", ["candidate", "baseline"])
    def test_a_movement_that_an_emptier_machine_makes_is_named_by_nobody(self, compared, answered_in):
        """Two thirds answered, and what is left ran a fifth faster or slower: a freedesktop-sdk update that changed nothing."""
        most = dict.fromkeys(("a.bst", "b.bst", "e0.bst", "e1.bst", "e2.bst", "e3.bst"), TOOK)
        fast = {uid: 2 * S if uid in most else round(us * 0.8) for uid, us in BASE.items()}
        if answered_in == "candidate":
            document, text, code, said = compared(fast, most)
        else:
            document, text, code, said = compared(dict(BASE), {}, baseline=fast, taken=most, new=list(BASE))
        assert document["reused"]["read_delta_us"] and not document["reused"]["settles"]
        assert document["verdict_kind"] == "different_work" and code == 0
        assert "would not show" in text and "hides a change under about" in said.err
        assert "hides a change under about" in document["verdict_provenance"]["rule"]["sentence"]

    def test_an_element_only_one_run_built_is_in_the_read_total(self, tmp_path):
        old, new = {**BASE, "gone.bst": 6 * S}, {**BASE, "a.bst": 2 * S, "more.bst": 90 * S}
        pair = [_run(tmp_path, "base", old), _run(tmp_path, "cand", new, {"a.bst": TOOK}, {"a.bst": "new"})]
        assert compare.compare_runs(*pair).reused["read_total_us"] == 270 * S
        pair = [_run(tmp_path, "b2", new, {"a.bst": TOOK}), _run(tmp_path, "c2", old, None, {"a.bst": "new"})]
        assert compare.compare_runs(*pair).reused["read_delta_us"] == -84 * S

    def test_an_element_only_the_baseline_built_is_different_work(self, tmp_path):
        old, new = {**BASE, "gone.bst": 60 * S}, {**BASE, "a.bst": 2 * S}
        pair = [_run(tmp_path, "base", old), _run(tmp_path, "cand", new, {"a.bst": TOOK}, {"a.bst": "new"})]
        found = compare.compare_runs(*pair)
        assert found.reused["settles"] and found.verdict_kind == "different_work"

    def test_the_gate_names_the_machine_only_where_it_moved(self, compared):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S, "e3.bst": 40 * S}
        *_, said = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert "Regression gate FAILED" in said.err and "once the machine's part" not in said.err

    def test_the_efficiency_of_other_work_is_not_gated(self, compared):
        flags = ("--fail-on-efficiency-regression",)
        *_, code, said = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, flags=flags)
        assert code == 0 and "Efficiency gate NOT APPLIED: --fail-on-efficiency-regression" in said.err
        assert "one run took stored output" in said.err

    def test_the_comment_says_it_too(self, compared):
        flags = ("--fail-on-efficiency-regression", "--format", "ci-comment")
        *_, said = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, flags=flags)
        assert "their occupancy is not of the same work" in said.out

    def test_the_verdicts_own_reason_cites_the_total_it_read(self, compared):
        document, *_ = compared({**BASE, "a.bst": 2 * S, "e3.bst": 40 * S}, {"a.bst": TOOK})
        cited = [row["path"] for row in document["verdict_provenance"]["evidence"]]
        assert "reused.read_total_us" in cited
        assert "+16.7%" in document["verdict_provenance"]["rule"]["sentence"]

    def test_a_slower_element_beside_the_answered_one_made_the_build_no_longer(self, tmp_path):
        """`e3` 10 to 30 s next to `a`, 40 s at baseline time: nothing on the wall."""
        base = _run(tmp_path, "base", BASE, beside="e3.bst")
        times = {**BASE, "a.bst": 2 * S, "e3.bst": 30 * S}
        cand = _run(tmp_path, "cand", times, {"a.bst": TOOK}, {"a.bst": "new", "e3.bst": "new"}, beside="e3.bst")
        found = compare.compare_runs(base, cand)
        assert found.reused["read_delta_us"] == 0

    def test_the_machines_ratio_is_read_without_them(self, compared):
        """The unchanged elements ran x1.2; the answered one is put back at x1.2 of its baseline, and nothing is left over."""
        times = {uid: round(us * 1.2) for uid, us in BASE.items()} | {"a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, new=["a.bst", "b.bst"])
        assert document["shift_discount"]["same_key_max"] == pytest.approx(1.2)
        assert document["shift_discount"]["rekeyed"]["n"] == 1
        assert document["reused"]["read_total_us"] == 216 * S
        assert document["verdict_kind"] == "host_speed" and code == 0

    def test_a_comparison_without_a_record_says_nothing_new(self, compared):
        document, text, code, _ = compared({**BASE, "e3.bst": 30 * S}, {})
        assert "reused" not in document and "stored output" not in text
        assert "reused" not in document["element_deltas"]["counts"]
        assert document["verdict_kind"] == "regressed" and code == 4

    def test_the_comment_reads_the_same_total(self, compared):
        times = {**BASE, "a.bst": 2 * S, "e3.bst": 30 * S}
        *_, said = compared(times, {"a.bst": TOOK}, flags=("--format", "ci-comment"))
        assert "180.0s → 200.0s" in said.out and "+20.0s (+11.1%)" in said.out
        assert "took stored output for 1 element that the baseline built: a.bst" in said.out


def test_a_pair_whose_tasks_are_unread_is_read_by_no_gate(monkeypatch, compared):
    attach = compare._attach_tasks
    monkeypatch.setattr(
        "bga.compare._attach_tasks", lambda result, one: (attach(result, one), delattr(result, "recorded"))
    )
    document, _, code, said = compared({**BASE, "a.bst": 2 * S, "e3.bst": 30 * S}, {"a.bst": TOOK})
    assert document["verdict_kind"] == "not_comparable" and "reused" in document["low_confidence_reasons"]
    assert code == 0 and "not applied" in said.err


class TestTheBand:
    def _judged(self, tmp_path, capsys, history, reused=None, **times):
        pair = [
            _run(tmp_path, "base", BASE),
            _run(tmp_path, "cand", {**BASE, "e3.bst": 60 * S, **times}, reused, {"e3.bst": "new"}),
        ]
        runs = [_run(tmp_path, f"n{at}", *run) for at, run in enumerate(history)]
        argv = ["compare", *pair, *(f"--baseline-run={run}" for run in runs)]
        assert main([*argv, "--format", "json"]) == 0
        document = json.loads(capsys.readouterr().out)
        assert main(argv) == 0
        text = capsys.readouterr().out
        assert main([*argv, "--format", "ci-comment"]) == 0
        return document, text, capsys.readouterr().out

    CLEAN = [({**BASE, "a.bst": (40 + at % 2) * S},) for at in range(4)]
    ANSWERED = [({**BASE, "a.bst": 2 * S, "b.bst": 2 * S}, {"a.bst": TOOK, "b.bst": TOOK})] * 2

    def test_a_run_with_answers_does_not_widen_it(self, tmp_path, capsys):
        document, text, comment = self._judged(tmp_path, capsys, [*self.CLEAN, *self.ANSWERED])
        assert document["baseline_band"]["n"] == 4 and document["baseline_band"]["low_us"] > 170 * S
        assert document["baseline_band_skipped_for_reuse"] == 2
        assert document["verdict_kind"] == "regressed"
        assert "2 baseline runs left out" in text and "2 baseline runs left out" in comment

    def test_a_run_answered_in_part_stays_in_it(self, tmp_path, capsys):
        history = [(times, {"a.bst": PARTLY}) for (times,) in self.CLEAN]
        document, text, _ = self._judged(tmp_path, capsys, history)
        assert document["baseline_band"]["n"] == 4 and "left out" not in text
        assert "baseline_band_skipped_for_reuse" not in document

    def test_the_gate_on_the_band_reads_the_same_total(self, tmp_path, capsys):
        document, *_ = self._judged(tmp_path, capsys, self.CLEAN, {"a.bst": TOOK}, **{"a.bst": 2 * S})
        assert document["candidate"]["total_duration_us"] == 192 * S and document["verdict_kind"] == "regressed"
        assert document["reused"]["read_total_us"] == 230 * S
        result = compare.compare_runs(
            tmp_path / "base", tmp_path / "cand", baseline_runs=[tmp_path / f"n{at}" for at in range(4)]
        )
        for name in ("low_us", "high_us"):
            result.baseline_band[name] = {"low_us": 150, "high_us": 210}[name] * S
        assert compare.regression_gate_failed(result, None, against_band=True)


def test_every_line_on_the_total_reads_the_same_one():
    """180 s to a measured 124 s, read as 200 s."""
    pair = SimpleNamespace(
        baseline_metrics={"total_duration_us": 180 * S},
        candidate_metrics={"total_duration_us": 124 * S},
        deltas={"total_duration_us": -56 * S},
        reused={"read_total_us": 200 * S, "read_delta_us": 20 * S},
        baseline_band=None,
        verdict_kind="host_speed",
        shift_discount={"ratio": 1.1, "ratio_low": 1.04, "ratio_high": 1.16},
    )
    assert compare._total_ratio(pair) == "total x1.111"
    assert compare._hidden_change_line(pair) == "a change under about 7% would not show in these two runs"


def test_a_build_whose_logs_were_not_read_is_read_by_no_gate(compared):
    document, _, code, said = compared({**BASE, "a.bst": 2 * S}, {}, unread=4)
    assert document["verdict_kind"] == "not_comparable" and document["low_confidence_reasons"] == ["reused_logs"]
    assert code == 0 and "not every build log" in said.err


def test_the_page_reads_the_same_total():
    comparison = {
        "verdict_kind": "regressed",
        "total_duration_delta_share": -0.3,
        "deltas": {"total_duration_us": -56 * S},
        "candidate": {"total_duration_us": 124 * S},
        "baseline_band": {"low_us": 178 * S, "high_us": 182 * S},
        "reused": {"elements": {"a.bst": "candidate"}, "read_total_us": 200 * S, "read_delta_us": 20 * S},
    }
    comparison["reused"]["read_delta_share"] = 1 / 9
    script = (
        "import {compareLead} from './bga/viewer/chapters.js'; import {bandGeometry} from './bga/viewer/views.js';"
        f"const c = {json.dumps(comparison)}; console.log(compareLead(c)); console.log(bandGeometry(c).candidate.value)"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    lead, value = done.stdout.splitlines()
    assert lead.startswith("+11.1% (20.0 s slower)") and "1 reused element read as built" in lead
    assert int(value) == 200 * S


@pytest.mark.parametrize("block", [["a.bst"], {"elements": ["a.bst"]}, {"elements": {"a.bst": 1, "b.bst": {"ran": 0}}}])
def test_a_record_that_makes_no_sense_is_none(block):
    assert reused.recorded(SimpleNamespace(reused_commands=block)) == {}


def test_one_run_names_what_it_took_in_part(tmp_path, capsys):
    assert main(["analyze", _run(tmp_path, "one", BASE, {"a.bst": TOOK, "b.bst": PARTLY}, unread=2)]) == 0
    text = capsys.readouterr().out
    assert "Reused: 1 element took stored output for some commands and ran the others: b.bst" in text
    assert "Reused: 2 build logs could not be read" in text


def test_one_run_names_what_it_took(tmp_path, capsys):
    assert main(["analyze", _run(tmp_path, "one", BASE, {"a.bst": TOOK})]) == 0
    assert "Reused: 1 element took stored output, so its time is a lookup's: a.bst" in capsys.readouterr().out


BLOCK = """\
[--:--:--] START   {e}: Running commands

    make
{after}
[00:00:01] SUCCESS {e}: Running commands
[00:00:01] SUCCESS [aaaaaaaa] {e}: Build
"""
BGA = "bga-reuse: answered 00f8df9a2a2f in 0.01s"
OWN = "[--:--:--] INFO    {e}: Action result found in action cache"
RAN = "bga-reuse: ran 6146bbf08ee8 in 0.01s (no earlier result)\nmake: done"


@pytest.fixture
def logs(tmp_path):
    """`write(element, *what followed each block)`; the log tree and Plane 1's log that names them."""
    root = tmp_path / "logs"
    plane1 = tmp_path / "plane1.log"
    plane1.write_text("")

    def write(element, *after):
        name = f"toy/{element[:-4]}/aaaaaaaa-build.20261225-061018.log"
        path = root / name
        path.parent.mkdir(parents=True)
        path.write_text("".join(BLOCK.format(e=element, after=text.format(e=element)) for text in after))
        with plane1.open("a") as handle:
            handle.write(f"[--:--:--][aaaaaaaa][   build:{element:<30}] START   {name}\n")
        return element, name

    write.root, write.plane1 = root, plane1
    return write


class TestTheLogs:
    @pytest.mark.parametrize(
        "after, counts",
        [
            ([BGA], [True]),
            ([OWN], [True]),
            ([OWN, "make: done"], [True, False]),
            ([BGA, RAN], [True, False]),
            ([RAN], [False]),
            (["    " + BGA], [False]),
            # A script that prints the line: after its own output, or before the wrapper says that it ran.
            (["make: done\n" + BGA], [False]),
            ([BGA + "\n" + RAN], [False]),
        ],
    )
    def test_what_ran_and_what_was_answered(self, logs, after, counts):
        element, name = logs("x.bst", *after)
        assert reuse_log.commands(logs.root / name) == counts
        found = reuse_log.reused([(element, name)], str(logs.root), False)
        taken = {"answered": sum(counts), "ran": len(counts) - sum(counts), "answered_at": [0]}
        assert found["elements"] == ({"x.bst": taken} if counts[0] else {}) and found["asked"] == counts[0]
        digests = tracer.read_build_log(str(logs.root / name))[0]
        assert len(digests) == counts.count(False)

    def test_a_log_that_cannot_be_read_is_counted_and_no_path_leaves_the_tree(self, logs, tmp_path):
        logs("x.bst", BGA)
        (tmp_path / "out.log").write_text(BGA)
        found = reuse_log.reused([("gone.bst", "toy/gone/a.log"), ("out.bst", "../out.log")], str(logs.root), True)
        assert found == {"elements": {}, "asked": True, "logs_read": 0, "logs_unread": 2}

    def test_the_capture_records_them_from_the_logs_plane_one_names(self, logs, monkeypatch, tmp_path):
        monkeypatch.setattr("bga.cache_capacity.log_root", lambda: str(logs.root))
        events = [
            {"ph": "B", "name": f"{element} [{name}]", "args": {"action": action, "element": element}}
            for (element, name), action in ((logs("x.bst", BGA), "build"), (logs("y.bst", BGA), "fetch"))
        ]
        context = {}
        common.add_reused_commands(context, events)
        assert context["reused_commands"] == {
            "elements": {"x.bst": TOOK},
            "asked": True,
            "logs_read": 1,
            "logs_unread": 0,
        }

    @pytest.mark.parametrize(
        "asks, recorded", [("", False), ("    Execution Service:       http://x:1\n", True), (None, True)]
    )
    def test_the_heading_says_where_the_logs_are_and_whether_a_cache_was_asked(
        self, logs, monkeypatch, tmp_path, asks, recorded
    ):
        """Nothing answered: the record is there only where a cache was asked, by BuildStream or by `bga reuse`."""
        element, name = logs("x.bst", RAN)
        heading = f"User Configuration\n    Log Files:               {logs.root}\n{asks or ''}"
        logs.plane1.write_text("".join(f"[wrapper][2026-12-25 06:38:43,061] INFO: {t}\n" for t in heading.splitlines()))
        if asks is None:
            (tmp_path / reuse_log.MARK).write_text("{}")
            monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin")
        event = {"ph": "B", "name": f"{element} [{name}]", "args": {"action": "build", "element": element}}
        context = {}
        common.add_reused_commands(context, [event], str(logs.plane1))
        found = {"elements": {}, "asked": True, "logs_read": 1, "logs_unread": 0}
        assert context == ({"reused_commands": found} if recorded else {})

    @pytest.mark.parametrize(
        "declared, root",
        [
            (None, "cache/buildstream/logs"),
            ("${XDG_CACHE_HOME}/x", "cache/x"),
            ("$HERE/x", "here/x"),
            ("${NOBODY}/x", None),
        ],
    )
    def test_the_log_tree_is_the_one_buildstream_writes(self, tmp_path, declared, root):
        """Its default does not follow `cachedir`."""
        from bga import cache_capacity

        conf = tmp_path / "buildstream.conf"
        conf.write_text("cachedir: /elsewhere\n" + (f"logdir: {declared}\n" if declared else ""))
        env = {"XDG_CONFIG_HOME": tmp_path, "XDG_CACHE_HOME": tmp_path / "cache", "HERE": tmp_path / "here"}
        found = cache_capacity.log_root({name: str(path) for name, path in env.items()})
        assert found == (root and str(tmp_path / root))

    def test_a_home_folder_in_the_configuration(self, tmp_path):
        from bga import cache_capacity

        (tmp_path / "buildstream.conf").write_text("logdir: ~/said\n")
        assert cache_capacity.log_root({"XDG_CONFIG_HOME": str(tmp_path)}) == str(pathlib.Path.home() / "said")


class TestTheTracer:
    def test_an_answered_block_names_no_sandbox(self, logs):
        """`y` ran the same text beside it: the sandbox is `y`'s, where both were its candidates."""
        logs("x.bst", BGA)
        logs("y.bst", RAN)
        found = tracer.element_command_digests(str(logs.plane1), str(logs.root))
        assert list(found.digests.values()) == [["y.bst"]]
        assert found.no_sandbox == {"x.bst"}

    def test_an_answered_element_is_named_and_is_no_gap(self, logs, tmp_path):
        logs("x.bst", BGA)
        logs("y.bst", RAN)
        logs("z.bst", BGA, RAN)
        project = tmp_path / "project"
        (project / "elements").mkdir(parents=True)
        (project / "project.conf").write_text("name: toy\nelement-path: elements\n")
        for name in "xyz":
            (project / f"elements/{name}.bst").write_text("kind: manual\nconfig:\n  build-commands: [make]\n")
        reused = tracer._all_reused(str(logs.plane1), str(logs.root))
        found = tracer.detect_named_but_unobserved(str(project), ["x.bst", "y.bst", "z.bst"], {}, reused)
        assert found["reused_elements"] == ["x.bst"]
        assert found["elements_with_gap"] == ["y.bst", "z.bst"]
