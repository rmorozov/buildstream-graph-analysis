"""`UX-4650`: each part of the page is one module, and no part reaches into another.

Two sessions can change two parts at once only while neither imports the other;
what they share stands in a module that is not a part.
"""

import re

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
