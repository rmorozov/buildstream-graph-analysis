"""`UX-4650`: each part of the page is one module, and no part reaches into another.

Two sessions can change two parts at once only while neither imports the other;
what they share stands in a module that is not a part.
"""

import json
import re
import shutil
import subprocess

import pytest

from tests.viewer_source import VIEWER

PARTS = sorted(VIEWER.glob("part_*.js"))
_IMPORT = re.compile(r'from "\./(\w+)\.js"')


def _text(path):
    return path.read_text(encoding="utf-8")


def _outline():
    return re.findall(r'^    id: "(\w+)"', _text(VIEWER / "outline.js"), re.M)


def test_the_parts_were_found():
    assert {"part_first", "part_time", "part_machine", "part_elements", "part_compare", "part_trust"} <= {
        path.stem for path in PARTS
    }
    assert len(_outline()) >= 6


@pytest.mark.parametrize("path", PARTS, ids=lambda path: path.stem)
def test_no_part_imports_another(path):
    named = _IMPORT.findall(_text(path))
    assert named, f"{path.name} imports nothing: the reader of imports stopped working"
    assert not [name for name in named if name.startswith("part_")], (
        "what two parts share belongs in a module that is not a part"
    )


def test_the_outline_and_the_boxes_know_no_part():
    """A box that imported a part would be a cycle: the parts import the boxes' neighbours."""
    for name in ("outline.js", "chapters.js", "nav.js"):
        assert not [one for one in _IMPORT.findall(_text(VIEWER / name)) if one.startswith("part_")], name


def test_every_question_but_the_first_has_its_answer_in_one_part():
    said = [
        one for path in PARTS for one in re.findall(r'^export const part\w+ = \{\n  id: "(\w+)"', _text(path), re.M)
    ]
    assert sorted(said) == sorted(set(_outline()) - {"decide"})


def test_the_page_draws_every_part_s_answer():
    listed = re.search(r"const PAGE_PARTS = \[([^\]]*)\]", _text(VIEWER / "app.js"))[1].split(", ")
    declared = [one for path in PARTS for one in re.findall(r"^export const (part\w+) = ", _text(path), re.M)]
    assert sorted(listed) == sorted(declared)


_DRAWN = """
const shim = await import("./tests/dom_shim.mjs");
shim.installDocument();
globalThis.window = { location: { hash: "", search: "" }, addEventListener() {}, matchMedia: () => ({ matches: false, addEventListener() {} }) };
const { chapters, drawParts } = await import("./bga/viewer/chapters.js");
const root = shim.makeNode("div");
const section = (key) => { const node = shim.makeNode("section"); node.setAttribute("data-section", key); return node; };
root.append(section("occupancy"), section("criticality"), section("whatever"));
const seen = [];
drawParts(root, [{ id: "elements" }, { id: "time", sections: ["criticality", "not_here"],
  draw: (context) => { seen.push(context.payload); return [section("time-two"), null, section("time-one")]; } }], { payload: 7 });
chapters(root, globalThis.document);
console.log(JSON.stringify({ seen, held: Object.fromEntries(root.children.map((box) => [box.getAttribute("data-chapter"),
  box.querySelectorAll("[data-section]").map((node) => node.getAttribute("data-section"))])) }));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_part_that_draws_replaces_the_blocks_it_names():
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _DRAWN], cwd=VIEWER.parents[1], capture_output=True, text=True, check=True
    )
    got = json.loads(done.stdout)
    assert got["seen"] == [7]
    assert got["held"]["time"][:2] == ["time-two", "time-one"], "a part's rows stand first, in the order it gave them"
    everything = [one for held in got["held"].values() for one in held]
    assert "criticality" not in everything
    assert {"occupancy", "whatever"} <= set(everything), "a block no part names stays"
