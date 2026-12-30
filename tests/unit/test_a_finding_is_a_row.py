"""UX-4484, UX-4485: a finding opens as one row and by every way in, and the rail leads with its map.

Styleguide §3m, §3h."""

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
MACRO_MICRO = REPO / "tests/fixtures/macro_micro/run"
pytestmark = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  await frames(10);
  const rows = [...document.querySelectorAll('article.finding:not(.also-noted *)')];
  const read = rows.map((a) => ({ id: a.id, open: a.querySelector(".finding-row")?.open ?? null,
    high: ["high", "critical"].includes(a.dataset.severity), weight: Number(getComputedStyle(a.querySelector(".title")).fontWeight),
    severity: a.querySelector("summary .badge")?.textContent ?? "", links: a.querySelectorAll("summary a, summary button").length,
    title: a.querySelector("summary .title")?.textContent ?? "", height: a.getBoundingClientRect().height }));
  const noted = [...document.querySelectorAll(".also-noted article.finding")].map((a) => a.querySelector("details.finding-row") !== null);
  const last = rows.at(-1);
  location.hash = `#${last.id}`;
  await frames(20);
  const rail = document.querySelector("nav.toc");
  const order = [...rail.children].map((n) => n.id || n.className.split(" ")[0] || n.tagName);
  const counts = [...rail.querySelectorAll(".toc-count")].map((n) => Math.round(n.getBoundingClientRect().right));
  return { read, noted, landed: last.querySelector(".finding-row").open, order, counts };
})()
"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    uri = pages.export_uri(MACRO_MICRO, tmp_path_factory.mktemp("rows"))
    with Browser(chrome) as browser:
        yield {width: browser.measure(uri, _READ, width, height) for width, height in ((1440, 900), (390, 844))}


@pytest.mark.parametrize("width", [1440, 390])
class TestAFindingIsARow:
    def test_it_lands_shut_with_its_severity_and_title_and_nothing_to_press_but_the_row(self, got, width):
        rows = got[width]["read"]
        assert len(rows) > 3
        for row in rows:
            assert row["open"] is False and row["severity"] and row["links"] == 0, row
            assert len(row["title"]) > len(row["severity"]), row

    def test_only_a_high_title_is_bold(self, got, width):
        assert {row["weight"] >= 600 for row in got[width]["read"] if row["high"]} <= {True}
        assert {row["weight"] >= 600 for row in got[width]["read"] if not row["high"]} == {False}

    def test_a_link_to_a_finding_opens_its_row(self, got, width):
        assert got[width]["landed"] is True

    def test_a_noted_finding_is_not_folded_twice(self, got, width):
        assert True not in got[width]["noted"]


def test_the_rail_leads_with_the_jump_box_and_its_tools_follow_the_map(got):
    order = got[1440]["order"]
    at = order.index
    assert at("jump") < at("chapters") < at("toc-steps") < at("toc-controls"), order


def test_the_counts_stand_in_one_column(got):
    assert len(got[1440]["counts"]) > 4 and len(set(got[1440]["counts"])) == 1, got[1440]["counts"]
