"""`UX-2853`, styleguide §3k: a fold's label prints its row's start as the cell does, and tall rows open bounded."""

import json
import pathlib
import re

import pytest

import tools.bga_view as view
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

REPO = pathlib.Path(__file__).resolve().parents[2]
chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

READ = r"""
(() => {
  const table = document.querySelector('table[data-table="overcommitted_intervals"]');
  return {
    rows: table.tBodies[0].rows.length,
    first: table.tBodies[0].rows[0].cells[0].textContent,
    sort: table.querySelector("th[aria-sort]:not([aria-sort=none])")?.getAttribute("data-column") ?? null,
    names: [...table.querySelectorAll("details.map .map-name")].map((node) => node.textContent),
    rail: [...document.querySelectorAll("a[data-toc-sub]")].map((node) => node.textContent),
  };
})()
"""


def _window(at):
    """Starts 2 s apart, so past a minute two rows share one rounded cell; the last window is the longest."""
    return {
        "start_us": 1_000_000_000 + at * 2_001_000,
        "start_offset_us": 20_010_424 + at * 2_001_000,
        "duration_us": 2_000_000 + at,
        "busy_cores": 4.0,
        "capacity_cores": 4,
        "busy_share": 1.0,
        "lost_core_seconds": 0.0,
        "load1": 5.0 + at,
        "building": [{"element": f"m{at}.bst", "max_jobs": 4}, {"element": "b.bst", "max_jobs": 4}],
        "ready_not_dispatched": [f"r{at}.bst", "d.bst"],
    }


def _page(into, count):
    run = pages.snapshot_copy(REPO / "tests/fixtures/with_timeline/run", into)
    published = pathlib.Path(run).parent / "analyze.json"
    doc = json.loads(published.read_text(encoding="utf-8"))
    doc["overcommitted_intervals"] = [_window(at) for at in range(count)]
    published.write_text(json.dumps(doc), encoding="utf-8")
    page = pathlib.Path(into) / "page.html"
    view.export(str(run), str(page))
    return page.as_uri()


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    with Browser(chrome) as opened:
        yield {
            count: opened.measure(_page(tmp_path_factory.mktemp(f"rows{count}"), count), pages.every_table(READ))
            for count in (3, 26, 40)
        }


@needs_browser
@pytest.mark.medium
class TestAFoldLabelReadsAsItsCell:
    def test_the_label_says_the_time_the_cell_says(self, seen):
        assert "Building · From (after the run's start) 20.0 s" in seen[3]["names"], seen[3]["names"]

    @pytest.mark.parametrize("count", (3, 26, 40))
    def test_no_label_holds_raw_microseconds(self, seen, count):
        said = [text for text in seen[count]["names"] + seen[count]["rail"] if re.search(r"\d{7,}", text)]
        assert said == []

    def test_two_rows_in_one_rounded_minute_keep_two_names(self, seen):
        names = seen[40]["names"]
        assert len(names) == 10 and len(set(names)) == 10, names


@needs_browser
@pytest.mark.medium
class TestTallRowsOpenBounded:
    def test_past_twelve_rows_the_bound_applies(self, seen):
        assert (seen[3]["rows"], seen[26]["rows"], seen[40]["rows"]) == (3, 10, 10)

    def test_the_bound_keeps_the_longest_window_not_the_latest(self, seen):
        assert seen[40]["sort"] == "duration_us", seen[40]
