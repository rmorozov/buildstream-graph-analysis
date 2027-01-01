"""UX-361: the drawing vocabulary was two shapes, and the claim had neither.

`UX-350` built §2 and the census moved — one sparkline and zero strips
became one sparkline and 5 strips on `golden`, 15 on `macro_micro`. The
channel exists and is enforced. What it lacked was **range**:

```text
golden: 43 sections, 6 drawings
  sections with >=6 numbers and no drawing: 19
      decision              26 numbers   0 rows   635px
      floors                11 numbers   0 rows   558px
      confidence            28 numbers   5 rows   561px
      occupancy             10 numbers   0 rows   244px

macro_micro: 58 sections, 16 drawings
  sections with >=6 numbers and no drawing: 29
      floors                11 numbers   0 rows   558px
      plane2_coverage       16 numbers   0 rows   537px
```

`floors` is the one that matters: the tool's central claim — *how much
of this build is irreducible, and how much is yours to take* — as
eleven labelled durations, with the subtraction left to the reader.

**The reason was not neglect.** A density strip shows a distribution
and a sparkline shows an ordered series. `floors` is a *total
decomposed*, and `confidence` is *values compared on one axis*, and
neither existing shape can make either comparison. So the vocabulary
grew, by exactly two, and §2d writes down the test the next proposal
has to pass.

**Direction 7 lives in the declaration.** Both hints name published
paths in the grammar `resolvePath` walks, and every number a drawing
gets comes back from one of them. The page does not choose the parts,
does not compute a remainder, and does not pick an axis from the data —
which is what makes a decomposition drawable at all. `floors`' parts
are published and sum to the published total exactly:

```text
floors.t_infinity_observed  43,200,000
headline.scheduling_gap_us   2,933,000
total_duration_us           46,133,000
```

Styleguide §2d.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_LOOK = """
(() => {
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
  }
  for (const row of document.querySelectorAll("details.answer-row")) { row.open = true; row.dispatchEvent(new Event("toggle")); }
  for (const more of document.querySelectorAll("#figures button.more-lines")) if (!more.hidden) more.click();
  // `UX-4658`, `UX-4660`: a declared part is a line of the list of every figure, and what was lost is bars.
  const figures = Object.fromEntries([...document.querySelectorAll("#figures ul.figures:not(.tables) > li")].map((line) => [line.dataset.figure,
    { named: line.children[1].textContent.trim(), raw: line.querySelector(".num").dataset.raw, said: line.querySelector(".num").textContent.trim() }]));
  const bars = [...document.querySelectorAll("#attribution .bar-line:not(.bar-head)")].map((line) => ({
    field: line.querySelector("[data-field]").dataset.field, raw: Number(line.querySelector("[data-raw]").dataset.raw),
    named: line.querySelector(".bar-name").textContent.trim(), said: line.querySelector(".bar-value").textContent.trim(),
    width: line.querySelector(".track > span").getBoundingClientRect().width / line.querySelector(".track").getBoundingClientRect().width }));
  const kinds = { bars: ".bar-lines .track", series: '[data-role="series"]', density: '[data-role="density"]', plan: '[data-role="plan"]', sparkline: '[data-role="sparkline"]' };
  return { figures, bars, answer: document.querySelector("#attribution summary").textContent,
           kinds: Object.keys(kinds).filter((kind) => document.querySelector(kinds[kind])) };
})()
"""


#: The two hints, read out of the module that emits them so a rename
#: reddens here rather than making every clause below 0 of 0.
def _hints():
    from bga import schemas

    return schemas.DECOMPOSITION, schemas.INTERVAL


def _declared(label):
    """`{section: hint}` for every section whose schema declares one."""
    from bga import schemas
    from tools.bga_view import payloads

    document = payloads(str(pages.FIXTURES[label]))["report.json"]
    node = schemas.schema(document["schema"])["properties"]
    found = {}
    for key, sub in node.items():
        for hint in _hints():
            if (sub or {}).get(hint):
                found[key] = (hint, sub[hint])
    return document, found


def _at(document, path):
    """The published value a declaration's path names."""
    node = document
    for segment in str(path).split("."):
        if not isinstance(node, dict) or segment not in node:
            return None
        node = node[segment]
    return node


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def booted(tmp_path_factory):
    return pages.pages(tmp_path_factory, "vocabulary")


