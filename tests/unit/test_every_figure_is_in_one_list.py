"""UX-4660: every value the run published is in one list a reader can search.

The page's rows leave figures out on purpose; the list is where each of them still is. Styleguide §1b.
"""

import json
import re

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_an_element_opens_inside_its_table import payload

chrome = find_chrome()
#: Matches one published analysis with another; it answers nothing a reader asks.
#: And a finding is a card, with everything it rests on (`test_every_finding_has_a_seat.py`).
_NOT_FIGURES = {"fingerprint", "findings"}

#: The section names the three parts took over, each an address somebody has kept.
_OLD = [
    name
    for part in ("part_time.js", "part_machine.js", "part_trust.js")
    for name in re.findall(
        r'"([\w-]+)"', re.search(r"sections: \[(.*?)\]", (pages.REPO / "bga/viewer" / part).read_text(), re.S)[1]
    )
]

_READ = r"""(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms));
  await wait(300);
  document.querySelector('section.chapter[data-chapter="believe"][data-open="false"] [data-chapter-open]')?.click();
  const kept = __OLD__.filter((name) => document.getElementById(name)?.closest("section.chapter"));
  const row = document.getElementById("figures"), box = () => row.querySelector('input[type="search"]');
  row.querySelector("details").open = true; await wait(200);
  const lines = () => [...row.querySelectorAll("[data-figure]")].filter((n) => n.checkVisibility());
  const first = lines().length;
  row.querySelector(".more-lines").click(); await wait(50);
  const every = lines().map((n) => ({ path: n.dataset.figure, table: n.id.startsWith("table-"), said: n.querySelector(".num").textContent, raw: n.querySelector(".num").dataset.raw ?? null }));
  const ask = async (text) => { box().value = text; box().dispatchEvent(new Event("input", { bubbles: true })); await wait(50); return lines().map((n) => n.dataset.figure); };
  const found = await ask("total_duration_us"), none = await ask("no such figure at all");
  await ask("");
  const empty = [];
  for (const press of row.querySelectorAll("[data-show]")) {
    const seat = press.closest("li"), before = seat.textContent.length;
    press.click(); await wait(0);
    if (seat.textContent.length <= before || press.isConnected) empty.push(seat.dataset.figure);
  }
  return { kept, first, every, found, none, empty, wide: document.documentElement.scrollWidth - innerWidth };
})()""".replace("__OLD__", json.dumps(_OLD))


def _leaves(value, path=""):
    """Each value's own path; a list is one population, whatever it holds."""
    if not isinstance(value, dict) or not value:
        yield path
        return
    for key, held in value.items():
        yield from _leaves(held, f"{path}.{key}" if path else key)


@pytest.fixture(scope="module", params=[*pages.FIXTURES, "path"])
def got(request, tmp_path_factory):
    name = request.param
    uri = (
        pages.two_plane_uri(("--layers", "60", "--width", "2"))
        if name == "path"
        else pages.export_uri(pages.FIXTURES[name], tmp_path_factory.mktemp("list"))
    )
    with Browser(chrome) as browser:
        return {**browser.measure(uri, _READ, 1440, 900), "payload": payload(uri)}


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
class TestTheListHoldsTheWholeRun:
    def test_every_published_value_is_reached(self, got):
        listed = {one["path"] for one in got["every"]}
        tables = tuple(f"{one['path']}." for one in got["every"] if one["table"])
        said = {key: value for key, value in got["payload"].items() if key not in _NOT_FIGURES}
        leaves = set(_leaves(said))
        assert len(leaves) > 60
        assert sorted(path for path in leaves if path not in listed and not path.startswith(tables)) == []

    def test_a_link_to_an_old_section_still_lands(self, got):
        held = [name for name in _OLD if got["payload"].get(name)]
        assert len(_OLD) >= 40 and held and [name for name in held if name not in got["kept"]] == []

    def test_no_line_is_blank(self, got):
        assert [one["path"] for one in got["every"] if not one["said"].strip()] == []

    def test_each_is_there_once(self, got):
        paths = [one["path"] for one in got["every"]]
        assert len(paths) == len(set(paths))

    def test_a_figure_carries_the_value_it_was_given(self, got):
        assert {one["raw"] for one in got["every"] if one["path"] == "total_duration_us"} == {
            str(got["payload"]["total_duration_us"])
        }

    def test_a_search_narrows_it(self, got):
        assert "total_duration_us" in got["found"] and len(got["found"]) < 10 and got["none"] == []
        assert got["first"] < len(got["every"])

    def test_every_table_opens(self, got):
        assert got["empty"] == [] and got["wide"] <= 0
