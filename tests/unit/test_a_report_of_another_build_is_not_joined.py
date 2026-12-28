"""UX-1999: a Plane 2 report that shares no element with the run is named and not used."""

import json
import shutil
from pathlib import Path

import pytest

from bga import cli, plane2

INCREMENTAL = Path("tests/fixtures/same_build_twice_incremental/run").resolve()
NESTED = Path("tests/fixtures/nested_junctions/run").resolve()
MACRO = Path("tests/fixtures/macro_micro").resolve()
OTHERS = MACRO / "plane2.json"


def _said(capsys, *argv):
    code = cli.main([str(word) for word in argv])
    said = capsys.readouterr()
    return code, said.out, said.err


def test_correlate_joins_none_and_says_so(capsys):
    code, out, err = _said(capsys, "correlate", INCREMENTAL, OTHERS, "--format", "json")
    document = json.loads(out)
    assert code == 0 and f"{OTHERS} joins nothing. {plane2.OTHER_BUILD}" in err
    assert (document["coverage"]["joined_elements"], document["coverage"]["plane2_elements"]) == (0, 9)
    assert document["attribution_unreliable"].startswith(plane2.OTHER_BUILD)
    assert document["actionable"] == []
    text = _said(capsys, "correlate", INCREMENTAL, OTHERS)[1]
    assert "NO USABLE JOIN: the report is not this run's." in text and "Joined" not in text


def test_its_memory_is_not_this_builds(capsys, tmp_path):
    """The macro pair reads an envelope; the same report under other names reads none."""
    (tmp_path / "plane2.json").write_text(OTHERS.read_text().replace(".bst", "-x.bst"))
    read = [
        _said(capsys, "correlate", MACRO / "run", p, "--format", "json") for p in (OTHERS, tmp_path / "plane2.json")
    ]
    assert [bool(json.loads(out)["memory_envelope"]) for _code, out, _err in read] == [True, False]


def test_analyze_uses_none_of_it_and_prints_one_plane_2_state(capsys):
    code, out, err = _said(capsys, "analyze", INCREMENTAL, "--plane2", OTHERS)
    assert code == 0 and f"{OTHERS} is not used. {plane2.OTHER_BUILD}" in err
    assert plane2.OTHER_BUILD in out
    assert "Plane 2 measured this run" not in out and "not captured" not in out
    document = json.loads(_said(capsys, "analyze", INCREMENTAL, "--plane2", OTHERS, "--format", "json")[1])
    alone = json.loads(_said(capsys, "analyze", INCREMENTAL, "--format", "json")[1])
    assert document["plane2_absence"].startswith(plane2.OTHER_BUILD)
    assert document.pop("plane2_absence") != alone.pop("plane2_absence")
    assert document.keys() == alone.keys() and document["floors"] == alone["floors"]


def test_compares_memory_note_is_not_taken_from_it(capsys):
    given = ["--baseline-plane2", OTHERS, "--candidate-plane2", OTHERS]
    err = _said(capsys, "compare", INCREMENTAL.parents[1] / "same_build_twice_cold/run", INCREMENTAL, *given)[2]
    assert f"could not be used ({plane2.OTHER_BUILD}" in err


def test_a_report_that_shares_some_joins_those(capsys, tmp_path):
    """One of its nine renamed: eight are counted, and the ninth is named."""
    report = json.loads(OTHERS.read_text().replace("lib-f.bst", "other.bst"))
    (tmp_path / "plane2.json").write_text(json.dumps(report))
    _code, out, err = _said(capsys, "correlate", MACRO / "run", tmp_path / "plane2.json", "--format", "json")
    coverage = json.loads(out)["coverage"]
    assert (coverage["joined_elements"], coverage["undeclared_plane2_elements"]) == (8, ["other.bst"])
    assert plane2.OTHER_BUILD not in err


def test_a_whatif_does_not_price_with_it(capsys, tmp_path):
    shutil.copytree(MACRO / "run", tmp_path / "run")
    (tmp_path / "plane2.json").write_text(OTHERS.read_text().replace(".bst", "-x.bst"))
    split = _said(capsys, "whatif", tmp_path / "run", "--split", "core.bst")[1]
    assert f"Refused: {plane2.OTHER_BUILD}" in split
    asked = ["--drop-edge", "core.bst", "lib-a.bst", "--format", "json"]
    foreign = json.loads(_said(capsys, "whatif", tmp_path / "run", *asked)[1])
    assert foreign["edges"]["projected"].pop("moved_bound_refusal").startswith(plane2.OTHER_BUILD)
    (tmp_path / "plane2.json").unlink()
    assert foreign == json.loads(_said(capsys, "whatif", tmp_path / "run", *asked)[1])


def test_short_names_of_junctioned_elements_join_none_and_say_why(capsys, tmp_path):
    names = [element["uid"] for element in json.loads((NESTED / "graph.json").read_text())["elements"]]
    (tmp_path / "plane2.json").write_text(json.dumps({"by_element": {n.split(":")[-1]: 1 for n in names if ":" in n}}))
    _code, out, err = _said(capsys, "correlate", NESTED, tmp_path / "plane2.json", "--format", "json")
    assert json.loads(out)["coverage"]["joined_elements"] == 0
    assert "joins nothing. " + plane2.SHORT_NAMES in err


@pytest.mark.parametrize(
    ("report", "elements"),
    [
        ({"by_element": {}}, ["a.bst"]),
        ({}, ["a.bst"]),
        ({"by_element": {"a.bst": 1}}, ["sub.bst:a.bst"]),
        ({"by_element": {"sub.bst:a.bst": 1}}, ["a.bst"]),
        ({"by_element": {"b.bst": 1}}, []),
        ({"by_element": {"buildstream-build": 9}}, ["a.bst"]),
        ({"by_element": {"b.bst": 1}, "element_attribution": {"reliable": False}}, ["a.bst"]),
    ],
    ids=["nothing built", "no map", "short name", "full name", "no graph", "no element name", "unreliable names"],
)
def test_what_does_not_show_another_build_is_not_called_one(report, elements):
    assert plane2.other_build(report, elements) is None
