"""`UX-4662`: how much was rebuilt for nothing is what `bga cutoff` says. Its rows overlap, so a sum of them is not it."""

import json
import os
import subprocess
import threading
import urllib.error
import urllib.request

import pytest

from bga import other_builds
from bga.analyzer import BuildEfficiencyAnalyzer
from tests.unit.test_a_trial_is_bgas_own_answer import write_programs
from tests.unit.test_the_page_moves_between_runs import _project
from tests.viewer_source import VIEWER
from tools import bga_view as view

REPO = VIEWER.parents[1]
_ROW = """
const shim = await import(process.env.BGA_DOM_SHIM);
globalThis._makeNode ??= shim.makeNode;
shim.installDocument();
const { renderRebuilt } = await import("./tests/viewer.mjs");
const row = renderRebuilt(Promise.resolve(JSON.parse(process.env.DOC)));
const said = () => row.querySelector("[data-role=section-answer]").textContent;
const before = said();
await row.settled;
console.log(JSON.stringify({ before, answer: said(), body: row.textContent }));
"""


def _one(uid, saved_us, cause="dependency"):
    return {"element": uid, "verdict": "identical", "cause": cause, "saved_us": saved_us}


#: 50 s is under both rows: the total is 90 s and the rows add up to 140.
_CUTOFF = {
    "rekeyed": 5,
    "identical": 4,
    "unknown": 0,
    "saved_us": 90_000_000,
    "rekeyed_build_us": 100_000_000,
    "elements": [_one("a.bst", 90_000_000), _one("b.bst", 50_000_000), _one("ruby.bst", None, "own")],
}


def _said(document):
    env = {**os.environ, "BGA_DOM_SHIM": (REPO / "tests/dom_shim.mjs").as_uri(), "DOC": json.dumps(document)}
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _ROW], capture_output=True, text=True, cwd=REPO, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def test_the_answer_is_the_commands_total():
    got = _said({"cutoff": _CUTOFF, "refusals": [], "runs": []})
    assert got["before"] == "Comparing the two builds…"
    assert got["answer"] == "1.5 min of 1.7 min of building made what was already there."
    assert "5 elements got a new cache key. 4 came out exactly as before." in got["body"]
    assert "What changed itself: " in got["body"] and "ruby.bst" in got["body"]
    assert "2.3 min" not in got["body"], "the rows were added up"


@pytest.mark.parametrize(
    ("document", "said"),
    [
        (None, "These two builds could not be compared."),
        ({"cutoff": None, "refusals": [{"sentence": "Two machines."}]}, "Two machines."),
        ({"cutoff": _CUTOFF | {"rekeyed": 0}}, "Nothing: no element was built again because of a change."),
    ],
)
def test_no_total_is_said_and_never_guessed(document, said):
    assert _said(document)["answer"] == said


def _recorded(run):
    """The run with what its builds made written down, which is all that offers the answer."""
    context = json.loads((run / "run-context.json").read_text(encoding="utf-8"))
    context["artifact_outputs"] = {"elements": {"app.bst": {}}}
    (run / "run-context.json").write_text(json.dumps(context), encoding="utf-8")


def test_the_server_makes_it_when_it_is_asked_for_and_says_why_it_cannot(tmp_path, monkeypatch):
    run = _project(tmp_path, 2)
    assert "cutoff.json" not in view.later_payloads(str(run)), "neither build recorded what it made"
    _recorded(run)
    assert "cutoff.json" not in view.later_payloads(str(run)), "the earlier build recorded nothing"
    _recorded(run.parents[1] / "20260101T000000Z" / "run")
    asked = []

    def pair(baseline, candidate):
        asked.append((baseline, candidate))
        raise ValueError("not these two")

    monkeypatch.setattr(other_builds, "pair", pair)
    httpd, url = view.serve(str(run), port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        assert "cutoff" in json.load(urllib.request.urlopen(f"{url}run.json"))["payloads"]
        assert not asked, "it was worked out before anybody asked"
        with pytest.raises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(f"{url}cutoff.json")
        assert refused.value.code == 422 and "not these two" in refused.value.read().decode()
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert [os.path.basename(os.path.dirname(one)) for one in asked[0]] == ["20260101T000000Z", "20260102T000000Z"]


def test_a_saved_page_carries_it_and_not_a_refusal(tmp_path, monkeypatch):
    run = _project(tmp_path, 2)
    for stamp in ("20260101T000000Z", "20260102T000000Z"):
        _recorded(run.parents[1] / stamp / "run")
    monkeypatch.setattr(other_builds, "pair", lambda *_: {"cutoff": _CUTOFF, "refusals": [], "runs": []})
    view.export(str(run), str(tmp_path / "with.html"))
    assert 'id="bga-cutoff"' in (tmp_path / "with.html").read_text(encoding="utf-8")
    monkeypatch.setattr(other_builds, "pair", lambda *_: 1 / 0)
    view.export(str(run), str(tmp_path / "without.html"))
    assert 'id="bga-cutoff"' not in (tmp_path / "without.html").read_text(encoding="utf-8")


def test_what_a_saved_page_carries_beside_the_report_analyses_nothing_again(tmp_path, monkeypatch):
    """`UX-4673`: the report is one analysis and the comparison two; the recipes and the rebuilt read tasks and graph alone."""
    run = _project(tmp_path, 2)
    for stamp in ("20260101T000000Z", "20260102T000000Z"):
        _recorded(run.parents[1] / stamp / "run")
    built = json.loads((run / "trace.json").read_text(encoding="utf-8"))["spans"]
    write_programs(run, {span["task_key"].split("|")[0]: {"cc1": 30} for span in built})
    analysed, analyze = [], BuildEfficiencyAnalyzer.analyze
    monkeypatch.setattr(
        BuildEfficiencyAnalyzer, "analyze", lambda self, *a, **k: analysed.append(a) or analyze(self, *a, **k)
    )
    view.export(str(run), str(tmp_path / "page.html"))
    page = (tmp_path / "page.html").read_text(encoding="utf-8")
    assert all(f'id="bga-{name}' in page for name in ("report", "recipes", "cutoff"))
    assert len(analysed) == 3, analysed
