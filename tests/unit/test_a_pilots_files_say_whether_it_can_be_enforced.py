"""UX-4240: `bga pilot-results` reads the two files that the pilot kit keeps, of any version of it."""

import random
import shutil
from pathlib import Path

import pytest

from bga import cli
from bga.pilot_results import overhead
from tests.unit.test_a_pilot_kit_runs_report_only import Pilot

#: The lines that the kit of 0.10.0 wrote on 40 real builds and their uncaptured twins (UX-4140).
KEPT = Path(__file__).resolve().parents[1] / "fixtures/pilot_kept"


def _stamp(number: int) -> str:
    return f"202701{1 + number // 24:02d}T{number % 24:02d}0000Z"


def _folder(path: Path, builds=(), verdicts=()) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    for name, rows in (("builds.tsv", builds), ("verdicts.tsv", verdicts)):
        (path / name).write_text("".join("\t".join(map(str, row)) + "\n" for row in rows))
    return path


def _build(number, arm="captured", wall=600, code=0, kind="review", variant="default"):
    return (_stamp(number), kind, variant, arm, wall, code)


def _verdict(number, judged="elements", code=0, kind="review", variant="default"):
    return (_stamp(number), kind, variant, judged, code)


@pytest.fixture
def said(capsys):
    def run(*folders) -> str:
        code = cli.main(["pilot-results", *map(str, folders)])
        out, err = capsys.readouterr()
        assert (code, err) == (0, "")
        return " ".join(out.split())

    return run


class TestTheRealPilot:
    def test_every_figure_of_the_rehearsal(self, said):
        text = said(KEPT)
        for line in (
            "The pilot: 78 builds, 2026-12-28 to 2026-12-28 review, default: 78 builds",
            "captured 40, 2 of them failed or cancelled and not counted below",
            "uncaptured 38, left out by the sample",
            "judged 23 of 38",
            "11 by the total time of earlier builds: 8 passed, 3 less efficient",
            "12 by the fixed 1% rule, which fails no job: 3 passed, 5 slower, 4 less efficient",
            "not judged 15 with no verdict",
            "would fail 3 with PILOT_ENFORCE=on 20261228T205002Z less efficient 20261228T205729Z less efficient"
            " 20261228T213907Z less efficient overhead",
            "can enforce no: 5 of the last 10 captured builds were judged by the class's own history",
            "total times are a fair measure only where each build builds the same elements",
        ):
            assert line in text

    def test_its_overhead_is_not_claimed(self, said):
        """The same builds in pairs differ by 2.9%; the two files do not say which are a pair."""
        assert "10% longer (95% range: 23% less to 63% longer); too wide to tell an overhead from none" in said(KEPT)

    def test_artifacts_that_repeat_the_lines_read_as_one_pilot(self, said, tmp_path):
        for run in ("lines/1", "lines/2"):
            shutil.copytree(KEPT, tmp_path / run)
        alone, twice = said(KEPT), said(tmp_path / "lines")
        assert twice == alone.replace("2026-12-28 review", "2026-12-28, from 2 folders review", 1)
        assert said(tmp_path / "lines", tmp_path / "lines/1") == twice

    def test_the_kit_of_this_tree_writes_what_is_read(self, said, tmp_path):
        pilot = Pilot(tmp_path)
        for number, seconds in enumerate((100, 101, 102, 103)):
            pilot.keep(f"20260101T00000{number}Z", seconds)
        for step in ("capture", "report"):
            assert pilot.run(step).returncode == 0
        text = said(pilot.kept)
        assert "captured 1 " in text and "judged 1 of 1 " in text and "does not know" not in text
        assert "would fail 1 with PILOT_ENFORCE=on" in text


