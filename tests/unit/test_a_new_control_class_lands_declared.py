"""UX-665: a control class or a folding table lands declared.

Round 79's control walk cost 336k tokens re-deriving the page's
census by hand; round 90 asked for the class registry so the next
walk reads it instead. `REGISTRY` is `dev_page_census.py`'s own
output on `golden` and `macro_micro`, by selector - a class either
page grows that is not here is exactly what round 77 had to
re-discover, and this reds naming it.

`golden` and `macro_micro` publish no shared resource and fold no
table (`UX-532`'s own defect: it stayed green through the row-
migration bug because no fixture had one), so the nested-table clause
runs `pages.shared_resource_run` too - the fixture that shape needs,
not a fixture that merely could have one.

Styleguide §1a.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

import tools.dev_page_census as census_tool
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: `selector -> (label pattern, the styleguide section or item that
#: owns it)`. Measured with
#: `python3 tools/dev_page_census.py <export.html>` on `golden` and
#: `macro_micro` - 25 classes, one union, document-wide (the rail's
#: stepper and jump box are not inside `main`, and the first draft's
#: `main`-scoped census missed both - the falsify mutation below is
#: what found it). A pattern rather than a literal label:
#: `button.copy-rows` says "Copy 5 rows" on one page and "Copy 3 rows"
#: on the other, and the row count is not the claim.
REGISTRY = {
    "a": (r".+", "UX-216"),  # a plain citation link
    "a.element": (r".+", "UX-216"),  # a generic element-name link
    "a.from": (r"\w", "§1e"),  # where a published step came from, by its name
    "a.inspect": (r"^⌕$", "§1a"),  # bga:role's generic Inspect link
    "a.path-box": (r".+", "§3c"),  # the critical chain, folded
    # `a.runbook-link` (UX-669) retired by `UX-1146`: `next_steps` is the
    # decision's rail sub-entry, not a section holding one link.
    # `a.why` (UX-207) retired by `UX-1019`: one "why" control per top
    # action, and `renderWhyRanked`'s disclosure is the one both
    # fixtures' actions always have something to say in.
    "button": (r".+", "§4d"),  # the Perfetto handoff button
    "button.chapter-open": (r"^▸$|^▾ Sections · \d+$", "§3c"),  # UX-1044, UX-4623
    "button.collapse": (r"^[▾▸]$", "§3c"),
    "button.copy-rows": (r"^Copy \d+ rows?$", "§3d"),
    "button.copy-sql": (r"^Copy ", "§4c"),
    "button.copy-step": (r"^Copy (bga [a-z-]+|command)$", "§4c"),
    "button.copy-step.primary": (r"^Copy (bga [a-z-]+|command)$", "§6e.5"),  # UX-1027
    "button.copy-view": (r"^Copy ", "§4c"),
    "button.describe": (r"^\?$", "§2b"),  # the described-value affordance
    "button.copy-text": (r"^Copy command$", "§4c"),  # UX-4657: an element's own question
    "button.focus-this": (r"^Show only this$", "§4c"),
    "button.fold-more.more-rows": (r"^Show [\d,]+ more rows$", "§3o"),  # UX-4491
    "button.json-toggle": (r"^\{ \}$", "§3o"),
    "button.more-lines": (r"^Show all \d+$", "§3k"),  # UX-4651: the rest of a list of bars
    "button.th-sort": (r".+", "§6e.8"),  # UX-1190: a sortable header
    "button.toc-title": (r"^Sections$", "§3c"),  # UX-1058
    "button.twin-toggle": (r"^As (table|drawing)$", "§2a"),
    "button[data-all]": (r".+", "§3c"),  # Collapse all / Expand all
    "button[data-step]": (r".+", "§3c"),  # the Top/Prev/Next stepper
    "button[type=button]": (r"^(Price it|Show the command)$", "UX-1357"),  # the chain card's edge what-if
    "input.copy-markdown": (r".*", "§4c"),
    "input.table-filter": (r".+", "§3d"),
    "input[type=checkbox]": (r".*", "UX-219"),  # the what-if boxes
    "input[type=search]": (r".+", "UX-223"),  # the jump box
    "select": (r".+", "UX-1357"),  # the chain edge the what-if drops
    "select.mark-this": (r"^Mark as", "§4c"),  # UX-4657
    "select.preset-view": (r".+", "§3d"),
    "select.top-n": (r".+", "§3d"),
}


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def censuses(tmp_path_factory, browser):
    """`{label: census}` for the two committed fixtures plus the fixture
    `UX-532`'s shape needs - one browser, one boot per page."""
    booted = pages.pages(tmp_path_factory, "control-registry")
    shared = pages.shared_resource_uri(tmp_path_factory.mktemp("control-registry-shared"))
    out = {label: census_tool.census(uri, browser) for label, uri in booted.items()}
    out["shared_resource"] = census_tool.census(shared, browser)
    return out


