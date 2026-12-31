"""UX-4221: CPU time fails a review, the clock names an element, and the comment says which of them judged.

The first class reads the element times of rounds 344 and 348. The others build the store of `UX-4143`'s guard, with a Plane 2 report
beside each run, its CPU block written by the tracer's own fold.
"""

import json
import math
import re

import pytest

from bga import by_element
from bga.exceptions import EXIT_OK, EXIT_REGRESSION
from tests.unit.test_a_review_is_judged_by_its_elements import (
    COMMENT,
    GATE,
    SPEEDS,
    USUAL,
    _at,
    _row,
    _run,
)
from tests.unit.test_the_band_comes_from_the_class import REPO, SECOND, _compare
from tests.unit.test_the_band_is_drawn_on_the_candidates_host import HOST_B
from tools.bst_native_build_tracer import compute_cpu_time, load_and_summarize

REAL = json.loads((REPO / "docs/audits/data/round-348/element_times.json").read_text(encoding="utf-8"))
REVIEWS = [build for build in REAL if build["type"] == "review"]


def _of(build, column):
    return {uid: int(took[column] * SECOND) for uid, took in build["run"].items() if took[column] is not None}


def _judged(build, past):
    return by_element.judge_both(
        _of(build, 0),
        [_of(other, 0) for other in past],
        by_element.Cpu(_of(build, 1), "off"),
        [by_element.Cpu(_of(other, 1), "off") for other in past],
    )


def _history_of(series):
    return [build for build in REVIEWS if build["series"] == series and build["wave"] == "history"]


@pytest.fixture(scope="module")
def judged():
    asked = [build for build in REVIEWS if build["wave"] != "history"]
    return {(b["series"], b["name"]): (b, _judged(b, _history_of(b["series"]))) for b in asked}


class TestTheTwoSeries:
    def test_no_review_that_nothing_slowed_fails(self, judged):
        found = [read for build, read in judged.values() if not build["slowed"] and not read["withheld"]]
        assert len(found) == 24 and {read["judged_by"] for read in found} == {"cpu"}
        assert not any(by_element.failed(read) for read in found)

    def test_each_one_slowed_by_half_or_more_fails(self, judged):
        found = [read for build, read in judged.values() if re.search("slow(50|100)", build["name"])]
        assert len(found) == 9 and all(by_element.failed(read) for read in found)

    def test_the_limits_are_the_first_step_over_series_one(self):
        """Read off its history builds, each judged by the others, and not off a review."""
        past = _history_of(1)
        found = [_judged(build, [other for other in past if other is not build]) for build in past]
        worst = max(read["ratio"] for read in found)
        element = max(
            row["ratio"]
            for read in found
            for row in read["elements"]
            if row["builds_n"] >= by_element.STANDS_OUT_SEEN
            and row["candidate_us"] - row["usual_us"] >= by_element.STANDS_OUT_US
        )
        assert math.ceil(worst * 20) / 20 == pytest.approx(1 + by_element.CPU_LIMIT_PCT / 100)
        assert math.ceil(element * 20) / 20 == by_element.CPU_STANDS_OUT_RATIO

    def test_a_review_that_only_its_company_slowed_is_named_and_passes(self, judged):
        found = judged[2, "58cdabf4"][1]
        assert found["by_clock"]["ratio"] > found["by_clock"]["limit"] and found["ratio"] < 1.05
        assert "`components/gstreamer-plugins-base.bst` 210" in by_element.clock_line(found)

    def test_every_element_slower_is_said(self, judged):
        said = {name: by_element.machine_line(read) for (_, name), (_, read) in judged.items()}
        assert [name for name, line in said.items() if line] == ["094beccb-all-x2"]


CPU_USUAL = {uid: 3 * seconds for uid, seconds in USUAL.items()}


def _plane2(run, took, spine=None, **more):
    """The Plane 2 report of a sandbox for each element, one process each; `None` is a process that said nothing."""
    records = [
        {
            "element": uid,
            "start_ts": 0.0,
            "end_ts": 1.0,
            **({} if seconds is None else {"cpu_us": int(seconds * SECOND)}),
        }
        for uid, seconds in took.items()
    ]
    report = {"cpu_time": compute_cpu_time(records), **more}
    if spine:
        report["spine_policy"] = {"policy": spine, "sandboxes": len(took), "spine_traced": len(took)}
    (run.parent / "plane2.json").write_text(json.dumps(report))
    return run