class TestWhatIsJudged:
    def test_one_folders_verdict_is_not_the_other_jobs(self, said, tmp_path):
        """Two pull requests' jobs of one second have one name."""
        one = _folder(tmp_path / "1", [_build(0, wall=100)], [_verdict(0, code=4)])
        two = _folder(tmp_path / "2", [_build(0, wall=200, code=1)], [_verdict(0, "none", 6)])
        text = said(one, two)
        assert "captured 2, 1 of them failed" in text
        assert "judged 1 of 1 " in text and "would fail 1 " in text

    def test_a_verdict_whose_build_line_is_elsewhere(self, said, tmp_path):
        apart = _folder(tmp_path / "1", [_build(0)]), _folder(tmp_path / "2", [], [_verdict(0)])
        text = said(*apart)
        assert "review, default: 1 build " in text and "judged 1 of 1 " in text

    def test_a_verdict_does_not_say_that_its_build_finished(self, said, tmp_path):
        """The report runs after a failed build too, so without the build's line a red is not a slowdown."""
        text = said(_folder(tmp_path / "k", [_build(1)], [_verdict(0, code=4), _verdict(1)]))
        assert "captured 2 end unknown 1 of them: a verdict with no line in builds.tsv, not counted below" in text
        assert "judged 1 of 1 " in text and "would fail 0 " in text and "not known yet: 1 captured build " in text

    def test_each_word_of_the_kit_and_one_of_a_later_kit(self, said, tmp_path):
        words = [
            ("elements", 4),
            ("band", 5),
            ("rule", 4),
            ("later", 4),
            ("none", 8),
            ("none", 0),
            ("band", 6),
            ("elements", 1),
        ]
        folder = _folder(
            tmp_path / "k",
            [_build(at) for at in range(9)],
            [(*_verdict(at, word, code), "a later column") for at, (word, code) in enumerate(words)],
        )
        text = said(folder)
        assert (
            "judged 4 of 9 1 by each element's own earlier times: 1 slower"
            " 1 by the total time of earlier builds: 1 less efficient"
            " 1 by the fixed 1% rule, which fails no job: 1 slower"
            ' 1 by "later", a word this bga does not know: 1 slower' in text
        )
        for why in ("2 with too little history", "failed (exit 6)", "failed (exit 1)", "1 with no verdict"):
            assert why in text
        assert "would fail 2 " in text

    def test_a_build_that_failed_is_no_slowdown(self, said, tmp_path):
        text = said(_folder(tmp_path / "k", [_build(0, code=1)], [_verdict(0, code=4)]))
        assert "judged 0 of 0 not judged 0 would fail 0 " in text

    def test_classes_are_apart_and_the_largest_first(self, said, tmp_path):
        builds = [_build(0), _build(1, kind="night"), _build(2, kind="night"), _build(3, variant="arch=arm")]
        text = said(_folder(tmp_path / "k", builds, [_verdict(1, code=4, kind="night")]))
        places = [text.index(name) for name in ("night, default: 2", "review, arch=arm: 1", "review, default: 1")]
        assert places == sorted(places)
        assert text.count("would fail 0 ") == 2

    def test_a_long_list_of_reds_ends_with_the_newest(self, said, tmp_path):
        folder = _folder(tmp_path / "k", map(_build, range(12)), [_verdict(at, code=4) for at in range(12)])
        text = said(folder)
        assert "the last 10, after 2 earlier" in text
        assert _stamp(1) not in text and _stamp(2) in text and _stamp(11) in text


class TestEnoughHistory:
    def _of(self, said, path, *words):
        folder = _folder(
            path,
            [_build(at) for at in range(len(words))],
            [_verdict(at, word) for at, word in enumerate(words) if word],
        )
        return said(folder).split("can enforce ")[1]

    def test_the_last_ten_decide(self, said, tmp_path):
        text = self._of(said, tmp_path / "a", None, *["rule"] * 4, *["elements"] * 10)
        assert text == "yes: each of the last 10 captured builds was judged by the class's own history"

    @pytest.mark.parametrize("gap", ["rule", "none", None, "later"])
    def test_one_without_history_is_a_no(self, said, tmp_path, gap):
        text = self._of(said, tmp_path / "a", *["elements"] * 5, gap, *["elements"] * 4)
        assert text.startswith("no: 9 of the last 10 ") and "would let the others pass" in text

    def test_nine_are_too_few_to_say(self, said, tmp_path):
        assert self._of(said, tmp_path / "a", *["elements"] * 9).startswith("not known yet: 9 captured builds")

    @pytest.mark.parametrize(
        "walls, ready",
        [
            ([8] * 10, False),
            ([29] * 10, False),
            ([30] * 10, True),
            ([8] * 4 + [40] * 6, True),
            ([8] * 6 + [40] * 4, False),
        ],
    )
    def test_a_class_of_short_builds_is_not_ready(self, said, tmp_path, walls, ready):
        """UX-4342: 2 of 17 judged builds of 8 s were red with nothing slowed, by the total and by the efficiency gate."""
        verdicts = [_verdict(at) for at in range(10)]
        text = said(_folder(tmp_path / "a", [_build(at, wall=wall) for at, wall in enumerate(walls)], verdicts))
        assert ("can enforce yes: " in text) is ready, text
        if not ready:
            assert "s, and under 30 s a second that comes and goes fails the total or the efficiency gate" in text

    def test_totals_are_said_to_be_totals(self, said, tmp_path):
        assert "yes: " in (text := self._of(said, tmp_path / "a", *["band"] * 10)) and "the same elements" in text


