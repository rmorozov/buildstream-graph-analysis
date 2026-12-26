"""UX-3416: the `compare` step says only what `compare` does, and an unchanged project is said to be one."""

import json
import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import HOST_A, _run
from test_a_shift_is_the_machines_where_same_key_elements_prove_it import BASE, _pair
from test_the_advised_comparison_is_one_the_store_makes import INCREMENTAL, _last_run, _steps, _store

from bga.cli import main

SAID = "every timed element kept its cache key, so it is the machine or a setting, not the project"


@pytest.fixture(autouse=True)
def _graph_holds_every_element(monkeypatch):
    monkeypatch.setattr("test_a_cross_host_verdict_reads_against_the_median_ratio.UIDS", list(BASE))


@pytest.mark.parametrize("runs", [2, 5])
def test_the_step_says_what_compare_reads_and_draws_no_band_from_the_store(tmp_path, monkeypatch, capsys, runs):
    """Five runs are enough for a band: the store's earlier runs are other versions of the project, not its noise."""
    project = _store(tmp_path, *[INCREMENTAL] * runs)
    step = _steps(_last_run(project))["compare-with-the-run-before"]
    assert step["argv"] == ["bga", "compare", "@prev", "@last"]
    assert "read against the elements that did not change where they can say, else a fixed 1%" in step["reason"]
    assert "Three or more runs of one unchanged build, passed as --baseline-run, measure the noise" in step["reason"]
    monkeypatch.chdir(project)
    assert main(step["argv"][1:]) == 0
    assert "noise band from baseline" not in capsys.readouterr().out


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
    ("kept", "offered"),
    [(list(BASE), False), ([uid for uid in BASE if uid != "e11.bst"], True)],
    ids=["nothing-rekeyed", "one-rekeyed"],
)
def test_next_sends_nobody_to_blast_where_nothing_was_rekeyed(tmp_path, capsys, kept, offered):
    pair = _pair(tmp_path, _scaled(1.0, e11=1.4), kept=kept)
    assert ("bga blast e11.bst" in _text(capsys, *pair)) is offered


@pytest.mark.parametrize("candidate", [_scaled(1.05), _scaled(1.0, e11=1.4)], ids=["all-slower", "one-slower"])
def test_a_rekeyed_element_too_short_to_time_still_counts(tmp_path, capsys, candidate):
    """tiny0 is under the 1 s floor, so the control group holds every timed element; its key moved."""
    pair = _pair(tmp_path, candidate, kept=[uid for uid in BASE if uid != "tiny0.bst"])
    doc = json.loads(_text(capsys, *pair, "--format", "json"))
    assert (doc["verdict_kind"], doc["shift_discount"]["withheld"]) == ("regressed", "nothing-rekeyed")
    text = _text(capsys, *pair)
    assert "not the project" not in text, text
    assert ("an element was re-keyed, added or removed" in text) is (candidate == _scaled(1.05)), text
    # UX-3777: with all of them x1.05 none grew beyond the ratio, so there is none to open up.
    assert ("bga blast e11.bst" in text) is (candidate != _scaled(1.05)), text


@pytest.mark.parametrize("sides", ["both", "candidate"])
def test_an_element_with_no_task_still_counts(tmp_path, capsys, sides):
    """One pulled from the cache runs nothing: re-keyed, or in one graph only, it is a change of the project."""
    pair = _pair(tmp_path, _scaled(1.05, e11=1.4), kept=list(BASE))
    for run in pair if sides == "both" else pair[1:]:
        path = pathlib.Path(run) / "graph.json"
        graph = json.loads(path.read_text())
        graph["elements"].append(dict(graph["elements"][0], uid="cached.bst", cache_key=pathlib.Path(run).name))
        path.write_text(json.dumps(graph))
    text = _text(capsys, *pair)
    assert "not the project" not in text and "an element was re-keyed, added or removed" in text, text
    assert "bga blast" in text, text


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
    assert "not the project" not in text and "an element was re-keyed, added or removed" in text, text
    assert "bga blast" in text, text