def _cpu(speed, only=USUAL, **slowed):
    return {uid: CPU_USUAL[uid] * speed * slowed.get(uid[0], 1) for uid in only}


@pytest.fixture
def home(tmp_path):
    (tmp_path / "project.conf").write_text("name: ux4221\n", encoding="utf-8")
    return tmp_path / ".bga" / "runs"


def _history(home, host=HOST_B, measured=10, **more):
    for day, speed in enumerate(SPEEDS, 1):
        run = _run(home, day, _at(speed), host)
        if day <= measured:
            _plane2(run, _cpu(speed), **more)


def _comment(candidate, *flags):
    return _compare("@class", candidate, *GATE, *COMMENT, *flags)


class TestWhichOfTheTwoJudges:
    def test_more_cpu_time_fails(self, home):
        _history(home)
        code, output = _comment(_plane2(_run(home, 20, _at(1)), _cpu(1, b=1.5)))

        assert code == EXIT_REGRESSION, output
        assert (
            "**REGRESSED** — 6 of 6 built elements have earlier times, and took x1.12 the CPU time that those" in output
        )
        assert "Slower, in CPU time: `b.bst` 225.0s, usually 150.0s on this machine (x1.50)" in output
        assert _row(output, "Element times") == ("FAIL", "x1.12 of the expected CPU time, limit x1.10")
        assert "Regression gate FAILED: 6 of 6 built elements" in output and "by the clock" not in output.lower()

    def test_more_time_for_the_same_cpu_time_is_named_and_passes(self, home):
        """A wait, a lost `-j`, or more company."""
        _history(home)
        code, output = _comment(_plane2(_run(home, 20, _at(1, a=2)), _cpu(1)))

        assert code == EXIT_OK, output
        assert _row(output, "Element times") == ("pass", "x1.00 of the expected CPU time, limit x1.10")
        assert (
            "By the clock alone, much slower than in each earlier build: `a.bst` 120.0s, usually 60.0s on this machine (x2.00)"
            in output
        )
        assert "No gate fails for that alone" in output

    def test_an_element_that_cpu_time_names_is_not_named_again_by_the_clock(self, home):
        _history(home)
        code, output = _comment(_plane2(_run(home, 20, _at(1, f=3)), _cpu(1, f=1.3)))

        assert code == EXIT_OK, output
        assert (
            "Much more CPU time than in each earlier build, though" in output
            and "`f.bst` 39.0s, usually 30.0s" in output
        )
        assert "By the clock alone" not in output

    @pytest.mark.parametrize("took, code", [({}, EXIT_OK), ({"a": 2}, EXIT_REGRESSION)])
    def test_a_build_without_cpu_times_is_judged_by_the_clock(self, home, took, code):
        _history(home)
        found, output = _comment(_run(home, 20, _at(1, **took)))

        assert found == code and "the limit is x1.15; judged by the clock, for this build has no CPU times" in output, (
            output
        )
        assert _row(output, "Element times")[1].endswith("limit x1.15; by the clock, for this build has no CPU times")

    @pytest.mark.parametrize("measured, said", [(9, "9 earlier builds have"), (1, "1 earlier build has")])
    def test_a_history_with_too_few_cpu_times_is_read_by_the_clock(self, home, measured, said):
        _history(home, measured=measured)
        code, output = _comment(_plane2(_run(home, 20, _at(1)), _cpu(1, a=5)))

        assert code == EXIT_OK, output
        assert (
            f"judged by the clock, for {said} CPU times read as this one's were, with the ptrace spine or without it, 10 are needed"
            in output
        )

    @pytest.mark.parametrize(
        "before, now, judged_by", [("on", "on", "cpu"), (None, "off", "cpu"), (None, "on", "clock")]
    )
    def test_builds_measured_in_another_way_give_no_cpu_times(self, home, before, now, judged_by):
        _history(home, spine=before)
        found = _document(_plane2(_run(home, 20, _at(1)), _cpu(1, a=5), spine=now))
        assert found["judged_by"] == judged_by
        assert (found["cpu_withheld"], found["cpu_builds_n"]) == (
            (None, 10) if judged_by == "cpu" else ("few-cpu-builds", 0)
        )

    @pytest.mark.parametrize("took, why", [
        (_cpu(1, ("a.bst", "b.bst")), "few-cpu-elements"),
        ({**_cpu(1, ("d.bst", "e.bst", "f.bst")), "a.bst": None}, "little-cpu"),
        (dict.fromkeys(USUAL), "no-cpu"),
    ])  # fmt: skip
    def test_what_the_hook_saw_in_part_does_not_judge_the_whole(self, home, took, why):
        _history(home)
        found = _document(_plane2(_run(home, 20, _at(1)), took))
        assert (found["judged_by"], found["cpu_withheld"], found["by_clock"]) == ("clock", why, None)
        assert found["limit"] == pytest.approx(1.15)

    def test_an_element_that_mostly_waits_counts_as_measured(self, home):
        """Its CPU time is under 2 s, so it is not judged; the hook did see it."""
        for day, speed in enumerate(SPEEDS, 1):
            _plane2(
                _run(home, day, _at(speed)),
                {**_cpu(speed, ("d.bst", "e.bst", "f.bst")), "a.bst": 1, "b.bst": 1, "c.bst": 1},
            )
        took = {**_cpu(1, ("d.bst", "e.bst", "f.bst")), "a.bst": 1, "b.bst": 1, "c.bst": 1}
        found = _document(_plane2(_run(home, 20, _at(1)), took))
        assert (found["judged_by"], found["judged_n"], found["built_n"]) == ("cpu", 3, 6)
        assert found["judged_share"] == pytest.approx(60 / 210)

    @pytest.mark.parametrize("missed, judged", [(None, 6), (0.4, 6), (0.6, 5)])
    def test_an_element_whose_cpu_time_was_mostly_missed_is_left_to_the_clock(self, home, missed, judged):
        """Its little CPU time is as usual whatever it did, so it would only make the build look better."""
        _history(home)
        run = _plane2(_run(home, 20, _at(1, c=2)), _cpu(1))
        path = run.parent / "plane2.json"
        report = json.loads(path.read_text())
        if missed is not None:
            report["cpu_time"]["per_element"]["c.bst"].update(kernel_cpu_us=1000, missed_cpu_us=int(1000 * missed))
        path.write_text(json.dumps(report))
        found = _document(run)
        assert (found["judged_by"], found["judged_n"], found["built_n"]) == ("cpu", judged, 6)
        assert [row["element_uid"] for row in found["by_clock"]["elements"]] == ["c.bst"]

    def test_the_report_that_is_named_is_the_one_read(self, home, tmp_path):
        _history(home)
        run = _plane2(_run(home, 20, _at(1)), _cpu(1, a=5))
        named = (run.parent / "plane2.json").rename(tmp_path / "elsewhere.json")
        assert _document(run)["judged_by"] == "clock"
        assert _document(run, "--candidate-plane2", str(named))["verdict_kind"] == "regressed"

    def test_names_that_are_no_elements_are_not_read(self, home):
        _history(home)
        run = _plane2(_run(home, 20, _at(1)), _cpu(1), element_attribution={"reliable": False})
        assert _document(run)["cpu_withheld"] == "no-cpu"

    def test_a_report_that_cannot_be_read_is_none(self, home):
        _history(home)
        run = _run(home, 20, _at(1))
        (run.parent / "plane2.json").write_text("[1]")
        assert _document(run)["cpu_withheld"] == "no-cpu"

    def test_too_few_earlier_builds_are_said_as_before(self, home):
        for day in (1, 2):
            _plane2(_run(home, day, _at(1)), _cpu(1))
        found = _document(_plane2(_run(home, 20, _at(1)), _cpu(1)))
        assert (found["withheld"], found["judged_by"], found["cpu_withheld"]) == ("few-builds", None, None)

    def test_the_threshold_moves_the_limit(self, home):
        _history(home)
        run = _plane2(_run(home, 20, _at(1)), _cpu(1, b=1.5))
        assert _compare("@class", run, *GATE, "--regression-threshold", "20")[0] == EXIT_OK

    def test_a_slower_machine_is_said_by_either_time(self, home):
        _history(home)
        for day, clock, cpu, said in ((20, 1, 2, "x2.00 its usual CPU time"), (21, 2, 1, "x2.00 its usual time")):
            code, output = _comment(_plane2(_run(home, day, _at(clock)), _cpu(cpu)))
            assert code == EXIT_OK and output.count(f"The median element took {said}, more than in every") == 1, output

    def test_the_text_report_says_the_same(self, home):
        _history(home)
        text = _compare("@class", _plane2(_run(home, 20, _at(1, a=2)), _cpu(1)), *GATE)[1]
        assert "By element: By the clock alone, much slower" in text and "x1.00 the CPU time that those predict" in text


