"""UX-1220: at 390 the header's search keeps the place read for Back.

Measured before, on the 1,202-element page: read at 6000, climb, open the
rail, jump to layer12/mod030 from the box, Back: y 0. `UX-4654`: the box is in the row of the header that stays, so there is no climb: it is pressed where the reader reads.

Styleguide §3h.
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: Read at 1200, a place the landed page has, take the box's MODE result, Back, Forward.
_JUMP = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const rest = () => new Promise((done) => {
    addEventListener("scrollend", () => setTimeout(done, 100), { once: true });
    setTimeout(done, 1000);
  });
  const traverse = (go) => new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 1500), { once: true });
    go();
  });
  // An entry of the page's own, so a Back that keeps no place stays on the page to be read.
  history.pushState(null, "", location.href);
  const length = history.length;
  // `UX-4658`: the page as it lands ends near 1,500 px, so the place read is above that.
  scrollTo(0, 1200);
  await rest();
  // A section first rendered where this lands trades its 600 px placeholder for its size, and anchoring moves; land again.
  // UX-1350: and read there past the page's 1 s dwell, or the re-land is the climb's first step.
  if (Math.round(scrollY) !== 1200) { scrollTo(0, 1200); await rest(); await wait(1100); }
  const y = Math.round(scrollY);
  // UX-1350: the block read, since the climb renders sections above it and anchoring moves scrollY.
  const under = Math.max(0, document.querySelector("body > header").getBoundingClientRect().bottom) + 1;
  let read = null;  // the first block under the header: the line can fall in the gap between two
  for (let at = under; !read && at < innerHeight; at += 8) read = document.elementFromPoint(innerWidth / 2, at).closest("main [id]");
  const readTop = read.getBoundingClientRect().top;
  const box = document.getElementById("jump");
  const line = box.getBoundingClientRect();
  const reach = line.top >= 0 && line.bottom <= innerHeight && box.contains(document.elementFromPoint(line.left + 9, line.top + 9));
  box.value = MODE === "binary" ? "lognormal-00" : "layer12/mod030";
  box.dispatchEvent(new Event("input"));
  await wait(200);
  const pick = { jump: '[data-jump="layer12/mod030.bst"]', binary: "[data-jump^='lognormal-']" };
  document.querySelector(`.jump-hits ${pick[MODE]}`).click();
  await wait(1500);
  const after = Math.round(scrollY);
  const pushed = history.length - length;
  const row = MODE === "binary" ? document.querySelector("#table-by_binary [data-binary]") : null;
  const tools = row?.closest("table")?.parentNode?.querySelector(":scope > .table-tools");
  const land = row && tools ? { stuck: Math.round(tools.getBoundingClientRect().bottom), top: Math.round(row.getBoundingClientRect().top),
    shown: [...row.closest("table").querySelectorAll(":scope > tbody > tr")].filter((r) => r.offsetParent).length } : null;
  await traverse(() => history.back());
  const back = Math.round(scrollY);
  const drift = Math.round(read.getBoundingClientRect().top - readTop);
  const answers = document.querySelectorAll(".jump-hits li").length;
  await traverse(() => history.forward());
  const seen = (node) => {
    const r = node?.getBoundingClientRect();
    return Boolean(r) && r.bottom > 0 && r.top < innerHeight;
  };
  return { y, reach, after, pushed, land, hash: location.hash, back, drift, read: read.id, answers, forward: Math.round(scrollY),
           card: seen(document.getElementById("element-layer12-mod030-bst")) };
})()
"""


@pytest.fixture(scope="module")
def big(tmp_path_factory):
    return pages.two_plane_uri(("--layers", "20", "--width", "60"))


@pytest.fixture(scope="module")
def big_binaries(tmp_path_factory):
    return pages.two_plane_uri(("--workload", "binaries", "--layers", "20", "--width", "60"))


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


@needs_browser
@pytest.mark.parametrize("mode", ["jump", "binary"])
def test_the_narrow_rail_jump_box_keeps_the_place_read(browser, big, big_binaries, mode):
    got = browser.measure(
        big_binaries if mode == "binary" else big, _JUMP.replace("MODE", f'"{mode}"'), width=390, height=844
    )
    assert got["reach"], "the search is out of the reader's sight"
    assert got["y"] == 1200 and abs(got["drift"]) <= 1, got
    assert got["answers"] == 0, got
    if mode == "binary":
        assert got["pushed"] == 1 and got["hash"].startswith("#table-by_binary~"), got
        land = got["land"]
        assert land and 0 < land["stuck"] <= land["top"] + 1 and land["shown"] == 1, got
    else:
        assert got["card"], got
        assert abs(got["forward"] - got["after"]) <= 1, got