class TestOverhead:
    def test_ten_percent_put_in_is_in_the_range(self, said, tmp_path):
        seed = random.Random(4240)
        walls = [round(seed.gauss(1000, 30)) for _ in range(80)]
        builds = [
            _build(at, "captured" if at % 2 else "plain", round(wall * (1.1 if at % 2 else 1)))
            for at, wall in enumerate(walls)
        ]
        text = said(_folder(tmp_path / "k", builds))
        assert "took 8% longer (95% range: 7% longer to 10% longer), from 40 captured and 40 uncaptured" in text

    def test_it_is_the_middle_of_all_pairs(self):
        ours, theirs = [3, 5, 8, 13, 21, 34], [2, 4, 7, 9, 30]
        pairs = sorted(a / b for a in ours for b in theirs)
        assert overhead(ours, theirs) == pytest.approx(((pairs[14] + pairs[15]) / 2, pairs[3], pairs[26]))

    def test_its_range_holds_the_truth_19_times_in_20(self):
        seed, held = random.Random(1), 0
        for _ in range(400):
            ours, theirs = ([seed.lognormvariate(6, 0.8) for _ in range(count)] for count in (8, 24))
            _, low, high = overhead(ours, theirs)
            held += low <= 1 <= high
        assert 0.92 <= held / 400 <= 0.98

    @pytest.mark.parametrize(
        "arms, line",
        [
            (["captured"] * 3 + ["plain"] * 3, "not known yet: 3 captured and 3 uncaptured builds are too few"),
            (["captured"] * 9 + ["unready"] * 9, "not known: no finished build of this class ran without bga"),
        ],
    )
    def test_what_cannot_be_said_is_not(self, said, tmp_path, arms, line):
        assert f"overhead {line}" in said(_folder(tmp_path / "k", [_build(at, arm) for at, arm in enumerate(arms)]))

    def test_only_finished_builds_count(self, said, tmp_path):
        builds = [_build(at, "captured" if at % 2 else "plain", 600) for at in range(20)]
        broken = [_build(20 + at, "captured", 9000, 143) for at in range(20)]
        assert "took the same (95% range: the same to the same)" in said(_folder(tmp_path / "k", builds + broken))


class TestWhatCannotBeRead:
    def test_a_torn_line_is_counted_and_the_rest_read(self, said, tmp_path):
        folder = _folder(tmp_path / "k", [_build(0), ("x", "review")], [_verdict(0)])
        with open(folder / "verdicts.tsv", "a") as handle:
            handle.write("\n" + "\t".join(map(str, _verdict(1, code=4))))
        shutil.copytree(folder, tmp_path / "again")
        text = said(tmp_path)
        assert "review, default: 1 build " in text and "Not read: 2 lines" in text

    @pytest.mark.parametrize("made", [False, True])
    def test_no_pilot_there_exits_2(self, capsys, tmp_path, made):
        folder = tmp_path / "k"
        if made:
            folder.mkdir()
        assert cli.main(["pilot-results", str(folder)]) == 2
        out, err = capsys.readouterr()
        assert out == "" and str(folder) in err and err.count("\n") == 1

    def test_a_name_with_a_control_character_does_not_reach_the_terminal(self, capsys, tmp_path):
        assert cli.main(["pilot-results", str(_folder(tmp_path / "k", [_build(0, kind="a\x1b[31m")]))]) == 0
        assert "\x1b" not in capsys.readouterr().out