def _document(candidate, *flags):
    output = _compare("@class", candidate, "--elements-from-class", *flags, "--format", "json")[1]
    return json.JSONDecoder().raw_decode(output[output.index("{") :])[0]["element_history"]


class TestKeptBundles:
    def test_their_cpu_times_judge(self, home, tmp_path):
        """`bga bundle --export` as the pilot kit calls it; 0.10.0's is the same code."""
        from bga import bundle

        _history(home)
        kept = tmp_path / "kept"
        kept.mkdir()
        for snapshot in sorted(home.iterdir()):
            bundle.export(str(snapshot), str(kept / f"{snapshot.name}.bga-bundle.tar.gz"))
        elsewhere = tmp_path / "job" / "runs"
        run = _plane2(_run(elsewhere, 20, _at(1)), _cpu(1, b=1.5))
        found = _document(run, "--bundles", str(kept))
        assert (found["judged_by"], found["cpu_builds_n"], found["verdict_kind"]) == ("cpu", 10, "regressed")


def test_the_guides_state_the_numbers_the_code_has():
    for name in ("pilot.md", "ci-comment.md", "cli.md"):
        text = " ".join((REPO / "docs/guides" / name).read_text(encoding="utf-8").split())
        assert f"over {1 + by_element.CPU_LIMIT_PCT / 100:.2f} times the CPU time" in text, name
        named = f"{by_element.CPU_STANDS_OUT_RATIO} times its usual CPU time"
        assert named in text or name == "cli.md", name


