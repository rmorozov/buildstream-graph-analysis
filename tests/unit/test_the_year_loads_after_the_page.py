"""`UX-4663`: the page for all builds is on screen before the year is worked out, and that work is done once while the server answers.

Styleguide §3v: its rows are the shapes every part is drawn in, and nothing runs over at 1,440 or 390 px.
"""

import concurrent.futures
import json
import threading
import time
import urllib.request

import pytest

from bga import other_builds
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_the_page_moves_between_runs import _project
from tools import bga_view as view

_YEAR = {
    "window": {"since": "2025-01-01T00:00:00Z", "until": "2026-01-01T00:00:00Z"},
    "commits": {"replayed": 2000, "keying": 1200, "half": 200, "rekeying_half": 150, "rekeyed_builds": 9000},
    "ranked_by": "build_us",
    "not_priced": None,
    "build_us": 3_600_000_000_000,
    "priced_elements": 2,
    "priced_share": 0.5,
    "causes": [{"name": "app.bst", "commits": 9, "rekeyed_builds": 90, "build_us": 1_800_000_000_000}],
    "moves": [
        {
            "move": "cutoff",
            "name": "app.bst",
            "does": "",
            "evidence": "same",
            "builds": 9,
            "build_us": 9e11,
            "share": 0.25,
        }
    ],
    "moves_found": 1,
    "before": {"builds": 90, "build_us": 3_600_000_000_000},
    "after": {"builds": 81, "build_us": 2_700_000_000_000},
    "elements": {},
}
#: The all-builds page: its height shut at 1,440 px, words, controls and nodes (`UX-4663`; 1,220 / 775 / 36 / 604 read on 123 builds).
LIMITS = {"tall": 2000, "words": 1500, "controls": 100, "nodes": 1500}
_LOOK = """(async () => {
  const wait = async (find) => { for (let i = 0; i < 200 && !find(); i += 1) await new Promise((go) => setTimeout(go, 50)); return Boolean(find()); };
  const at = (id) => document.querySelector(`#${id} [data-role="section-answer"]`)?.textContent ?? null;
  const out = { booted: await wait(() => document.documentElement.dataset.bgaBooted) };
  out.first = { worst: at("worst"), year: at("year"), line: document.getElementById("year-line")?.textContent ?? null };
  await fetch("release-the-year");
  await wait(() => document.getElementById("year"));
  out.size = { tall: document.documentElement.scrollHeight, words: document.body.textContent.split(/\\s+/).length,
    controls: document.querySelectorAll("a, button, input, select, summary").length, nodes: document.querySelectorAll("body *").length };
  document.querySelectorAll("details").forEach((one) => { one.open = true; });
  out.after = { year: at("year"), moves: at("moves"), line: document.getElementById("year-line") };
  out.astray = [...document.querySelectorAll(".dots > span")].filter((one) => {
    const mark = one.getBoundingClientRect(), line = one.parentNode.getBoundingClientRect();
    return line.width < 200 || mark.left < line.left || mark.right > line.right + 1; }).length;
  out.wide = document.documentElement.scrollWidth - document.documentElement.clientWidth;
  out.home = document.querySelector("[data-home]").getAttribute("href");
  return out;
})()"""


@pytest.fixture
def slow(tmp_path, monkeypatch):
    """A served store of three builds whose year is made only when `go` is set, or the page asks for `release-the-year`."""
    made, go = [], threading.Event()

    def year(*_):
        made.append(1)
        assert go.wait(30)
        return _YEAR

    monkeypatch.setattr(other_builds, "has_year", lambda project: True)
    monkeypatch.setattr(other_builds, "year", year)
    refuse = view._Handler._refuse
    monkeypatch.setattr(
        view._Handler,
        "_refuse",
        lambda self, *said: (go.set() if "release" in self.path else None, refuse(self, *said)),
    )
    httpd, url = view.serve(str(_project(tmp_path, 3)), port=0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield url, made, go
    go.set()
    httpd.shutdown()
    httpd.server_close()


def _read(url):
    return json.load(urllib.request.urlopen(url, timeout=20))


def test_the_year_is_made_once_and_the_server_answers_meanwhile(slow):
    url, made, go = slow
    assert {"many", "year"} <= set(_read(f"{url}run.json")["payloads"]) and not made
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        both = [pool.submit(_read, f"{url}year.json") for _ in range(2)]
        while not made:
            time.sleep(0.01)
        assert _read(f"{url}many.json")["builds"] == 3, "nothing else is answered while the year is made"
        assert not any(one.done() for one in both)
        go.set()
        assert [one.result() for one in both] == [_YEAR, _YEAR]
    assert len(made) == 1, "two tabs did the work twice"


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
@pytest.mark.parametrize("width", [1440, 390])
def test_the_page_is_drawn_before_the_year_is_made(slow, width):
    url, _, _ = slow
    with Browser(find_chrome()) as browser:
        got = browser.measure(f"{url}many.html?run=20260102T000000Z", _LOOK, width, 900)
    assert got["booted"] and got["first"]["worst"], "the page waited for the year"
    assert got["first"]["year"] is None and "few seconds" in got["first"]["line"], got["first"]
    assert got["after"]["year"] == "1,200 of 2,000 changes rebuilt something, 150 of them half of the graph."
    assert got["after"]["moves"].startswith("app.bst: keep its old output") and "At most 250 h" in got["after"]["moves"]
    assert got["after"]["line"] is None and (got["wide"], got["astray"]) == (0, 0)
    if width == 1440:
        assert {name: got["size"][name] for name in LIMITS if got["size"][name] > LIMITS[name]} == {}, got["size"]
    assert got["home"] == "index.html?run=20260102T000000Z", "the way back forgot the build it came from"
