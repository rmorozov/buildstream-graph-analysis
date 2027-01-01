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
  const at = (n) => { const r = n.getBoundingClientRect(); return r.width ? [Math.round(r.left), Math.round(r.top)] : null; };
  const places = { find: at(document.getElementById("jump")), menu: at(document.querySelector("#run-menu summary")),
                   rows: [...document.querySelectorAll(".toc [data-toc-chapter]")].map(at).filter(Boolean) };
  return { read, noted, landed: last.querySelector(".finding-row").open, places };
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


@pytest.mark.parametrize("width", [1440, 390])
def test_the_jump_box_leads_and_the_page_s_tools_follow_it(got, width):
    """`UX-4654`: both are in the header, over the list, and the tools are one button after the box."""
    places = got[width]["places"]
    assert places["find"][0] < places["menu"][0], places
    assert all(places["find"][1] < top for _, top in places["rows"]), places


def test_the_questions_stand_in_one_column_and_a_phone_draws_none(got):
    rows = got[1440]["places"]["rows"]
    assert len(rows) > 4 and len({left for left, _ in rows}) == 1, rows
    assert got[390]["places"]["rows"] == [], got[390]["places"]
