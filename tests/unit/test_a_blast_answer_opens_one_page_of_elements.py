"""`UX-2940`, styleguide §3k: a blast answer draws one page of elements, and every one can still be reached."""

import json
import pathlib
import shutil

import pytest

from tests.unit.test_focused_graphs_not_a_dag_viewer import _node

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")

WALK = """
globalThis._makeNode ??= (await import(process.env.BGA_DOM_SHIM)).makeNode;
globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;
_installDocument();
const views = await import("./tests/viewer.mjs");
const { readFileSync } = await import("node:fs");
const node = views.renderBlastTree(JSON.parse(readFileSync(%s, "utf8")));
const all = (root, name) => [...(root.className === name ? [root] : []),
                             ...(root.children ?? []).flatMap((child) => all(child, name))];
const pager = () => all(node, "blast-pager")[0];
const button = (name) => pager()?.children.find((child) => child.attrs?.["aria-label"] === name);
const seen = () => ({ rows: all(node, "blast-row").map((row) => row.attrs["data-element"]),
                      says: pager()?.children[2].textContent ?? null });
const pages = [seen()];
for (let press = 0; press < 3; press++) { button("next elements")?.click(); pages.push(seen()); }
button("previous elements")?.click();
pages.push(seen());
console.log(JSON.stringify(pages));
"""


def _pages(into, count):
    tree = [{"element_uid": f"m{at}.bst", "element_kind": "cmake", "depth": at // 20} for at in range(count)]
    payload = pathlib.Path(into) / "blast.json"
    payload.write_text(json.dumps({"target": "include/flags.yml", "blast_tree": tree}), encoding="utf-8")
    return [row["element_uid"] for row in tree], _node(WALK % json.dumps(str(payload)))


@needs_node
def test_each_press_replaces_the_page_and_the_last_one_stops(tmp_path):
    names, pages = _pages(tmp_path, 60)
    assert [page["rows"] for page in pages] == [names[:25], names[25:50], names[50:], names[50:], names[25:50]]
    assert pages[0]["says"].strip() == "1-25 of 60 elements, nearest first"
    assert pages[2]["says"].strip() == "51-60 of 60 elements, nearest first"


@needs_node
def test_an_answer_of_one_page_has_no_pager(tmp_path):
    names, pages = _pages(tmp_path, 25)
    assert pages[0] == {"rows": names, "says": None}
