"""UX-3734: `bga analyze --reader` prints what one reader is served, and the short JSON lists the readers."""

import json
import pathlib

import pytest

from bga.cli import main
from bga.findings import READERS

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = str(REPO / "tests/fixtures/macro_micro/run")


@pytest.fixture(scope="module")
def document(tmp_path_factory):
    path = tmp_path_factory.mktemp("whole") / "a.json"
    assert main(["analyze", RUN, "--format", "json", "--output", str(path)]) == 0
    return json.loads(path.read_text())


@pytest.mark.parametrize("reader", [uid for uid, *_ in READERS])
def test_it_prints_that_readers_findings_and_counts_the_rest(document, capsys, reader):
    assert main(["analyze", RUN, "--reader", reader]) == 0
    said = capsys.readouterr().out
    titles = {f["id"]: f["title"] for f in document["findings"]}
    served = {row["id"]: row for row in document["readers"]}.get(reader)
    mine = served["findings"] if served else []
    rows = [row.strip() for row in said.splitlines()]
    shown = [name for name in titles if titles[name] in rows]
    assert set(shown) == set(mine), (reader, set(shown) ^ set(mine))
    if mine:
        assert min(mine, key=lambda name: said.index(titles[name])) == served["leads_with"]
    else:
        assert "No finding of this run is for this reader. It has some for: " in said
    left = len(document["findings"]) - len(mine)
    assert f"Left out: {left} finding" in said
    assert "Confidence:" in said and "Certified Floors:" not in said


def test_the_builders_line_goes_to_who_owns_the_machines(capsys):
    said = {}
    for reader in ("capacity-operator", "graph-owner"):
        assert main(["analyze", RUN, "--reader", reader]) == 0
        said[reader] = "Pool size:" in capsys.readouterr().out
    assert said == {"capacity-operator": True, "graph-owner": False}


@pytest.mark.parametrize("form", ["json", "json-brief", "csv"])
def test_a_document_is_never_cut_to_one_reader(capsys, form):
    assert main(["analyze", RUN, "--reader", "graph-owner", "--format", form]) == 2
    assert "--reader restricts the text report" in capsys.readouterr().err


def test_the_short_json_lists_the_readers(document, capsys):
    assert main(["analyze", RUN, "--format", "json-brief"]) == 0
    assert json.loads(capsys.readouterr().out)["readers"] == document["readers"]


def test_the_published_lead_comes_first_whatever_the_order(monkeypatch, capsys):
    from bga.report import text

    whole = text.reader_index

    def last_leads(*args):
        return [{**row, "leads_with": row["findings"][-1]} for row in whole(*args)]

    assert main(["analyze", RUN, "--reader", "graph-owner"]) == 0
    first = capsys.readouterr().out.splitlines()
    monkeypatch.setattr(text, "reader_index", last_leads)
    assert main(["analyze", RUN, "--reader", "graph-owner"]) == 0
    led = capsys.readouterr().out.splitlines()
    at = next(i for i, row in enumerate(first) if row.startswith("What does the shape")) + 2
    assert led[at] != first[at] and led[at] in first


def test_the_header_and_the_rates_are_kept(capsys, monkeypatch):
    monkeypatch.setenv("BGA_RATE", "90 USD/machine-hour")
    assert main(["analyze", RUN]) == 0
    whole = capsys.readouterr().out
    head = whole[: whole.index("Certified Floors:")].splitlines()
    head = head[: next(i for i, row in enumerate(head) if row.startswith("Total Duration")) + 1]
    for reader, priced in (("local-optimizer", True), ("graph-owner", False)):
        assert main(["analyze", RUN, "--reader", reader]) == 0
        said = capsys.readouterr().out
        assert said.splitlines()[: len(head)] == head
        assert ("In Your Units:" in said) == priced


@pytest.mark.parametrize("option", ["--explain", "--diagnostics", "--full-path", "--full-sources"])
def test_an_option_it_would_ignore_is_refused(capsys, option):
    assert main(["analyze", RUN, "--reader", "graph-owner", option]) == 2
    assert "that --reader leaves out" in capsys.readouterr().err
