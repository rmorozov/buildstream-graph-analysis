"""UX-4000, UX-4020, UX-4160: the band, the baseline, the page and `bga snapshot` pass over the same past builds.

A build counts when it finished, built something, and is of the candidate's class, kind and host. Whatever
does not count is walked past until the window is full, and the answer says how many and why.
"""

import json

import pytest

from bga import bundle, counted, run_store
from bga.exceptions import EXIT_BAND_UNAVAILABLE, EXIT_GENERAL, EXIT_MISMATCHED_RUNS, EXIT_OK, EXIT_REGRESSION
from tests.unit.test_the_band_comes_from_the_class import REVIEW, SECOND, _compare, _run_dir
from tests.unit.test_the_band_is_drawn_on_the_candidates_host import HOST_A, HOST_B, _on

FAILED = {"build_outcome": {"failed_elements": ["lib.bst"], "failed_count": 1}}
INTERRUPTED = {"build_outcome": {"failed_elements": [], "interrupted": True}}
SUSPENDED = {"build_outcome": {"failed_elements": [], "suspended": {"suspended_seconds": 900.0}}}
CACHED_BASE = {"queue_summary": {"build": {"processed": 2, "skipped": 3, "failed": 0}}}
COLD = {"queue_summary": {"build": {"processed": 5, "skipped": 0, "failed": 0}}}
ALL_CACHED = {"queue_summary": {"build": {"processed": 0, "skipped": 5, "failed": 0}}}


def _build(home, day, seconds, build_type="review", host=HOST_A, **recorded):
    """The run directory of one stored build of `seconds`, its context updated with `recorded`."""
    variant = REVIEW if build_type else None
    run = _on(_run_dir(home / f"202609{day:02d}T000000Z" / "run", int(seconds * SECOND), build_type, variant), host)
    context = json.loads((run / "run-context.json").read_text())
    context.update({**CACHED_BASE, **recorded})
    (run / "run-context.json").write_text(json.dumps(context))
    if recorded.get("queue_summary") == ALL_CACHED["queue_summary"]:
        trace = json.loads((run / "trace.json").read_text())
        trace["spans"] = [span for span in trace["spans"] if "|BUILD|" not in span["task_key"]]
        (run / "trace.json").write_text(json.dumps(trace))
    return run


@pytest.fixture
def home(tmp_path):
    (tmp_path / "project.conf").write_text("name: ux4000\n", encoding="utf-8")
    return tmp_path / ".bga" / "runs"


WHOLE = (98, 99, 100, 101, 102)


def _built_too(run, *elements):
    """The build at `run` built these elements too."""
    trace = json.loads((run / "trace.json").read_text())
    span = next(span for span in trace["spans"] if "|BUILD|" in span["task_key"])
    trace["spans"] += [{**span, "task_key": f"{element}|BUILD|BUILD|0"} for element in elements]
    (run / "trace.json").write_text(json.dumps(trace))
    return run


def _ten_then(home, odd, count=5):
    """Five whole builds and `count` odd ones among them, oldest first; the next free day."""
    for index, seconds in enumerate(WHOLE):
        _build(home, 1 + 2 * index, seconds)
    for index in range(count):
        _build(home, 2 + 2 * index, 10 + 15 * index, **odd)
    return 2 * max(count, len(WHOLE)) + 1


ODD = {
    "failed": FAILED,
    "interrupted": INTERRUPTED,
    "suspended": SUSPENDED,
    "built_nothing": ALL_CACHED,
    "other_kind": COLD,
}


