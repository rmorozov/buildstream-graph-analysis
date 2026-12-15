"""UX-2188: a top-level element whose name a junction also ships says so,
in `blast` and `whatif`, and answers for the name typed."""

import json
import shutil

import pytest

from bga import blast, whatif
from bga.ingest.loader import load_graph

FIXTURE = "tests/fixtures/synthetic_multi_subproject"
NAMESAKE = "core-utils.bst:libcore.bst"


@pytest.fixture
def run(tmp_path):
    """The fixture run plus a top-level `libcore.bst`, which `core-utils.bst:libcore.bst` also ends."""
    shutil.copytree(FIXTURE, tmp_path / "run", ignore=shutil.ignore_patterns("project", "*.py"))
    path = tmp_path / "run" / "graph.json"
    graph = json.loads(path.read_text())
    graph["elements"].append({"uid": "libcore.bst", "cache_key": "0" * 16})
    path.write_text(json.dumps(graph))
    return tmp_path / "run"


def test_blast_names_the_namesake_and_answers_for_the_name_typed(run):
    answer = blast.blast(str(run), "libcore.bst", measure=False)

    assert answer["namesakes"] == [NAMESAKE]
    assert answer["element_exists"] is True
    assert f"junctions ship the same name too: {NAMESAKE}" in blast.format_blast_text(answer)


def test_blast_says_nothing_for_a_name_nothing_else_ends(run):
    answer = blast.blast(str(run), "app.bst", measure=False)

    assert answer["namesakes"] == []
    assert "junctions ship" not in blast.format_blast_text(answer)


def test_a_qualified_name_has_no_namesake_line(run):
    assert blast.blast(str(run), NAMESAKE, measure=False)["namesakes"] == []


def test_whatif_names_the_namesake_beside_its_projection(run):
    graph = load_graph(run / "graph.json")
    uids = [element.uid for element in graph.elements]
    result = type(
        "R", (), {"run_id": "r", "total_duration_us": 1, "signals": {"element_durations": dict.fromkeys(uids, 1)}}
    )()

    document = whatif.project(result, graph, ["libcore.bst", "app.bst"])

    assert document["namesakes"] == {"libcore.bst": [NAMESAKE]}
    assert any(f"junctions ship the same name too: {NAMESAKE}" in line for line in whatif.render(document))
