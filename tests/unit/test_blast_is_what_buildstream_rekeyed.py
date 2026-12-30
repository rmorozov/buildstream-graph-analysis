"""UX-2282: what `bga blast` counts for a changed element is what BuildStream re-keyed, on 73 real commits.

`tests/fixtures/blast_on_real_reviews.json` holds two freedesktop-sdk graphs, the elements each commit's files feed, and the
elements whose key BuildStream itself moved (`docs/audits/data/round-358/blast_by_commit.py` wrote it from the builds).
"""

import json
import re
from pathlib import Path

import pytest

from bga.graph.edg import compute_rekeyed
from bga.ingest.models import DependencyEdge, Element, Graph

REPO = Path(__file__).resolve().parents[2]
HELD = json.loads((REPO / "tests/fixtures/blast_on_real_reviews.json").read_text())
NAMES = HELD["names"]
PAGE = (REPO / "docs/cases/what-a-change-rebuilds.md").read_text()

#: What the element graph cannot say of an edit: elements named too many, and elements missed. The page says why.
DIFFERS = {"a56f991a": (8, 0), "efeb09ef": (2, 0), "aa15c039": (0, 1)}


def _graph(held):
    edges = [
        DependencyEdge(NAMES[a], NAMES[b], "runtime" if only else "build", also_runtime=bool(too))
        for a, b, only, too in held["edges"]
    ]
    return Graph(elements=[Element(uid=NAMES[i]) for i in held["elements"]], dependencies=edges)


@pytest.fixture(scope="module")
def rekeys():
    return [compute_rekeyed(_graph(held)) for held in HELD["graphs"]]


def _named(row, rekeys):
    direct = {NAMES[i] for i in row["direct"]}
    return direct.union(*(rekeys[row["graph"]].get(uid) or () for uid in direct))


def test_every_commit_rebuilds_the_set_that_was_named(rekeys):
    differs = {}
    for row in HELD["reviews"]:
        named, moved = _named(row, rekeys), {NAMES[i] for i in row["rekeyed"]}
        if named != moved:
            differs[row["name"]] = (len(named - moved), len(moved - named))
    assert differs == DIFFERS
    assert len(HELD["reviews"]) == 73


def test_the_page_says_the_same_numbers(rekeys):
    rows = {row["name"]: row for row in HELD["reviews"]}
    # `ebf39077` changes project.conf, for which `bga blast` names no set
    wrong = len(DIFFERS) + 1
    assert f"the same in {len(rows) - wrong} of {len(rows)} commits" in PAGE
    shown = re.findall(r"^\| `fdsdk@(\w+)` \| .* \| (\d+) \| [\d.]+ min \|$", PAGE, re.M)
    assert len(shown) == 5
    for name, count in shown:
        assert len(_named(rows[name], rekeys)) == len(rows[name]["rekeyed"]) == int(count)
    for name in DIFFERS:
        said = re.search(rf"^\| `fdsdk@{name}` \| .* \| (\d+) \| (\d+) \|", PAGE, re.M)
        assert (int(said[1]), int(said[2])) == (len(_named(rows[name], rekeys)), len(rows[name]["rekeyed"]))