@needs_browser
@pytest.mark.medium
class TestEveryControlClassIsDeclared:
    def test_every_measured_class_is_in_the_registry(self, censuses):
        undeclared = sorted(
            {
                control["selector"]
                for label in pages.FIXTURES
                for control in censuses[label]["controls"]
                if control["selector"] not in REGISTRY
            }
        )
        assert not undeclared, (
            f"undeclared control class(es), add a REGISTRY row naming the owning section: {undeclared}"
        )

    def test_a_declared_label_still_matches_what_is_measured(self, censuses):
        mismatched = []
        for label in pages.FIXTURES:
            for control in censuses[label]["controls"]:
                pattern = REGISTRY.get(control["selector"], (None, None))[0]
                if pattern and not re.search(pattern, control["label"]):
                    mismatched.append((label, control["selector"], control["label"]))
        assert not mismatched, f"a declared class's label no longer matches its pattern: {mismatched}"

    def test_the_registry_is_not_wider_than_what_is_measured(self, censuses):
        """A row for a class neither page grows any more is drift the
        other way - undetectable, because nothing reds on it."""
        measured = {control["selector"] for label in pages.FIXTURES for control in censuses[label]["controls"]}
        stale = sorted(set(REGISTRY) - measured)
        assert not stale, f"registry row(s) for no measured class: {stale}"

    def test_a_table_whose_cells_fold_is_enumerated(self, censuses):
        """`UX-532`'s shape. `golden` folds nothing; `macro_micro` folds
        two sections already; the built fixture is the one whose whole
        reason to exist is `resource_blast`'s sixty rotating rows."""
        assert censuses["golden"]["tables_with_nested"] == []
        assert censuses["macro_micro"]["tables_with_nested"], (
            "macro_micro should already enumerate a folded nested table"
        )
        sections = {row["section"] for row in censuses["shared_resource"]["tables_with_nested"]}
        assert "source-figures" in sections, (  # `UX-4656`: a row of its own under the sources
            f"the fixture built for UX-532's shape enumerated no nested "
            f"table where it should: "
            f"{censuses['shared_resource']['tables_with_nested']}"
        )


#: `tools/dev_page_census.py`'s `tables` entry, per `UX-836`.
TABLE_KEYS = {
    "section",
    "rows",
    "visible_rows",
    "badge",
    "filters",
    "sortable",
    "data_joined",
    "data_levels",
    "show_all",
}


@pytest.fixture(scope="module")
def scale_census(tmp_path_factory, browser):
    """The 1,202-element synthetic run, the only committed-or-built page
    whose tables cross `UX-349`'s row cap - `golden`'s longest table is
    25 rows, and the cap is 40. Not a fixture: `pages.scale_run` is a
    deterministic `gen-synthetic --seed 1`, 2.6s to generate and export.
    """
    import tools.bga_view as view

    into = tmp_path_factory.mktemp("table-census-scale")
    run = pages.scale_run(into)
    page = into / "scale.html"
    view.export(str(run), str(page))
    return census_tool.census(page.as_uri(), browser)


@needs_browser
@pytest.mark.medium
class TestTheTableCensus:
    def test_every_table_entry_carries_the_declared_keys(self, censuses):
        for label in pages.FIXTURES:
            for entry in censuses[label]["tables"]:
                assert set(entry) == TABLE_KEYS, (label, entry)

    def test_the_table_count_matches_the_dom_independently(self, censuses, tmp_path_factory, browser):
        """`UX-836`: the census's own count against a plain DOM query on
        a fresh boot - not the call `censuses` already made, so a count
        that only holds for one shared page load cannot hide here."""
        uri = pages.export_uri(pages.FIXTURES["golden"], tmp_path_factory.mktemp("table-census"))
        dom_count = browser.measure(
            uri, "(document.querySelector('main') || document.body).querySelectorAll('table').length"
        )
        assert len(censuses["golden"]["tables"]) == dom_count

    def test_filters_excludes_the_copy_checkbox(self, censuses):
        """Every `golden` table is under `UX-349`'s cap, so none carries
        `input.table-filter` - but 14 of its 18 tables carry
        `input.copy-markdown`, the control a wider `input` selector
        would have miscounted as a filter."""
        assert all(t["filters"] == 0 for t in censuses["golden"]["tables"]), censuses["golden"]["tables"]
        checkbox = next(c for c in censuses["golden"]["controls"] if c["selector"] == "input.copy-markdown")
        assert checkbox["count"] >= 1, checkbox

    def test_a_bounded_table_reports_its_own_filter(self, scale_census):
        """The one table on `scale` past the cap: badge `25 of 1,202`,
        one `input.table-filter` in its own tools."""
        elements = next(t for t in scale_census["tables"] if t["section"] == "elements")
        assert elements["filters"] >= 1, elements


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
