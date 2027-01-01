"""UX-3621: an element an action cache answered is named, and its missing time hides no slowdown and is no speedup."""

import json
import pathlib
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
    def test_what_was_saved_is_a_range_and_names_no_direction(self, compared):
        """180 s to 144 s with 80 s of work answered: the build could have taken from 144 s to 220 s."""
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S, "e3.bst": 50 * S}
        document, text, code, said = compared(times, {"a.bst": TOOK, "b.bst": TOOK})
        assert document["reused"] == {
            "elements": {"a.bst": "candidate", "b.bst": "candidate"},
            "baseline_us": 80 * S,
            "candidate_us": 4 * S,
            "baseline_saved_us": 0,
            "candidate_saved_us": 76 * S,
            "read_baseline_us": 180 * S,
            "read_total_us": 144 * S,
            "read_delta_us": -36 * S,
            "read_delta_share": pytest.approx(-0.2),
        }
        assert document["verdict_kind"] == "different_work" and "IMPROVED" not in text
        assert "the candidate took stored output for 2 elements that the baseline built: a.bst, b.bst" in text
        assert "with them built, the candidate's 144.0s would be up to 220.0s" in text
        assert code == 0 and "cannot rule out a slowdown of up to 22%" in said.err
        cited = [row["path"] for row in document["verdict_provenance"]["evidence"]]
        assert {"reused.baseline_saved_us", "reused.candidate_saved_us"} < set(cited)
        assert "not known closely enough" in document["verdict_provenance"]["rule"]["sentence"]
        for uid in ("a.bst", "b.bst"):
            row = _row(document, uid)
            assert (row["presence"], row["delta_us"], row["verdict_kind"]) == ("reused", None, "not_comparable")
        assert document["element_deltas"]["counts"]["reused"] == 2
        assert document["element_deltas"]["counts"]["shrank"] == 0

    def test_longer_with_the_saving_against_it_is_a_slowdown(self, compared):
        times = {**BASE, "a.bst": 2 * S, "e3.bst": 80 * S}
        document, text, code, said = compared(times, {"a.bst": TOOK})
        assert document["verdict_kind"] == "regressed" and code == 4 and "REGRESSED" in text
        assert document["reused"]["read_delta_us"] == 32 * S
        assert "once the machine's part" not in said.err

    def test_a_faster_one_with_the_saving_put_back_is_a_speedup(self, compared):
        quick = {uid: us if uid == "b.bst" else round(us / 2) for uid, us in BASE.items()}
        document, *_ = compared({**quick, "a.bst": 2 * S}, {"a.bst": TOOK})
        assert document["verdict_kind"] == "improved"
        assert document["reused"]["read_total_us"] == 130 * S  # 92 s, and 38 s for a.bst
        assert "with the time added" in document["verdict_provenance"]["rule"]["sentence"]

    def test_a_saving_too_small_to_matter_hides_nothing(self, compared):
        little = {"a.bst": round(0.5 * S)}
        document, _, code, said = compared({**BASE, **little}, {"a.bst": TOOK}, {"a.bst": S})
        assert document["verdict_kind"] == "no_significant_change" and code == 0
        assert "cannot rule out" not in said.err

    def test_what_it_cannot_rule_out_is_read_beyond_the_machine_as_the_gate_reads_it(self, compared):
        """180 s to 82 s on a machine twice as fast, 18 s of it perhaps saved: 100 s is 200 s at the baseline's speed."""
        quick = {uid: round(us / 2) for uid, us in BASE.items()}
        times = {**quick, "a.bst": 2 * S, "e3.bst": quick["e3.bst"] + 10 * S}
        document, _, code, said = compared(times, {"a.bst": TOOK}, new={"e3.bst": "new"})
        ratio, block = document["shift_discount"]["ratio"], document["reused"]
        assert document["shift_discount"]["judges_gate"] and ratio == pytest.approx(0.5)
        most = (document["candidate"]["total_duration_us"] + block["candidate_saved_us"]) / ratio
        assert most > 180 * S and code == 0
        share = most / document["baseline"]["total_duration_us"] - 1
        assert f"a slowdown of up to {share * 100:.0f}%, once the machine's part is taken out." in said.err

    @pytest.mark.parametrize("limit, hides", [("20", True), ("50", False)])
    def test_the_gates_own_limit_says_what_it_cannot_rule_out(self, compared, limit, hides):
        slow = {**BASE, "a.bst": 2 * S, "e3.bst": 50 * S}
        *_, code, said = compared(slow, {"a.bst": TOOK}, flags=("--regression-threshold", limit))
        assert code == 0 and ("of up to 22%" in said.err) == hides

    def test_a_baseline_that_reused_is_no_slowdown_until_all_it_saved_is_passed(self, compared):
        took = {"a.bst": TOOK}
        document, text, code, said = compared({**BASE, "e3.bst": 40 * S}, {}, {"a.bst": 2 * S}, took)
        assert document["reused"]["read_delta_us"] == 30 * S and code == 4  # 142 + 38 s, to 210 s
        assert "with them built, the baseline's 142.0s would be up to 180.0s" in text
        assert "+16.7%" in document["verdict_provenance"]["rule"]["sentence"]

    def test_an_element_that_ran_again_is_no_slowdown(self, compared):
        """The baseline took it from the cache, the candidate built it."""
        document, _, code, _ = compared(dict(BASE), {}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert document["reused"]["elements"] == {"a.bst": "baseline"}
        assert document["verdict_kind"] == "different_work" and code == 0

    def test_answered_in_both_runs_is_an_ordinary_element(self, compared):
        times = {**BASE, "a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, {"a.bst": 2 * S}, {"a.bst": TOOK})
        assert "reused" not in document and _row(document, "a.bst")["presence"] == "both"
        assert document["verdict_kind"] == "no_significant_change" and code == 0

    def test_the_same_part_answered_in_both_is_an_ordinary_element(self, compared):
        document, _, code, _ = compared({**BASE, "a.bst": 100 * S}, {"a.bst": PARTLY}, taken={"a.bst": PARTLY})
        assert "reused" not in document and _row(document, "a.bst")["delta_us"] == 60 * S
        assert document["verdict_kind"] == "regressed" and code == 4

    @pytest.mark.parametrize("took, code", [(100, 4), (37, 0)])
    def test_an_element_answered_in_part_keeps_its_row_and_its_doubt(self, compared, took, code):
        """40 s to 37 s, of which a cached integration command can be anything: the element's own work may have grown."""
        document, text, got, said = compared({**BASE, "a.bst": took * S}, {"a.bst": PARTLY})
        assert document["reused"]["elements"] == {} and document["reused"]["partly"] == {"a.bst": "candidate"}
        assert document["reused"]["candidate_saved_us"] == 40 * S and got == code
        assert _row(document, "a.bst")["delta_us"] == (took - 40) * S
        assert "took stored output for some commands of 1 element that the baseline ran: a.bst" in text
        assert ("cannot rule out a slowdown of up to 21%" in said.err) == (took == 37)
        assert document["verdict_kind"] == ("regressed" if code else "different_work")

    def test_a_command_that_only_the_baseline_skipped_is_no_slowdown(self, compared):
        document, _, code, _ = compared(dict(BASE), {}, {"a.bst": 10 * S}, {"a.bst": PARTLY})
        assert document["verdict_kind"] == "different_work" and code == 0

    def test_an_element_answered_in_part_is_no_speedup(self, compared):
        document, *_ = compared({**BASE, "a.bst": 5 * S}, {"a.bst": PARTLY})
        assert document["reused"]["elements"] == {"a.bst": "candidate"}
        assert document["verdict_kind"] == "different_work"

    @pytest.mark.parametrize(
        "was, now, before, after, most",
        [
            (None, TOOK, 40, 3, (0, 37)),
            (TOOK, None, 3, 40, (37, 0)),
            (TOOK, TOOK, 3, 9, (0, 0)),
            (PARTLY, TOOK, 40, 3, (0, 37)),
            (None, PARTLY, 40, 37, (0, 40)),
            (PARTLY, None, 40, 37, (37, 0)),
            (PARTLY, PARTLY, 40, 37, (0, 0)),
            ({**PARTLY, "answered_at": [1]}, PARTLY, 40, 37, (37, 40)),
            ({"answered": 1, "ran": 1}, {"answered": 1, "ran": 1}, 40, 37, (37, 40)),
        ],
    )
    def test_the_most_that_one_element_can_have_saved(self, was, now, before, after, most):
        assert reused._skipped(was, now, before, after) == most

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

    def test_what_was_lost_between_elements_is_a_slowdown(self, compared):
        """Fewer builders, a slow fetch, idle time: in no element, and the measured total has it."""
        document, _, code, _ = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, idle=8 * S)
        assert document["verdict_kind"] == "regressed" and code == 4

    def test_an_element_only_the_baseline_built_is_different_work(self, tmp_path):
        old, new = {**BASE, "gone.bst": 90 * S}, {**BASE, "a.bst": 2 * S}
        pair = [_run(tmp_path, "base", old), _run(tmp_path, "cand", new, {"a.bst": TOOK}, {"a.bst": "new"})]
        found = compare.compare_runs(*pair)
        assert found.verdict_kind == "different_work"

    def test_the_efficiency_of_other_work_is_not_gated(self, compared):
        flags = ("--fail-on-efficiency-regression",)
        *_, code, said = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, flags=flags)
        assert code == 0 and "Efficiency gate NOT APPLIED: --fail-on-efficiency-regression" in said.err
        assert "one run took stored output" in said.err

    @pytest.mark.parametrize("floor, fails", [("0.5", False), ("0.95", True)])
    @pytest.mark.parametrize("shown", [(), ("--format", "ci-comment")])
    def test_a_drop_of_other_work_fails_nothing_and_a_floor_still_does(self, compared, floor, fails, shown):
        """3 s idle after each element: 100% to 81%, where `--min-efficiency` reads the candidate alone."""
        flags = ("--fail-on-efficiency-regression", "--min-efficiency", floor, *shown)
        *_, code, said = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, idle=3 * S, flags=flags)
        assert code == (5 if fails else 0) and "occupancy fell" not in said.err
        assert ("below the declared floor" in said.err) == fails
        rows = [line for line in said.out.splitlines() if "Whole-build efficiency" in line]
        assert not shown or len(rows) == 1 and (("FAIL" in rows[0]) if fails else ("not applied" in rows[0]))

    def test_the_comment_says_it_too(self, compared):
        flags = ("--fail-on-efficiency-regression", "--format", "ci-comment")
        *_, said = compared({**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}, flags=flags)
        assert "their occupancy is not of the same work" in said.out

    @pytest.mark.parametrize("answered", [True, False])
    def test_the_comment_does_not_say_what_moved_onto_the_path_of_other_work(self, compared, answered):
        """`UX-4380`: `b.bst` is the longer of the two beside each other, once `a.bst` came from the store."""
        times = {**BASE, "a.bst": 2 * S, "b.bst": 5 * S}
        reused, how = ({"a.bst": TOOK} if answered else {}), {"new": ["a.bst"], "beside": "b.bst"}
        *_, said = compared(times, reused, {"b.bst": 5 * S}, flags=("--format", "ci-comment"), **how)
        assert ("critical paths are not compared" in said.out) is answered

    def test_the_machines_ratio_is_read_without_them(self, compared):
        """The unchanged elements ran x1.2, and the answered one would have too."""
        times = {uid: round(us * 1.2) for uid, us in BASE.items()} | {"a.bst": 2 * S}
        document, _, code, _ = compared(times, {"a.bst": TOOK}, new=["a.bst", "b.bst"])
        assert document["shift_discount"]["same_key_max"] == pytest.approx(1.2)
        assert document["shift_discount"]["rekeyed"]["n"] == 1
        assert document["reused"]["candidate_saved_us"] == 46 * S
        assert document["verdict_kind"] == "different_work" and code == 0

    def test_a_lookup_in_both_runs_says_nothing_of_the_machine(self, compared):
        """180 s to 320 s: ten lookups took twice as long, and so did the one build, which is what the change did."""
        small = [f"e{at}.bst" for at in range(10)]
        lookups = {uid: {**TOOK} for uid in small}
        times = {**BASE, **dict.fromkeys(small, 6 * S), "a.bst": 200 * S}
        before = {**dict.fromkeys(small, 3 * S), "a.bst": 100 * S}
        document, _, code, _ = compared(times, lookups, before, lookups, new=["a.bst"])
        assert document["shift_discount"]["ratio"] is None and document["shift_discount"]["same_key_n"] == 1
        assert (
            document["element_deltas"]["median_ratio"] is None
            and document["element_deltas"]["even_shift_ratio"] is None
        )
        assert document["verdict_kind"] == "regressed" and code == 4
        assert _row(document, "e0.bst")["delta_us"] == 3 * S and "reused" not in document

    @pytest.mark.parametrize("took, code, says", [(60, 0, False), (90, 0, True), (150, 4, False)])
    def test_a_changed_element_from_the_cache_on_a_slower_machine_is_no_change(self, compared, took, code, says):
        """All at x1.5, and the changed `a` was a lookup of 3 s: only what the changed `b` took beyond that is the change's."""
        times = {uid: round(us * 1.5) for uid, us in BASE.items()} | {"a.bst": 3 * S, "b.bst": took * S}
        document, _, read, said = compared(times, {"a.bst": TOOK}, new=["a.bst", "b.bst"])
        shift = document["shift_discount"]
        assert (shift["ratio"], shift["rekeyed"]["n"]) == (pytest.approx(1.5), 1) and shift["judges_gate"]
        assert document["verdict_kind"] == ("regressed" if code else "different_work") and read == code
        assert ("cannot rule out a slowdown of up to 11%" in said.err) == says

    def test_the_machines_ratio_is_read_without_one_answered_in_part(self, compared):
        document, *_ = compared({**BASE, "a.bst": 37 * S}, {"a.bst": PARTLY}, new=["b.bst"])
        assert document["shift_discount"]["same_key_n"] == 10

    def test_a_comparison_without_a_record_says_nothing_new(self, compared):
        document, text, code, _ = compared({**BASE, "e3.bst": 30 * S}, {})
        assert "reused" not in document and "stored output" not in text
        assert "reused" not in document["element_deltas"]["counts"]
        assert document["verdict_kind"] == "regressed" and code == 4

    def test_the_comment_reads_the_same_total(self, compared):
        times = {**BASE, "e3.bst": 40 * S}
        *_, said = compared(times, {}, {"a.bst": 2 * S}, {"a.bst": TOOK}, flags=("--format", "ci-comment"))
        assert "180.0s → 210.0s" in said.out and "+30.0s (+16.7%)" in said.out
        assert "took stored output for 1 element that the candidate built: a.bst" in said.out

    @pytest.mark.parametrize("slow, fails", [(50, False), (130, True)])
    def test_the_comments_gate_says_what_it_cannot_rule_out(self, compared, slow, fails):
        times = {**BASE, "a.bst": 2 * S, "b.bst": 2 * S, "e3.bst": slow * S}
        flags = ("--fail-on-regression", "--format", "ci-comment")
        *_, said = compared(times, {"a.bst": TOOK, "b.bst": TOOK}, flags=flags)
        (row,) = (line for line in said.out.splitlines() if "Wall-clock regression" in line)
        within = (
            "within the fixed 1% rule; one run took stored output for elements the other built, so it cannot rule out"
        )
        assert ("FAIL" in row) == fails and (f"{within} a slowdown of up to 22%" in row) != fails
        assert ("cannot rule out" in row) != fails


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

    def test_a_run_answered_in_part_does_not_widen_it(self, tmp_path, capsys):
        """180 s to 230 s is a slowdown beside three full builds, whatever three partly answered ones took."""
        partly = [({**BASE, "a.bst": 2 * S, "b.bst": 2 * S}, {"a.bst": PARTLY, "b.bst": PARTLY})] * 3
        document, text, _ = self._judged(tmp_path, capsys, [*self.CLEAN[:3], *partly], **{"e3.bst": 70 * S})
        assert document["baseline_band"]["n"] == 3 and document["verdict_kind"] == "regressed"
        assert document["baseline_band_skipped_for_reuse"] == 3 and "3 baseline runs left out" in text

    @pytest.mark.parametrize(
        "base, sample, kept",
        [
            (PARTLY, PARTLY, True),
            (PARTLY, {**PARTLY, "answered_at": [1]}, False),
            (PARTLY, TOOK, False),
            (TOOK, {"answered": 2, "ran": 0, "answered_at": [0, 1]}, True),
            ({"answered": 1, "ran": 1}, {"answered": 1, "ran": 1}, False),  # which one it was is not recorded
        ],
    )
    def test_it_takes_the_runs_that_reused_the_same_commands(self, tmp_path, base, sample, kept):
        history = [({**BASE, "b.bst": (40 + at % 2) * S}, {"a.bst": sample}) for at in range(3)]
        found = self._compared(tmp_path, (BASE, {"a.bst": base}), (BASE, {"a.bst": base}), history)
        assert found.baseline_band_skipped_for_reuse == (0 if kept else 3) and bool(found.baseline_band) == kept

    def test_a_run_with_an_unread_log_is_left_out(self, tmp_path):
        pair = [_run(tmp_path, side, BASE) for side in ("base", "cand")]
        runs = [_run(tmp_path, f"n{at}", BASE, {}, unread=at // 3) for at in range(4)]
        assert compare.compare_runs(*pair, baseline_runs=runs).baseline_band_skipped_for_reuse == 1

    def _compared(self, tmp_path, base, cand, history):
        pair = [_run(tmp_path, "base", *base), _run(tmp_path, "cand", *cand, {"e3.bst": "new"})]
        runs = [_run(tmp_path, f"n{at}", *run) for at, run in enumerate(history)]
        return compare.compare_runs(*pair, baseline_runs=runs)

    def test_the_gate_on_the_band_counts_the_saving_against_a_slowdown(self, tmp_path):
        slow = {**BASE, "a.bst": 2 * S, "e3.bst": 40 * S}
        found = self._compared(tmp_path, (BASE,), (slow, {"a.bst": TOOK}), self.CLEAN)
        assert found.baseline_band and not compare.regression_gate_failed(found, None, True)
        assert compare.reuse_hides(found, None, True) == pytest.approx(210 / 180 - 1)

    def test_a_candidate_that_built_what_the_baseline_reused_is_read_without_a_band(self, tmp_path):
        """142 s to 180 s, past a band of runs that reused it as the baseline did, and all of it a.bst."""
        took, one = {**BASE, "a.bst": 2 * S}, {"a.bst": TOOK}
        found = self._compared(tmp_path, (took, one), (BASE, None), [(took, one)] * 4)
        assert found.baseline_band is None and found.verdict_kind == "different_work"
        assert not compare.regression_gate_failed(found, None, True)
        assert found.baseline_band_skipped_for_reuse == 4 and found.baseline_band_sources == []
        assert found.baseline_band_shortfall == {"supplied": 0, "required": 3}
        assert "0 baseline runs were usable" in compare._band_rule(None, found.baseline_band_shortfall, True)[2]

    def test_both_answered_alike_are_read_against_runs_answered_alike(self, tmp_path):
        """142 s to 180 s: no change to a band of full builds, a slowdown to one of its own kind."""
        took, slow = {**BASE, "a.bst": 2 * S}, {**BASE, "a.bst": 2 * S, "e3.bst": 48 * S}
        one, own = (
            {"a.bst": TOOK},
            [({**BASE, "a.bst": 2 * S, "b.bst": (40 + at % 2) * S}, {"a.bst": TOOK}) for at in range(4)],
        )
        found = self._compared(tmp_path, (took, one), (slow, one), [*self.CLEAN, *own])
        assert found.baseline_band["n"] == 4 and found.baseline_band_skipped_for_reuse == 4
        assert found.verdict_kind == "regressed" and compare.regression_gate_failed(found, None, True)


def test_every_line_on_the_total_reads_the_same_one():
    """180 s to a measured 124 s, read as 200 s."""
    pair = SimpleNamespace(
        baseline_metrics={"total_duration_us": 180 * S},
        candidate_metrics={"total_duration_us": 124 * S},
        deltas={"total_duration_us": -56 * S},
        reused={"read_baseline_us": 180 * S, "read_total_us": 200 * S},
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
        "import { compareLead } from './bga/viewer/findings.js'; import { bandGeometry } from './bga/viewer/part_compare.js';"
        f"const c = {json.dumps(comparison)}; console.log(compareLead(c)); console.log(bandGeometry(c).candidate.value)"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    lead, value = done.stdout.splitlines()
    assert lead.startswith("+11.1% (20.0 s slower)") and "; 1 reused element." in lead
    assert int(value) == 200 * S


@pytest.mark.parametrize("side, whose", [("candidate", "this run's 2.1 min"), ("baseline", "the run before's 3.0 min")])
def test_the_page_says_why_it_names_no_direction(side, whose):
    saved = {"baseline_saved_us": 0, "candidate_saved_us": 0, f"{side}_saved_us": 180 * S}
    totals = {"baseline": {"total_duration_us": 180 * S}, "candidate": {"total_duration_us": 124 * S}}
    comparison = {"verdict_kind": "different_work", **totals, "reused": {"elements": {"a.bst": side}, **saved}}
    script = (
        "import { compareLead } from './bga/viewer/findings.js';"
        f"const c = {json.dumps(comparison)}; console.log(compareLead(c)); delete c.reused; console.log(compareLead(c))"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    lead, without = done.stdout.splitlines()
    most = {"candidate": "5.1 min", "baseline": "6.0 min"}[side]
    assert lead == f"No direction is named: with the reused elements built, {whose} would be up to {most}."
    assert without == "null"


@pytest.mark.parametrize(
    "block",
    [
        ["a.bst"],
        {"elements": ["a.bst"]},
        {"elements": {"a.bst": 1, "b.bst": {"ran": 0}, "c.bst": {**TOOK, "answered_at": 5}}},
    ],
)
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