class TestTheBand:
    @pytest.mark.parametrize("reason", ODD)
    def test_a_slower_build_is_caught_past_five_that_do_not_count(self, home, reason):
        day = _ten_then(home, ODD[reason])
        baseline, candidate = _build(home, day, 100), _build(home, day + 1, 140)

        code, output = _compare(
            baseline, candidate, "--band-from-class", "--fail-on-regression", "--format", "ci-comment"
        )

        assert code == EXIT_REGRESSION, output
        assert "band from baseline 5 runs: 95.6s .. 104.5s" in output, output
        assert f"5 earlier builds passed over: {counted.said({reason: 5})}" in output

    def test_the_walk_goes_past_them_until_the_window_is_full(self, home):
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds)
        for index in range(10):
            _build(home, 6 + index, 10, **FAILED)
        baseline, candidate = _build(home, 16, 100), _build(home, 17, 140)

        code, output = _compare(baseline, candidate, "--band-from-class", "5", "--fail-on-regression")

        assert code == EXIT_REGRESSION, output

    def test_the_document_counts_them_by_reason(self, home):
        day = _ten_then(home, FAILED, count=2)
        _build(home, day, 100, **COLD)
        baseline, candidate = _build(home, day + 1, 100), _build(home, day + 2, 100)

        _, output = _compare(baseline, candidate, "--band-from-class", "--format", "json")

        document = json.loads(output)
        assert document["baseline_band_passed_over"] == {"count": 3, "by_reason": {"other_kind": 1, "failed": 2}}

    def test_too_few_that_count_is_refused_and_says_what_was_passed(self, home):
        for index in range(6):
            _build(home, 1 + index, 100, **FAILED)
        baseline, candidate = _build(home, 7, 100), _build(home, 8, 140)

        code, output = _compare(baseline, candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_BAND_UNAVAILABLE, output
        assert "6 earlier builds passed over: 6 failed" in output

    def test_a_build_that_records_neither_outcome_nor_kind_counts(self, home):
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds, queue_summary=None, build_outcome=None)
        baseline, candidate = _build(home, 6, 100), _build(home, 7, 140)

        code, output = _compare(baseline, candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_REGRESSION, output

    def test_a_later_build_does_not_vote_on_an_earlier_one(self, home):
        """A verdict given at the time stays the same when the store has grown."""
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds)
        baseline, candidate = _build(home, 6, 100), _build(home, 7, 140)
        for index in range(10):
            _build(home, 8 + index, 140)

        code, output = _compare(baseline, candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_REGRESSION, output

    def test_a_cold_run_the_caller_names_is_still_refused(self, home):
        members = [_build(home, 1, 100), _build(home, 2, 100), _build(home, 3, 100, **COLD)]
        baseline, candidate = _build(home, 4, 100), _build(home, 5, 100)

        code, output = _compare(baseline, candidate, *(f"--baseline-run={run}" for run in members))

        assert code == EXIT_MISMATCHED_RUNS, output
        assert "same kind" in output


class TestTheBaselineFromTheClass:
    @pytest.mark.parametrize("reason", [*ODD, "other_host", "other_class"])
    def test_it_is_the_newest_build_that_counts(self, home, reason):
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds)
        odd = {"other_host": {"host": HOST_B}, "other_class": {"build_type": "night"}}.get(reason) or ODD[reason]
        _build(home, 6, 20, **odd)
        candidate = _build(home, 7, 140)

        code, output = _compare("@class", candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_REGRESSION, output
        assert "Baseline: 20260905T000000Z" in output
        assert (f"1 earlier build passed over: {counted.said({reason: 1})}" in output) == (reason != "other_class")

    def test_with_none_that_counts_it_refuses_and_judges_nothing(self, home):
        _build(home, 1, 100, **FAILED)
        candidate = _build(home, 2, 140)

        code, output = _compare("@class", candidate, "--fail-on-regression")

        assert code == EXIT_BAND_UNAVAILABLE, output
        assert "Baseline REFUSED" in output and "1 failed" in output and "Verdict:" not in output

    def test_it_comes_from_kept_bundles_too_and_a_command_names_the_file(self, home, tmp_path):
        tree, elsewhere = tmp_path / "kept", tmp_path / "ci"
        tree.mkdir()
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds)
        _build(home, 6, 20, **FAILED)
        for snapshot in sorted(home.iterdir()):
            bundle.export(str(snapshot), str(tree / bundle.default_output(snapshot.name)))
        candidate = _build(elsewhere, 7, 140)

        code, output = _compare("@class", candidate, "--bundles", str(tree), "--fail-on-regression")

        assert code == EXIT_REGRESSION, output
        assert "Baseline: 20260905T000000Z; 1 earlier build passed over: 1 failed" in output
        assert "102.00s -> 140.00s" in output, "the bundle that is opened is the one that is named"
        assert "bga-bundles-" not in output

    @pytest.mark.parametrize("kept", ["store", "bundles"])
    @pytest.mark.parametrize("name", ["20260907T000000Z", "snap"])
    def test_neither_itself_nor_a_later_build_judges_it(self, home, tmp_path, name, kept):
        """Its folder's name may be no stamp: then its own clock says when it began."""
        for index, seconds in enumerate((*WHOLE, 100, 140, 140, 140, 140, 140)):
            _build(home, 1 + index, seconds)
        run = _build(tmp_path / "ci", 7, 140)
        began = 1788739200 * SECOND  # 2026-09-07
        context = json.loads((run / "run-context.json").read_text())
        moved = {key: us + began for key, us in context["wall_clock"].items()}
        trace = json.loads((run / "trace.json").read_text())
        for span in trace["spans"]:
            span["ts_us"] += began
        (run / "trace.json").write_text(json.dumps(trace))
        (run / "run-context.json").write_text(json.dumps({**context, "wall_clock": moved}))
        candidate = run.parent.rename((home.parent.parent if kept == "store" else tmp_path / "ci") / name) / "run"
        store = []
        if kept == "bundles":
            store = ["--bundles", str(tmp_path / "kept")]
            (tmp_path / "kept").mkdir()
            for snapshot in (*home.iterdir(), candidate.parent):
                if snapshot.name != name or snapshot == candidate.parent:
                    bundle.export(str(snapshot), str(tmp_path / "kept" / bundle.default_output(snapshot.name)))

        code, output = _compare("@class", candidate, *store, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_REGRESSION, output
        assert "Baseline: 20260906T000000Z" in output, output

    def test_bundles_with_neither_reader_is_a_usage_error(self, home, tmp_path):
        code, output = _compare(_build(home, 1, 100), _build(home, 2, 100), "--bundles", str(tmp_path))

        assert code == EXIT_GENERAL and "@class" in output


class TestASlowChangeRunTwice:
    """`UX-4160`: an earlier build as slow is neither the next one's baseline nor its excuse."""

    AGAIN = "took as long, which does not excuse this one: a faster one built the same"

    def _judged(self, home, *earlier, last=140, extra=()):
        for index, seconds in enumerate((*WHOLE, *earlier)):
            _build(home, 1 + index, seconds)
        return _compare("@class", _build(home, 20, last), "--band-from-class", "--fail-on-regression", *extra)

    @pytest.mark.parametrize("earlier", [(140.2,), (139.8,), (140.2, 139), (140.2, 100)])
    def test_the_gate_fails_it_again(self, home, earlier):
        code, output = self._judged(home, *earlier)

        assert code == EXIT_REGRESSION, output
        slower = len(earlier) if earlier[-1] > 102 else 0
        assert f"Baseline: 202609{5 + len(earlier) - slower:02d}T000000Z" in output, output
        assert (f"{slower} slower than the rest of its class" in output) == bool(slower)
        assert "IMPROVED" not in output

    @pytest.mark.parametrize("fast_too, code", [(False, EXIT_OK), (True, EXIT_REGRESSION)])
    def test_a_review_that_builds_more_is_excused_by_one_that_did_too(self, home, fast_too, code):
        """The rehearsal on freedesktop-sdk: four reviews that nobody slowed built more than those of the band."""
        runs = [_build(home, 1 + index, seconds) for index, seconds in enumerate((*WHOLE, 141))]
        _built_too(runs[-1], "llvm.bst")
        if fast_too:
            _built_too(runs[0], "llvm.bst", "other.bst")
        candidate = _built_too(_build(home, 20, 140), "llvm.bst")

        got, output = _compare("@class", candidate, "--band-from-class", "--fail-on-regression")

        assert got == code, output
        assert f"Baseline: 2026090{5 if fast_too else 6}T000000Z" in output, output

    def test_builds_as_slow_that_did_the_same_say_nothing_against_it(self, home):
        """Only a build inside the band shows that the work can be done faster."""
        for index, seconds in enumerate((*WHOLE, 141, 142)):
            run = _build(home, 1 + index, seconds)
            _built_too(run, *(["llvm.bst"] if seconds > 102 else []))
        candidate = _built_too(_build(home, 20, 140), "llvm.bst")

        code, output = _compare("@class", candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_OK, output

    @pytest.mark.parametrize("unread", [slice(0, 5), slice(6, 7)], ids=["the band's", "its own"])
    def test_a_trace_that_cannot_be_read_did_nobodys_work(self, home, unread):
        runs = [_build(home, 1 + index, seconds) for index, seconds in enumerate((*WHOLE, 141, 140))]
        for run in runs[unread]:
            assert counted.did_the_work_of(str(run), [str(runs[5])])
            (run / "trace.json").write_text("{")
            assert not counted.did_the_work_of(str(run), [str(runs[5])])
        if unread.start:
            return

        code, output = _compare(runs[5], runs[6], "--band-from-class", "--fail-on-regression")

        assert code == EXIT_OK and "Traceback" not in output, output

    def test_the_comment_says_that_one_before_was_as_slow(self, home):
        code, output = self._judged(home, 141, extra=("--format", "ci-comment"))

        assert code == EXIT_REGRESSION and output.count(self.AGAIN) == 2, output

    def test_a_build_that_is_no_slower_passes_after_a_slow_one(self, home):
        code, output = self._judged(home, 140, last=100)

        assert code == EXIT_OK and "102.00s -> 100.00s" in output, output

    def test_once_most_are_as_slow_it_is_the_norm(self, home):
        code, output = self._judged(home, 140, 141, 139, 140, 142, 140)

        assert code == EXIT_OK, output

    @pytest.mark.parametrize("day, chosen", [(3, 5), (6, 6)])
    def test_an_old_capture_with_no_clock_and_no_graph_stops_nothing(self, home, day, chosen):
        """Codex on #588: it was analyzed for its length. With the newest unread, that one stays the baseline."""
        runs = {index: _build(home, index, seconds) for index, seconds in enumerate((*WHOLE, 140), 1)}
        context = json.loads((runs[day] / "run-context.json").read_text())
        del context["wall_clock"]
        (runs[day] / "run-context.json").write_text(json.dumps(context))
        if day != 6:
            (runs[day] / "graph.json").unlink()

        code, output = _compare("@class", _build(home, 20, 140), "--fail-on-regression")

        assert f"Baseline: 202609{chosen:02d}T000000Z" in output and "Traceback" not in output, output

    def test_over_the_band_is_not_faster_than_a_slow_baseline_the_caller_names(self, home):
        for index, seconds in enumerate(WHOLE):
            _build(home, 1 + index, seconds)
        slow, candidate = _build(home, 6, 145), _build(home, 7, 140)

        code, output = _compare(slow, candidate, "--band-from-class", "--fail-on-regression")

        assert code == EXIT_REGRESSION and "IMPROVED" not in output, output


class TestThePageAndTheSnapshot:
    @pytest.mark.parametrize("reason", ODD)
    def test_the_pages_band_and_baseline_are_the_gates(self, home, reason):
        from tools import bga_view

        day = _ten_then(home, ODD[reason])
        candidate = _build(home, day, 140)

        earlier = bga_view.history(str(candidate))
        gates, _ = run_store.runs_of_class(str(home.parent.parent), str(candidate))

        assert earlier == gates[::-1] and len(earlier) == 5
        assert bga_view.payloads(str(candidate))["compare.json"]["verdict_kind"] == "regressed"

    def test_the_page_says_why_no_earlier_build_counts(self, home):
        from tools import bga_view

        _build(home, 1, 100, **FAILED)
        _build(home, 2, 100, build_type="night")
        notes = {}

        documents = bga_view.payloads(str(_build(home, 3, 100)), notes=notes)

        assert "compare.json" not in documents
        assert "1 failed, 1 of another build class" in notes["comparison_unavailable"]

    def test_a_snapshot_compares_with_its_own_kind_and_names_the_others(self, home):
        from tools.bga_snapshot import _baseline_for, _walkback_notice

        runs = [_build(home, 1, 100), _build(home, 2, 300, build_type="night"), _build(home, 3, 300, **COLD)]
        first, night, cold, new = (str(run.parent) for run in (*runs, _build(home, 4, 100)))

        baseline, skipped = _baseline_for(new, [first, night, cold])

        assert (baseline, skipped) == (first, [night, cold])
        notice = _walkback_notice(baseline, skipped, new)
        assert "20260902T000000Z: of another build class" in notice and "20260903T000000Z: of another kind" in notice
        assert "did not finish" not in notice

    def test_with_none_of_its_kind_a_snapshot_keeps_the_pair_that_compare_explains(self, home):
        from tools.bga_snapshot import _baseline_for

        cold, new = _build(home, 1, 300, **COLD).parent, _build(home, 2, 100).parent

        assert _baseline_for(str(new), [str(cold)]) == (str(cold), [])


class TestTheRuleItself:
    def test_a_context_that_cannot_be_read_is_unfinished(self, home):
        run = _build(home, 1, 100)
        (run / "run-context.json").write_text("{")
        assert counted.why_not(str(run)) == counted.UNREADABLE
        (run / "run-context.json").unlink()
        assert counted.why_not(str(run)) == counted.UNREADABLE

    def test_only_a_build_that_may_have_built_nothing_has_its_trace_read(self, home, monkeypatch):
        """One small read for each build of a store of thousands (`UX-296`)."""
        read = []
        monkeypatch.setattr(run_store, "built_nothing", lambda run: read.append(run) or True)

        assert counted.why_not(str(_build(home, 1, 100))) is None and read == []
        assert counted.why_not(str(_build(home, 2, 100, **ALL_CACHED))) == counted.BUILT_NOTHING and len(read) == 1

    def test_a_long_trace_of_an_old_capture_is_not_decoded(self, home, monkeypatch):
        """No built count in its context, so its trace is asked, up to the first build task and no further."""
        run = _build(home, 1, 100, queue_summary=None)
        whole = json.dumps({"spans": json.loads((run / "trace.json").read_text())["spans"][:1]})
        key, decoded, load = whole.index("BUILD"), [], json.load
        for ahead in (0, (1 << 16) - key - 2, 200_000):  # the second lies across two reads
            (run / "trace.json").write_text(" " * ahead + whole)
            with monkeypatch.context() as patched:
                patched.setattr(run_store.json, "load", lambda handle: decoded.append(handle.name) or load(handle))
                assert not run_store.built_nothing(str(run))
            assert decoded == [], ahead
        (run / "trace.json").write_text(whole.replace("BUILD", "FETCH"))
        assert run_store.built_nothing(str(run))

    def test_what_a_run_built_is_read_once(self, home, monkeypatch):
        """Codex on #588: a slow history decoded the same traces again and again."""
        run = _built_too(_build(home, 1, 100), "sub.bst:llvm.bst", "caf\u00e9.bst")
        built = run_store.built_elements(str(run))
        assert {"sub.bst:llvm.bst", "caf\u00e9.bst"} < built

        opened, real = [], open
        monkeypatch.setattr("builtins.open", lambda *args, **kwargs: opened.append(args[0]) or real(*args, **kwargs))
        assert run_store.built_elements(str(run)) == built and opened == []
        _built_too(run, "later.bst")
        assert run_store.built_elements(str(run)) == built | {"later.bst"}

    def test_every_form_of_a_trace_says_what_was_built(self, home):
        """Codex on #588: a Chrome trace read as a build of nothing, whose work any build had done."""
        run = _build(home, 1, 100)
        keys = ["llvm.bst|BUILD|BUILD|0", "glibc.bst|FETCH|FETCH|0"]
        for whole in (
            {"spans": [{"task_key": key, "ts_us": 0, "dur_us": 1} for key in keys]},
            {"tasks": [{"key": key} for key in keys]},
            {"traceEvents": [{"ph": "X", "name": key, "ts": 0, "dur": 1} for key in keys]},
            {"traceEvents": [{"ph": "X", "name": "a", "args": {"task_key": key}} for key in keys]},
        ):
            (run / "trace.json").write_text(json.dumps(whole))
            assert run_store.built_elements(str(run)) == {"llvm.bst"}, whole

    def test_a_trace_cut_anywhere_says_nothing(self, home):
        """Codex on #588: one cut behind a whole span passed for a whole trace."""
        run = _built_too(_build(home, 1, 100), "llvm.bst")
        whole = (run / "trace.json").read_text()
        cuts = [index + 1 for index, letter in enumerate(whole) if letter in "}],"]
        assert cuts[-1] == len(whole) and "llvm.bst|BUILD" in whole[: cuts[-2]]
        for cut in (0, *cuts[:-1]):
            (run / "trace.json").write_text(whole[:cut])
            assert run_store.built_elements(str(run)) is None, whole[cut - 40 : cut]
        (run / "trace.json").write_text("{}")
        assert run_store.built_elements(str(run)) is None

    def test_a_candidate_that_built_nothing_goes_beside_its_neighbours(self, home):
        whole, cached = _build(home, 1, 100), _build(home, 2, 10, **ALL_CACHED)
        like = counted.Like.of(str(_build(home, 3, 10, **ALL_CACHED)))
        assert like.why_not(str(whole)) is None and like.why_not(str(cached)) is None

    def test_every_reason_has_its_words(self):
        assert counted.said({"failed": 2, "other_kind": 0, "interrupted": 1}) == "2 failed, 1 interrupted"
        assert counted.passed_over({}) == ""
        assert set(counted.SAID) == {
            v for k, v in vars(counted).items() if k.isupper() and k[0] != "_" and isinstance(v, str)
        }


def test_the_exit_code_of_an_unchanged_build_is_still_zero(home):
    day = _ten_then(home, FAILED)
    code, output = _compare("@class", _build(home, day, 100), "--band-from-class", "--fail-on-regression")
    assert code == EXIT_OK, output
