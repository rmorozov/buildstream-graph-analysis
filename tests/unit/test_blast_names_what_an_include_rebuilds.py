"""UX-2845: an include, `project.conf`, a typo and an unread file each get their own answer, on the command line and on
the served page, and none is told it rebuilds nothing."""

import json
import pathlib
import shutil
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_one_click_from_investigation import _node, needs_node

from bga import sources
from bga.blast import format_blast_text
from tools.bga_view import blast_answer

VIEWS = pathlib.Path(__file__).resolve().parents[2] / "bga/viewer/views.js"
ELEMENTS = {"kernel.bst": "manual", "tool.bst": "manual", "app.bst": "manual"}


@pytest.fixture
def run(tmp_path):
    """`kernel.bst` and `tool.bst` read `include/linux.yml`; `app.bst` depends on the first and is in no other file."""
    project = tmp_path / "project"
    files = {
        "project.conf": "name: small\nmin-version: 2.0\nelement-path: elements\n",
        "elements/include/linux.yml": "variables:\n  version: '6.1'\n",
        "elements/include/old.yml": "variables:\n  version: '5'\n",
        "elements/kernel.bst": "kind: manual\n(@): elements/include/linux.yml\n",
        "elements/tool.bst": "kind: manual\n(@): elements/include/linux.yml\n",
        "elements/app.bst": "kind: manual\nbuild-depends:\n- kernel.bst\n",
        "elements/later.bst": "kind: manual\n(@): elements/include/old.yml\n",
        "NOTES.md": "notes\n",
    }
    for name, text in files.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    run_dir = project / ".bga" / "runs" / "20261223T000000Z" / "run"
    run_dir.mkdir(parents=True)
    graph = {
        "elements": [{"uid": uid, "element_kind": kind} for uid, kind in ELEMENTS.items()],
        "dependencies": [{"predecessor": "kernel.bst", "successor": "app.bst", "dependency_type": "build"}],
    }
    (run_dir / "graph.json").write_text(json.dumps(graph))
    (run_dir / "trace.json").write_text(json.dumps({"spans": [], "phases": []}))
    (run_dir / "run-context.json").write_text(json.dumps({"wall_clock": {"start_us": 0, "end_us": 1}}))
    (run_dir / "sources.json").write_text(json.dumps(sources.build_inventory({uid: [] for uid in ELEMENTS})))
    return run_dir


#: Each target and the words its own answer holds.
MISSES = {
    "project.conf": "can re-key every element",
    "nosuch/typo.yml": "nosuch/typo.yml was not found",
    "elements/nosuch.bst": "elements/nosuch.bst was not found",
    "nosuch.bst": "No element of that name is in this graph",
    "NOTES.md": "No element file reads NOTES.md",
    "elements/include/old.yml": "1 element of the project read elements/include/old.yml",
}


@pytest.mark.parametrize("there", [True, False])
@pytest.mark.parametrize("shape", ["../{}", "elements/../../{}"])
def test_a_path_out_of_the_project_is_not_looked_at(run, there, shape, monkeypatch):
    """The page's reader names the target, so the answer must not tell whether a file outside exists."""
    monkeypatch.chdir(run.parents[3])
    if there:
        (run.parents[4] / "secret.yml").write_text("x\n")
    target = shape.format("secret.yml")
    assert blast_answer(str(run), target)["miss"] == f"{target} is outside the project, and no source here stages it."


def _on_the_page(answer):
    script = (
        "(await import(process.env.BGA_DOM_SHIM)).installDocument();"
        f"const {{ renderBlastAnswer }} = await import({json.dumps(VIEWS.as_uri())});"
        f"console.log(JSON.stringify(renderBlastAnswer({json.dumps(answer)}).textContent));"
    )
    return _node(script)


def test_an_include_answers_with_the_elements_that_read_it(run):
    answer = blast_answer(str(run), "elements/include/linux.yml")
    assert answer["direct_elements"] == ["kernel.bst", "tool.bst"]
    assert answer["blast_elements"] == ["app.bst", "kernel.bst", "tool.bst"]
    assert answer["resolved_as"] == "include" and answer["miss"] is None
    assert "Read by 2 elements: kernel.bst, tool.bst" in format_blast_text(answer)


