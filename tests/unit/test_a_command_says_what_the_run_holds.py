"""UX-3776: an answer reads the run's own fields before it calls one missing, and a refusal names what was wrong."""

import pathlib
import re
import subprocess

import pytest

from bga import blast, recc_findings, schemas
from bga.analyzer import BuildEfficiencyAnalyzer
from bga.cli import main
from bga.ingest.models import RunContext
from bga.whatif import nearest
from tools import bga_doctor, bga_view, bst_native_build_tracer
from tools.native_trace import recc_cost

RUN = "tests/fixtures/macro_micro/run"


def _note(**fields):
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.run_context = RunContext(resource_capacities={"PROCESS": 4}, **fields)
    analyzer._check_process_oversubscription()
    return analyzer._build_capacity_model_note()


def test_the_capacity_note_says_what_the_run_contexts_own_values_are():
    said = _note(max_jobs=3, cpu_accounting={"effective_cpus": 6.0})
    assert "the 3 that the run context holds is the builder count" in said
    assert "the build was given 6 of the host's CPUs" in said
    assert "builder count" not in _note() and "was given" not in _note()


@pytest.mark.parametrize("form", ["text", "json"])
def test_whatif_with_nothing_chosen_exits_as_the_refusal_it_prints(form, capsys):
    assert main(["whatif", RUN, "--format", form]) == 2
    assert "efus" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv", [["--element", "cor.bst"], ["--split", "cor.bst"], ["--drop-edge", "cor.bst", "app.bst"]]
)
def test_whatif_names_the_nearest_element(argv, capsys):
    assert main(["whatif", RUN, *argv]) == 2
    said = capsys.readouterr()
    assert re.search(r"Nearest to cor\.bst: core\.bst", said.out + said.err), said


@pytest.mark.parametrize(
    "name, tried", [("core.bts", "Tried as a url, an element"), ("cor.bst", "Tried as an element")]
)
def test_blast_names_the_nearest_element_and_claims_no_reading_that_found_nothing(name, tried, capsys):
    main(["blast", name, RUN])
    said = capsys.readouterr().out
    assert "Did you mean core.bst?" in said and tried in said and "Resolved as" not in said


def test_the_nearest_names_skip_the_junction_the_directory_and_the_suffix():
    known = ["sub.bst:base/glibc.bst", "apps/editor.bst", "x.bst"]
    assert nearest("glbc.bst", known) == ["sub.bst:base/glibc.bst"]
    assert nearest("zzz.bst", known) == []  # `.bst` alone makes nothing near


def test_the_directory_does_not_count_and_three_names_are_the_most():
    known = [f"components/deep/way/lib{x}.bst" for x in "abcd"] + ["other.bst"]
    assert nearest("lib.bst", known) == [f"components/deep/way/lib{x}.bst" for x in "abc"]


@pytest.mark.parametrize(
    "miss, named",
    [
        (f"x {blast.NOT_FOUND}", True),
        (f"{blast._NO_ELEMENT} y", True),
        (f"{blast._UNREADABLE}z)", True),
        (f"x, {blast._CANNOT_SAY} y", True),
        ("no element here stages it", False),
        (None, False),
    ],
)
def test_the_nearest_names_come_only_where_nothing_was_found(miss, named):
    assert blast._meant("cor.bst", {"core.bst"}, miss) == (["core.bst"] if named else [])


def test_the_perfetto_refusal_names_the_file_that_is_not_there(capsys):
    assert bga_view.main([RUN, "--perfetto", "--no-browser"]) == 7
    said = capsys.readouterr().err
    assert "no build.log beside it" in said and "Plane 2" not in said


def test_every_reason_a_recc_block_carries_has_words():
    sent = {"udp": {"recc_metrics": "udp"}, "stderr": {"recc_metrics": "stderr"}, "off": {"recc_metrics": "off"}}
    sent |= {"missing": {"recc_metrics": "redirect", "recc_nonce": "n"}, "not-collected": {}}
    for reason, row in sent.items():
        assert recc_cost._null_reason([row]) == reason and recc_findings._RECC_NO_METRICS[reason], reason
    source = pathlib.Path(recc_cost.__file__).read_text(encoding="utf-8")
    written = set(re.findall(r'reason = None, "([a-z-]+)"|return "([a-z-]+)" if|else "([a-z-]+)"\n', source))
    named = {word for words in written for word in words if word}
    assert {"partial", "udp", "stderr", "off", "not-collected"} <= named <= set(recc_findings._RECC_NO_METRICS), named


def test_the_doctor_names_a_sandbox_that_runs_bazel_too(tmp_path, monkeypatch):
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
    (tmp_path / "elements").mkdir()
    (tmp_path / "elements/a.bst").write_text("kind: manual\n")
    monkeypatch.setattr(
        bst_native_build_tracer, "census_project", lambda *_: {"elements_at_risk": ["a.bst"], "per_element": {}}
    )
    [found] = [row for row in bga_doctor.check_staged_sources(str(tmp_path)) if row["id"] == "static-blind-spot"]
    assert "the census says the hook is blind for and for a sandbox that runs bazel" in found["remedy"]


def _columns(node):
    """Every declared table column under `node`."""
    if isinstance(node, dict):
        if isinstance(node.get("key"), str) and "quantity" in node:
            yield node
        node = list(node.values())
    for value in node if isinstance(node, list) else ():
        yield from _columns(value)


def test_a_load_cores_and_core_seconds_are_not_drawn_as_a_multiple():
    """UX-2942: a `ratio` prints as `44.00\u00d7`; a `count` keeps two decimals."""
    asked = {"load1", "busy_cores", "lost_core_seconds"}
    held = [column for name in schemas.names() for column in _columns(schemas.schema(name)) if column["key"] in asked]
    assert {column["key"] for column in held} == asked and {column["quantity"] for column in held} == {"count"}
    script = "import {quantity} from './tests/viewer.mjs'; console.log(quantity(44.126, 'count'))"
    run = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    assert run.stdout.strip() == "44.13"
