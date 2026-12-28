"""`UX-2414`, `UX-3751`: a breaker Low is one line until its group repeats; a repeat needs a row above Low.

holds: rules.md#systems-code-tools-jobserver-tools-native-trace-the-tracer-gets-a-breaker-after-the-integrator-when-dev-breaker-due-py-says-due-and-again-on-each-commit-answering-a-review-finding-ux-1491-a-breakers-low-is-one-line-under-breaker-lows-until-its-group-repeats-ux-2414-ux-3751
"""

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_close_task as tasks
import dev_lows as lows

SHORT = (
    "- low · `tools/jobserver/vault.py` · failed-write · wrong-figure · a short write leaves a torn row · `/dev/full`"
)
#: The same effect in the same part under another file and class: one group with SHORT.
CUT = "- low · `tools/jobserver/audit.py` · scale · wrong-figure · a cut row is counted twice · `cut.py`"
#: The same file and class as SHORT, another effect: not its group.
STALL = "- low · `tools/jobserver/vault.py` · failed-write · hangs · a full pipe stalls the give back · `64 KiB`"
RED, GREEN = "\N{LARGE RED CIRCLE} Not Started", "\N{LARGE GREEN CIRCLE} Done"


def _document(number, *found):
    return f"# Round {number}\n\n## Findings\n\nHigh: UX-1\n\n## Breaker Lows\n\n" + "\n".join(found) + "\n\n## Close\n"


class Tree:
    def __init__(self, root):
        self.scenarios, self.audits = root / "backlog" / "scenarios", root / "audits"
        self.scenarios.mkdir(parents=True)
        self.audits.mkdir()

    def round(self, number, *found):
        path = self.audits / f"round-{number}.md"
        path.write_text(_document(number, *found), encoding="utf-8")
        return path

    def row(self, number, priority="Low", carries="`pool` · wrong-figure", found="the owner", status=RED):
        header = f"**Lows:** {carries}\n\n" if carries else ""
        (self.scenarios / f"UX-{number}-x.md").write_text(
            f"# UX-{number}: x\n\n**Priority:** {priority} | **Status:** {status} | **Found by:** {found}"
            f" | **Topic:** guards | **Area:** tools\n\n{header}## Motivation\n",
            encoding="utf-8",
        )

    def problems(self):
        return lows.problems(self.scenarios, self.audits)

    def key(self, what):
        return next(low.key for low in lows.lines(self.audits) if what in low.what)


@pytest.fixture
def tree(tmp_path):
    return Tree(tmp_path)


def test_a_first_sighting_is_a_line_and_needs_no_row(tree):
    tree.round(337, SHORT, STALL)
    assert tree.problems() == []


def test_one_effect_under_two_classes_is_one_group_and_needs_a_row(tree):
    tree.round(337, SHORT)
    tree.round(338, CUT)
    (red,) = tree.problems()
    assert "`pool` · wrong-figure was seen 2 times and has no row" in red


def test_unlike_faults_of_one_file_and_class_are_two_groups(tree):
    tree.round(337, SHORT)
    tree.round(338, STALL)
    assert tree.problems() == []


@pytest.mark.parametrize("priority, reds", [("Low", 1), ("Medium", 0), ("High", 0)])
def test_a_repeated_group_needs_a_row_above_low(tree, priority, reds):
    tree.round(337, SHORT)
    tree.round(338, CUT)
    tree.row(3841, priority)
    red = tree.problems()
    assert len(red) == reds and all("only Low rows: UX-3841" in one for one in red)


def test_two_low_rows_of_one_group_are_a_repeat_with_no_line(tree):
    tree.row(3841)
    assert tree.problems() == []
    tree.row(3842)
    assert "UX-3841, UX-3842" in tree.problems()[0]


def test_a_group_that_no_user_meets_may_stay_low(tree):
    tree.row(3841, carries="`process` · ours")
    tree.row(3842, carries="`process` · ours")
    assert tree.problems() == []


def test_a_closed_row_carries_nothing(tree):
    tree.round(337, SHORT)
    tree.round(338, CUT)
    tree.row(3841, "Medium", status=GREEN)
    assert "has no row" in tree.problems()[0]


def test_one_document_that_repeats_a_line_is_one_sighting(tree):
    tree.round(337, SHORT, SHORT, CUT)
    assert tree.problems() == []
    assert len(lows.lines(tree.audits)) == 2


def test_a_dropped_line_leaves_the_group_and_its_document_is_unchanged(tree):
    first = tree.round(337, SHORT)
    tree.round(338, CUT)
    before = first.read_bytes()
    key = tree.key("torn")
    lows.end(key, "dropped nobody fills /dev/full", 339, tree.audits)
    assert tree.problems() == []
    assert [low.what for low in lows.groups(tree.audits, tree.scenarios)["pool", "wrong-figure"].lines] == [
        "a cut row is counted twice"
    ]
    assert first.read_bytes() == before


