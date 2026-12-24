"""UX-3416: the `compare` step promises a noise band only where it passes one, and an unchanged project is said to be one."""

import json
import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, HOST_B, _run
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import BASE, _pair
from test_the_advised_comparison_is_one_the_store_makes import COLD, INCREMENTAL, _last_run, _steps, _store

from bga.cli import main

SAID = "every timed element kept its cache key, so it is the machine or a setting, not the project"


@pytest.fixture(autouse=True)
def _graph_holds_every_element(monkeypatch):
    monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", list(BASE))


def _advised(project):
    return _steps(_last_run(project))["compare-with-the-run-before"]


def _edit(project, index, change):
    """Rewrite the run context of the `index`th snapshot."""
    path = sorted((project / ".bga" / "runs").iterdir())[index] / "run" / "run-context.json"
    context = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(change(context)), encoding="utf-8")


@pytest.mark.parametrize("runs", [2, 3, 4])
def test_a_store_without_a_band_names_the_fixed_one_percent(tmp_path, monkeypatch, capsys, runs):
    """Four runs hold two members besides the newest two."""
    project = _store(tmp_path, *[INCREMENTAL] * runs)
    step = _advised(project)
    assert step["argv"] == ["bga", "compare", "@prev", "@last"]
    assert "judged on a fixed 1%" in step["reason"] and "noise of" not in step["reason"]
    monkeypatch.chdir(project)
    assert main(step["argv"][1:]) == 0
    assert "noise band from baseline" not in capsys.readouterr().out


@pytest.mark.parametrize("runs", [5, 6])
def test_a_store_with_a_band_passes_it_and_the_command_draws_it(tmp_path, monkeypatch, capsys, runs):
    project = _store(tmp_path, *[INCREMENTAL] * runs)
    step = _advised(project)
    assert step["argv"] == ["bga", "compare", "@prev", "@last", "--band-from-class"]
    assert "judged against the noise of this store's earlier runs" in step["reason"]
    assert "1%" not in step["reason"]
    monkeypatch.chdir(project)
    assert main(step["argv"][1:]) == 0
    assert f"noise band from baseline {runs - 2} runs" in capsys.readouterr().out


@pytest.mark.parametrize("runs", [5, 6])
def test_the_band_still_holds_after_the_capture_the_step_waits_for(tmp_path, monkeypatch, runs):
    project = _store(tmp_path, *[INCREMENTAL] * runs)
    argv = _advised(project)["argv"]
    shutil.copytree(_last_run(project).parent, project / ".bga" / "runs" / "20261001T000000Z")
    monkeypatch.chdir(project)
    assert main(argv[1:]) == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda context: context | {"build_class": {"type": "asan"}},
        lambda context: context | {"host_manifest": HOST_B},
    ],
    ids=["another-class", "another-host"],
)
def test_runs_the_band_would_not_select_do_not_count(tmp_path, change):
    project = _store(tmp_path, *[INCREMENTAL] * 6)
    _edit(project, -1, lambda context: context | {"host_manifest": HOST_A})
    for index in (0, 1):
        _edit(project, index, change)
    assert _advised(project)["argv"] == ["bga", "compare", "@prev", "@last"]


@pytest.mark.parametrize("spoil", ["mode", "incomplete"])
def test_a_member_the_band_cannot_take_withholds_it(tmp_path, spoil):
    project = _store(tmp_path, *[INCREMENTAL] * 6)
    if spoil == "mode":
        shutil.copy(COLD / "run-context.json", sorted((project / ".bga" / "runs").iterdir())[1] / "run")
    else:
        _edit(project, 1, lambda context: context | {"build_outcome": {"interrupted": True}})
    step = _advised(project)
    assert step["argv"] == ["bga", "compare", "@prev", "@last"], step
    assert "fixed 1%" in step["reason"]


def _scaled(factor, **overrides):
    return {uid: round(dur * overrides.get(uid[:-4], factor)) for uid, dur in BASE.items()}