@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestTheDeclarationsExistAndResolve:
    """Before the page: the two hints, and the paths they name.

    Every clause below is about a *declared* drawing. If the
    declarations went, or their paths stopped resolving, the browser
    clauses would pass over nothing at all - so this asserts the
    population first, and it runs without a browser.
    """

    def test_both_hints_are_declared_somewhere(self, label):
        _, found = _declared(label)
        hints = {hint for hint, _ in found.values()}
        assert hints == set(_hints()), (
            f"{label}: declared hints are {sorted(hints)}; the vocabulary "
            f"has two new shapes and both should have a consumer"
        )

    def test_every_named_path_resolves(self, label):
        document, found = _declared(label)
        decomposition, interval = _hints()
        broken = []
        for section, (hint, declared) in found.items():
            paths = []
            if hint == decomposition:
                paths.append(declared["total"])
                paths += [part["path"] for part in declared["parts"]]
                if declared.get("mark"):
                    paths.append(declared["mark"]["path"])
            else:
                paths += [mark["path"] for mark in declared["marks"]]
            for path in paths:
                if _at(document, path) is None:
                    broken.append(f"{section}: {path}")
        assert broken == [], f"{label}: declared path(s) that resolve to nothing: {broken}"

    def test_the_parts_sum_to_the_published_total(self, label):
        """The property that makes a decomposition drawable without the
        page deriving anything. If a contract later published parts that
        do not sum, the drawing would be a picture of a subtraction
        nobody did - this reddens instead."""
        document, found = _declared(label)
        decomposition, _ = _hints()
        for section, (hint, declared) in found.items():
            if hint != decomposition:
                continue
            total = _at(document, declared["total"])
            parts = sum(_at(document, part["path"]) for part in declared["parts"])
            assert parts == total, (
                f"{label}: {section}'s declared parts sum to {parts} and its declared total is {total}"
            )


def _paths(found):
    """Every published path a declaration names, whichever shape it is."""
    for hint, declared in found.values():
        yield from (one["path"] for one in declared.get("parts") or declared["marks"])
        if hint == _hints()[0]:
            yield declared["total"]
            if declared.get("mark"):
                yield declared["mark"]["path"]


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestTheDeclaredValuesReachAReader:
    """`UX-4658`, `UX-4660`: the page draws what was lost as bars and
    says every other declared part as a named figure; none is only in
    the JSON, and none is a number the page worked out."""

    def test_every_declared_value_is_a_named_figure(self, browser, booted, label):
        document, found = _declared(label)
        figures = browser.measure(booted[label], _LOOK, 1440, 900)["figures"]
        paths = set(_paths(found))
        assert len(paths) >= 12, paths
        for path in paths:
            assert path in figures, f"{label}: {path} is declared and on no line"
            assert float(figures[path]["raw"]) == _at(document, path), (path, figures[path])
            assert figures[path]["named"] and figures[path]["said"], (path, figures[path])

    def test_a_bar_stands_for_a_declared_part_and_no_other(self, browser, booted, label):
        """The other direction. A bar over a figure nobody declared would
        satisfy the clause above perfectly."""
        document, found = _declared(label)
        parts = {one["path"] for one in found["attribution"][1]["parts"]} - {"attribution.execution_on_chain_us"}
        bars = browser.measure(booted[label], _LOOK, 1440, 900)["bars"]
        assert {one["field"] for one in bars} == {path for path in parts if _at(document, path)}, bars

    def test_every_bar_is_its_published_value_against_the_largest(self, browser, booted, label):
        """`UX-196`'s discipline: the geometry is asserted against
        `data-raw`, never against a screenshot."""
        document, _found = _declared(label)
        bars = browser.measure(booted[label], _LOOK, 1440, 900)["bars"]
        assert bars, f"{label}: nothing was lost, so nothing is checked"
        most = max(one["raw"] for one in bars)
        for one in bars:
            assert one["raw"] == _at(document, one["field"]), one
            assert abs(one["width"] - one["raw"] / most) < 0.02, (one, most)

    def test_a_bar_says_its_name_and_its_value(self, browser, booted, label):
        """§2a: an exhibit says its numbers, and never hoards them; the
        row's answer says the first three before it is opened."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        for one in out["bars"]:
            assert one["named"] and one["said"], one
        for one in out["bars"][:3]:
            assert one["said"].split(" ")[0] in out["answer"], (one, out["answer"])

    def test_the_census_moved(self, browser, booted, label):
        """The floor for the channel having range - the page draws at
        least three *kinds* of shape."""
        kinds = browser.measure(booted[label], _LOOK, 1440, 900)["kinds"]
        assert len(kinds) >= 3, kinds


class TestTheVocabularyIsWrittenDown:
    """§2d's last clause: a shape that is added joins §1's mapping and
    §1a's hint table, so a schema addition of that shape draws with no
    viewer edit and a reader can find out what the declaration means.
    """

    def test_both_hints_have_a_row_in_the_vocabulary(self):
        text = (REPO / "docs/design/styleguide.md").read_text(encoding="utf-8")
        table = text.split("## 1a.", 1)[1].split("\n## ", 1)[0]
        for hint in _hints():
            assert f"`{hint}`" in table, f"{hint} is emitted and §1a does not name it"

    def test_the_drawings_module_exports_both_shapes(self):
        source = (REPO / "bga/viewer/drawings.js").read_text(encoding="utf-8")
        for name in ("decomposition", "interval"):
            assert re.search(rf"^export function {name}\(", source, re.M), name


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