class TestAHookThatReadsThreadedLeavers:
    """`UX-4321`: `new` counts the CPU of a threaded linker, `old` does not, and no mix of the two moves a verdict."""

    CLOCK = {f"e{at:02}.bst": 60 * SECOND for at in range(20)}

    def _capture(self, tmp_path, name, new, linked=6, spine="off", slowed=()):
        rows = {}
        for at, uid in enumerate(self.CLOCK):
            took, left = 50 * SECOND * (2 if uid in slowed else 1), 40 * SECOND if at < linked else 0
            seen = left if new or spine == "on" else 0
            rows[uid] = {
                "measured": 3,
                "cpu_us": took + seen,
                "kernel_cpu_us": took + left,
                "missed_cpu_us": left - seen,
            }
            if new:
                rows[uid]["left_cpu_us"] = left if spine == "off" else 0
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps({"cpu_time": {"per_element": rows}, "spine_policy": {"policy": spine}}))
        return by_element.cpu_of(str(tmp_path), str(path))

    @pytest.mark.parametrize("spine", ["off", "on"])
    @pytest.mark.parametrize("linked", [6, 12])
    @pytest.mark.parametrize("news", [0, 1, 7, 14, 15])
    @pytest.mark.parametrize("new", [True, False], ids=["new", "old"])
    def test_no_mix_of_captures_moves_an_unchanged_build(self, tmp_path, new, news, linked, spine):
        past = [self._capture(tmp_path, f"p{at}", at < news, linked, spine) for at in range(15)]
        own = self._capture(tmp_path, "own", new, linked, spine)
        read = by_element.judge_both(self.CLOCK, [self.CLOCK] * 15, own, past)
        assert (read["judged_by"], read["ratio"]) == ("cpu", 1.0) and {row["ratio"] for row in read["elements"]} == {
            1.0
        }

    def test_among_new_captures_the_linker_is_judged(self, tmp_path):
        past = [self._capture(tmp_path, f"p{at}", True) for at in range(15)]
        own = self._capture(tmp_path, "own", True)
        read = by_element.judge_both(self.CLOCK, [self.CLOCK] * 15, own, past)
        assert {row["usual_us"] for row in read["elements"]} == {50 * SECOND, 90 * SECOND}

    def test_a_slower_element_is_named_across_the_two(self, tmp_path):
        past = [self._capture(tmp_path, f"p{at}", False) for at in range(15)]
        own = self._capture(tmp_path, "own", True, slowed=("e01.bst", "e15.bst"))
        read = by_element.judge_both(self.CLOCK, [self.CLOCK] * 15, own, past)
        assert [row["element_uid"] for row in read["elements"] if row["ratio"] > 1.9] == ["e01.bst", "e15.bst"]

    def test_an_element_that_no_older_build_has_keeps_its_linker(self):
        new = by_element.Cpu({"old.bst": 9, "new.bst": 9}, "off", {"old.bst": 2, "new.bst": 2})
        read, past = by_element._alike(new, [by_element.Cpu({"old.bst": 2}, "off", None), new])
        assert read == past[1] == {"old.bst": 2, "new.bst": 9} and past[0] == {"old.bst": 2}

    def test_an_element_that_was_mostly_its_linker_leaves_the_reading_across_the_two(self, tmp_path):
        row = {"measured": 1, "cpu_us": 95, "kernel_cpu_us": 100, "missed_cpu_us": 5, "left_cpu_us": 90}
        (tmp_path / "r.json").write_text(json.dumps({"cpu_time": {"per_element": {"lld.bst": row}}}))
        read = by_element.cpu_of(str(tmp_path), str(tmp_path / "r.json"))
        assert (read.us, read.without) == ({"lld.bst": 95}, {})

    @staticmethod
    def _linker(tmp_path, name, link, how):
        """Four elements, one of them 10 s and a link of `link` s that said its CPU as `how`; before 0.11 none said what it missed."""
        rows = {f"c{at}.bst": {"measured": 3, "cpu_us": 20 * SECOND, "left_cpu_us": 0} for at in range(3)}
        whole = (10 + link) * SECOND
        rows["lld.bst"] = {"measured": 3, "cpu_us": whole, "kernel_cpu_us": whole, "missed_cpu_us": 0}
        rows["lld.bst"]["left_cpu_us"] = link * SECOND if how == "threaded" else 0
        if how == "before 0.11":
            rows = {uid: {"measured": 3, "cpu_us": 20 * SECOND} for uid in rows}
            rows["lld.bst"]["cpu_us"] = 10 * SECOND
        (tmp_path / name).write_text(json.dumps({"cpu_time": {"per_element": rows}}))
        return by_element.cpu_of(str(tmp_path), str(tmp_path / name))

    @pytest.mark.parametrize(
        ("before", "now", "link", "judged_by", "fails"),
        [
            ("before 0.11", "threaded", 120, "clock", True),
            ("plain", "threaded", 60, "cpu", False),
            ("threaded", "plain", 60, "cpu", False),
            ("plain", "threaded", 120, "cpu", True),
        ],
    )
    def test_how_a_linker_leaves_hides_no_slowdown_and_makes_none(self, tmp_path, before, now, link, judged_by, fails):
        clock = dict.fromkeys(("c0.bst", "c1.bst", "c2.bst"), 20 * SECOND)
        past = [self._linker(tmp_path, f"p{at}", 60, before) for at in range(15)]
        own = self._linker(tmp_path, "own", link, now)
        read = by_element.judge_both(
            {**clock, "lld.bst": (10 + link) * SECOND}, [{**clock, "lld.bst": 70 * SECOND}] * 15, own, past
        )
        assert (read["judged_by"], by_element.failed(read)) == (judged_by, fails)

    @pytest.mark.parametrize(("was", "now"), [(40, 80), (20, 90), (20, 99)])
    def test_a_linker_that_is_its_sandboxs_first_process_hides_no_slowdown(self, tmp_path, was, now):
        """An older hook's report could not say what it missed there: null, and the rest was judged."""

        def capture(name, new, own):
            rows = {f"e{at}.bst": {"measured": 3, "cpu_us": 60 * SECOND} for at in range(5)}
            whole = (own + 100) * SECOND
            told = {"kernel_cpu_us": whole, "missed_cpu_us": 0, "left_cpu_us": 100 * SECOND, "cpu_us": whole}
            told["kernel_by_reading"] = True
            rows["lld.bst"] = {"measured": 3, "cpu_us": own * SECOND, "missed_cpu_us": None, **(told if new else {})}
            (tmp_path / name).write_text(json.dumps({"cpu_time": {"per_element": rows}}))
            return by_element.cpu_of(str(tmp_path), str(tmp_path / name))

        clock = {f"e{at}.bst": 60 * SECOND for at in range(5)}
        past = [capture(f"p{at}", False, was) for at in range(15)]
        history = [{**clock, "lld.bst": (was + 100) * SECOND}] * 15
        own = capture("own", True, now)
        read = by_element.judge_both({**clock, "lld.bst": (now + 100) * SECOND}, history, own, past)
        assert by_element.failed(read) and (read["judged_by"], read["judged_n"]) == ("cpu", 6)