def _text(capsys, *args):
    assert main(["compare", *args]) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize(
    ("candidate", "verdict"),
    [
        (_scaled(1.05), "regressed"),
        (_scaled(0.95), "improved"),
        # One element moved, so the slowest share no shift at all.
        (_scaled(1.0, e11=1.4), "regressed"),
        (_scaled(1.0, e11=0.6), "improved"),
    ],
    ids=["all-slower", "all-faster", "one-slower", "one-faster"],
)
def test_two_builds_of_one_project_say_the_project_did_not_change(tmp_path, capsys, candidate, verdict):
    pair = _pair(tmp_path, candidate, kept=list(BASE))
    doc = json.loads(_text(capsys, *pair, "--format", "json"))
    assert (doc["verdict_kind"], doc["shift_discount"]["withheld"]) == (verdict, "nothing-rekeyed")
    for flags in ([], ["--format", "ci-comment"]):
        lines = _text(capsys, *pair, *flags).splitlines()
        head = next(i for i, line in enumerate(lines) if line.startswith(("Verdict:", "**")))
        said = next(i for i, line in enumerate(lines) if SAID in line)
        assert head < said <= head + 6, lines[head : said + 1]


@pytest.mark.parametrize(
    "options",
    [{"kept": list(BASE)[1:]}, {"kept": list(BASE), "settings": ((2, 3), (4, 4))}],
    ids=["one-rekeyed", "settings-moved"],
)
def test_a_project_that_may_have_changed_is_not_said_to_be_unchanged(tmp_path, capsys, options):
    assert SAID not in _text(capsys, *_pair(tmp_path, _scaled(1.0, e11=1.4), **options))


def test_an_unchanged_project_is_not_also_said_to_be_reached_by_a_change(tmp_path, capsys):
    text = _text(capsys, *_pair(tmp_path, _scaled(1.05), kept=list(BASE)))
    line = next(line for line in text.splitlines() if SAID in line)
    assert "the slowest elements share a +5.0% shift" in line and "a change that reaches them all" not in text, line


@pytest.mark.parametrize(
    ("kept", "offered"), [(list(BASE), False), (list(BASE)[1:], True)], ids=["nothing-rekeyed", "one-rekeyed"]
)
def test_next_sends_nobody_to_blast_where_nothing_was_rekeyed(tmp_path, capsys, kept, offered):
    """A tiny element is under the timed floor and still counts: its key moved."""
    pair = _pair(tmp_path, _scaled(1.0, e11=1.4), kept=kept)
    assert ("bga blast e11.bst" in _text(capsys, *pair)) is offered


def test_a_rekeyed_element_too_short_to_time_still_counts(tmp_path, capsys):
    pair = _pair(tmp_path, _scaled(1.0, e11=1.4), kept=[uid for uid in BASE if uid != "tiny0.bst"])
    assert "bga blast e11.bst" in _text(capsys, *pair)


def test_an_added_element_is_a_change_though_every_common_key_held(tmp_path, capsys):
    base, cand = _pair(tmp_path, _scaled(1.05, e11=1.4), kept=list(BASE))
    (tmp_path / "plus").mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", [*BASE, "new.bst"])
        more = _run(tmp_path / "plus", "cand", _scaled(1.05, e11=1.4) | {"new.bst": 9_000_000}, HOST_A)
    shutil.copy(pathlib.Path(cand) / "run-context.json", more)
    path = pathlib.Path(more) / "graph.json"
    graph = json.loads(path.read_text())
    keys = {e["uid"]: e["cache_key"] for e in json.loads((pathlib.Path(cand) / "graph.json").read_text())["elements"]}
    for element in graph["elements"]:
        element["cache_key"] = keys.get(element["uid"], "new")
    path.write_text(json.dumps(graph))
    text = _text(capsys, base, more)
    assert "Verdict: REGRESSED" in text and SAID not in text, text
    # The share line, with every common key held, says what was added rather than that nothing changed.
    assert "not the project" not in text and "one run built elements that the other did not" in text, text
    assert "bga blast" in text, text