@pytest.mark.parametrize("how", ["dropped", "dropped ", "fixed", "fixed soon", "old"])
def test_a_line_ends_as_fixed_by_a_row_or_dropped_with_a_reason(tree, how):
    tree.round(337, SHORT)
    with pytest.raises(ValueError, match="not `fixed UX-N`"):
        lows.end(tree.key("torn"), how, 339, tree.audits)


def test_an_end_names_a_line_that_is_there_and_a_row_that_is_there(tree):
    tree.round(337, SHORT)
    folder = tree.audits.parent / "backlog" / "low-ends"
    folder.mkdir()
    (folder / "round-339.md").write_text(
        f"- 0000000 · dropped why\n- {tree.key('torn')} · fixed UX-9\n- {tree.key('torn')} · gone\n", encoding="utf-8"
    )
    red = tree.problems()
    assert len(red) == 3
    assert any("0000000 is no Low line's key" in one for one in red)
    assert any("no task file has that id" in one for one in red)
    assert any("not `- key · fixed UX-N`" in one for one in red)


def test_a_breakers_low_is_no_row_on_its_first_sighting(tree):
    tree.row(3841, found="round 337, the breaker")
    assert "first-sighting" in tree.problems()[0]
    tree.row(3841, "High", found="round 337, the breaker")
    assert tree.problems() == []


def test_a_low_row_names_its_group_from_the_first_id_on(tree):
    tree.row(lows.ROW_FROM - 1, carries="")
    assert tree.problems() == []
    tree.row(lows.ROW_FROM, carries="")
    assert "names no **Lows:**" in tree.problems()[0]


def test_a_row_names_a_known_part_and_effect(tree):
    tree.row(3841, "Medium", carries="`vault` · wrong-figure, `pool` · sadness")
    assert len(tree.problems()) == 2


@pytest.mark.parametrize(
    "line",
    [
        SHORT.replace("- low", "- Low"),
        SHORT.replace("failed-write", "cosmic-ray"),
        SHORT.replace(" · wrong-figure", ""),
        "* low · x",
    ],
)
def test_a_line_off_its_form_is_refused(tree, line):
    tree.round(lows.EFFECT_FROM, line)
    assert any("not `- low" in one for one in tree.problems())


def test_a_line_from_before_the_effects_is_listed_unsorted(tree):
    tree.round(lows.EFFECT_FROM - 1, SHORT.replace(" · wrong-figure", ""))
    assert tree.problems() == []
    assert lows.lines(tree.audits)[0].effect == lows.UNSORTED


def test_check_runs_it_on_the_real_tree():
    run = next(run for _what, run in tasks.CHECKS if "low_problems" in run.__code__.co_names)
    assert run() == []


def test_the_list_holds_all_three_kinds_in_one_screen(tree, monkeypatch, capsys):
    tree.round(337, SHORT)
    tree.round(338, CUT, STALL)
    tree.row(3841, "Medium")
    ledger, parked = tree.audits / "ledger.md", tree.audits / "parked.md"
    ledger.write_text("- r174 · open · coverage · `bga/cli.py` · a drift · `grep x`\n", encoding="utf-8")
    parked.write_text("| idea | why not now |\n|---|---|\n| count sheep | no sheep |\n", encoding="utf-8")
    monkeypatch.setattr(lows, "SOURCES", lows.Sources(tree.audits, tree.scenarios, ledger, parked))
    assert lows.main([]) == 0
    _head, *shown, last = capsys.readouterr().out.splitlines()
    assert [one.split()[:3] for one in shown[:-1]] == [["pool", "wrong-figure", "2"]]
    assert shown[-1] == "seen once, no row: pool hangs, report ours"
    assert "r337-338" in shown[0] and "UX-3841(M)" in shown[0]
    assert last == "4 Lows in 3 groups; 1 ideas in parked.md"
    assert lows.main(["--group", "pool", "wrong-figure"]) == 0
    assert tree.key("torn") in capsys.readouterr().out


def test_the_real_list_is_one_screen_of_groups():
    shown = lows.render().splitlines()
    assert len(shown) <= 60 and max(map(len, shown)) <= lows.WIDTH


def test_a_captures_mixed_files_are_one_group():
    """`UX-3752`'s lines, from rounds 260, 272 and 299 and under four classes."""
    found = [low for low in lows.lines() if (low.part, low.effect) == ("tracer", "mixed-files")]
    assert {260, 272, 299} <= {low.round for low in found}
    assert len({low.fault_class for low in found}) >= 4


def test_the_brief_names_the_form_every_class_and_every_effect():
    brief = " ".join((REPO / ".claude/agents/breaker.md").read_text(encoding="utf-8").split())
    assert "## Breaker Lows" in brief and "- low · `path` · <class> · <effect>" in brief
    assert all(f"`{name}`" in brief for name in (*lows.CLASSES, *lows.EFFECTS))