@needs_node
@pytest.mark.parametrize("target", sorted(MISSES))
def test_each_miss_has_its_own_answer_in_both_places(run, target):
    answer = blast_answer(str(run), target)
    for text in (format_blast_text(answer), _on_the_page(answer)):
        assert MISSES[target] in text, text
        assert "rebuilds nothing" not in text and "Rebuilds0" not in text.replace(" ", ""), text


def test_without_the_project_the_run_says_it_cannot_tell(run, tmp_path):
    alone = tmp_path / "alone"
    shutil.copytree(run, alone)
    for target in ("elements/include/linux.yml", "project.conf"):
        text = format_blast_text(blast_answer(str(alone), target))
        assert "it cannot say" in text and f"echo {target} | bga churn --diff -" in text, text


CONDITIONAL = """name: small
min-version: 2.0
element-path: elements
options:
  feature: {type: bool, default: false, description: d}
  target: {type: arch, values: [x86_64, aarch64, riscv64], description: d}
"""
UNRECORDED = "The run does not record every option of the build"


def _optional(run, tokens):
    """`kernel.bst` reads the include only without `feature`; the graph records `tokens`, or nothing for `None`."""
    project = run.parents[3]
    (project / "project.conf").write_text(CONDITIONAL)
    (project / "elements/kernel.bst").write_text(
        "kind: manual\n(?):\n- not feature:\n    (@): elements/include/linux.yml\n"
    )
    if tokens is not None:
        graph = json.loads((run / "graph.json").read_text())
        graph["cache_fingerprint"] = {"bst_global_options": tokens}
        (run / "graph.json").write_text(json.dumps(graph))
    return blast_answer(str(run), "elements/include/linux.yml")


@needs_node
@pytest.mark.parametrize(
    ("tokens", "readers", "said", "whole"),
    [
        (None, ["kernel.bst", "tool.bst"], "project.conf's default feature=False", False),
        ([], ["kernel.bst", "tool.bst"], "project.conf's default feature=False", False),
        (["-o", "feature", "true"], ["tool.bst"], "the build's own feature=True", False),
        (
            ["--option", "feature", "true", "-o", "target", "riscv64"],
            ["tool.bst"],
            "feature=True, target=riscv64",
            True,
        ),
        (["-o", "target", "riscv64"], ["kernel.bst", "tool.bst"], "project.conf's default feature=False", True),
        (["-c", "u.conf", "-o", "target", "riscv64"], ["kernel.bst", "tool.bst"], "own target=riscv64", False),
    ],
)
def test_an_include_is_read_under_the_builds_options_or_says_whose(run, tokens, readers, said, whole):
    answer = _optional(run, tokens)
    assert answer["direct_elements"] == readers
    for text in (format_blast_text(answer), _on_the_page(answer)):
        assert said in text and (UNRECORDED in text) is not whole, text


def test_an_include_that_only_another_option_reads_is_no_unqualified_zero(run):
    (run.parents[3] / "elements/tool.bst").write_text("kind: manual\n")
    answer = _optional(run, ["-o", "feature", "true"])
    assert "No element file that could be read uses" in answer["miss"] and "re-keys no element" not in answer["miss"]
    assert "own feature=True" in format_blast_text(answer)


@needs_node
@pytest.mark.parametrize("options", ["", CONDITIONAL.split("element-path: elements\n")[1]], ids=["none", "declared"])
@pytest.mark.parametrize("target", ["elements/include/i35.yml", "elements/include/linux.yml"])
def test_a_file_that_could_not_be_read_leaves_no_whole_answer(run, target, options):
    """`later.bst` leads 36 includes deep, past what is read: a zero is no zero, and a match can lack a reader."""
    project = run.parents[3]
    (project / "project.conf").write_text((project / "project.conf").read_text() + options)
    for i in range(36):
        text = f"(@): elements/include/i{i + 1}.yml\n" if i < 35 else "variables: {}\n"
        (project / f"elements/include/i{i}.yml").write_text(text)
    (project / "elements/later.bst").write_text("kind: manual\n(@): elements/include/i0.yml\n")
    answer = blast_answer(str(run), target)
    for text in (format_blast_text(answer), _on_the_page(answer)):
        assert "Not every file could be read" in text and "over 32 deep" in text, text
        assert "re-keys no element" not in text, text


def test_an_option_the_project_no_longer_declares_is_a_refusal(run):
    assert "declares no such option" in _optional(run, ["-o", "gone", "true"])["miss"]


def test_a_project_without_options_says_nothing_of_them(run):
    assert blast_answer(str(run), "elements/include/linux.yml")["read_under"] is None