class TestAHookThatReadsAShellsForks:
    """`UX-4463`: a report holds the CPU of a shell's own forks, and the review is judged as one that lacks it."""

    CLOCK = {f"e{at}.bst": 60 * SECOND for at in range(6)}
    HEAD = "{word} pid={pid} ppid={ppid} ts={ts:.9f} element={uid} inv={uid} "

    def _capture(self, tmp_path, name, forks, burn=30, slowed=()):
        """Each element is a shell with its forks and a compiler. `forks`: `read`, `lost` as an older hook's log, or `none` ran."""
        lines = []
        for uid in self.CLOCK:
            sh, slow = {"uid": uid, "pid": 5, "ppid": 1}, 2 if uid in slowed else 1
            waited = 40 * slow + (burn if forks != "none" else 0)
            said = "utime={} stime=0 cutime={} cstime=0 maxrss_kb=5 start={} argv=whole cmd={}\n"
            fork = self.HEAD.format(word="END", ts=9, **{**sh, "pid": 6, "ppid": 5})
            lines += [
                self.HEAD.format(word="START", ts=1, **sh) + "start=1 argv=whole cmd=sh\n",
                self.HEAD.format(word="START", ts=2, uid=uid, pid=7, ppid=5) + "start=2 argv=whole cmd=cc1\n",
                self.HEAD.format(word="END", ts=8, uid=uid, pid=7, ppid=5) + said.format(40 * slow, 0, 2, "cc1"),
                *([fork + f"utime={burn} stime=0 src=fork of=5 start=1 cmd=\n"] if forks == "read" else []),
                self.HEAD.format(word="END", ts=10, **sh) + said.format(20, waited, 1, "sh"),
            ]
        (tmp_path / f"{name}.log").write_text("".join(lines))
        report = load_and_summarize(str(tmp_path / f"{name}.log"))
        assert report["cpu_time"]["per_element"]["e0.bst"]["forks_cpu_us"] == (
            burn * SECOND if forks == "read" else None
        )
        (tmp_path / f"{name}.json").write_text(json.dumps(report))
        return by_element.cpu_of(str(tmp_path), str(tmp_path / f"{name}.json"))

    @pytest.mark.parametrize("slowed", [(), ("e1.bst",)], ids=["unchanged", "one slower"])
    @pytest.mark.parametrize("burn", [30, 90], ids=["a part", "most of it"])
    @pytest.mark.parametrize("news", [0, 1, 8, 14, 15])
    def test_no_mix_of_hooks_moves_a_verdict(self, tmp_path, news, burn, slowed):
        clock = {uid: took * (2 if uid in slowed else 1) for uid, took in self.CLOCK.items()}
        reads = []
        for own, mix in (("lost", 0), ("lost", news), ("read", news)):
            past = [self._capture(tmp_path, f"p{at}", "read" if at < mix else "lost", burn) for at in range(15)]
            reads.append(
                by_element.judge_both(clock, [self.CLOCK] * 15, self._capture(tmp_path, "own", own, burn, slowed), past)
            )
        assert reads[0] == reads[1] == reads[2]
        assert reads[0]["judged_by"] == ("cpu" if burn == 30 else "clock") and by_element.failed(reads[0]) is bool(
            slowed
        )

    def test_a_programs_own_cpu_is_read_without_them(self, tmp_path):
        old, new = (self._capture(tmp_path, how, how) for how in ("lost", "read"))
        assert old.programs == new.programs and new.programs["e0.bst"] == {
            "sh": (20 * SECOND, 1),
            "cc1": (40 * SECOND, 1),
        }

    def test_forks_that_nobody_waited_for_leave_the_element_judged(self, tmp_path):
        """`( burn & )`: `cpu_us` is over the kernel's count and `missed_cpu_us` stops at 0, which is less than the part."""
        old = {"measured": 3, "cpu_us": 82, "kernel_cpu_us": 109, "missed_cpu_us": 27}
        new = {**old, "cpu_us": 82 + 60, "missed_cpu_us": 0, "forks_cpu_us": 60}
        read = []
        for name, row in (("old", old), ("new", new)):
            (tmp_path / name).write_text(json.dumps({"cpu_time": {"per_element": {"e.bst": row}}}))
            read.append(by_element.cpu_of(str(tmp_path), str(tmp_path / name)))
        assert read[0].us == read[1].us == {"e.bst": 82}
