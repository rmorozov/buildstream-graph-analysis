"""UX-1219: Back after Collapse all reopens the sections it folded and lands where the reader was.

Measured before, on the 1,202-element page from y 3000: Collapse all, Back,
all 79 sections still collapsed; scrollY 333 at 1440 and 1110 at 390.

Styleguide §4c.
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: HAND folded by hand first (written to the view query), so Back is told from re-opening everything.
_COLLAPSE = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const shut = () => [...document.querySelectorAll("[data-collapsed='true']")].map((s) => s.getAttribute("data-section")).sort();
  if (HAND) document.querySelector(`[data-collapse="${HAND}"]`).click();
  // UX-1375: read y once scroll anchoring stops moving it, not after a fixed second.
  scrollTo(0, 3000);
  let y = -1;
  for (let still = 0, tries = 0; still < 4 && tries < 80; tries++) {
    await wait(250);
    still = scrollY === y ? still + 1 : 0;
    y = scrollY;
  }
  const before = shut();
  document.querySelector("[data-all='true']").click();
  await wait(1500);
  const during = shut().length;
  await new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 1500), { once: true });
    history.back();
  });
  return { y, before, during, after: shut(), back: scrollY };
})()
"""


@pytest.fixture(scope="module")
def big():
    return pages.two_plane_uri(("--layers", "20", "--width", "60"))


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


@needs_browser
@pytest.mark.parametrize("width,height", [(1440, 900), (390, 844)])
@pytest.mark.parametrize("hand", ["", "elements"])
def test_back_after_collapse_all_reopens_what_it_folded(browser, big, hand, width, height):
    got = browser.measure(big, _COLLAPSE.replace("HAND", f'"{hand}"'), width=width, height=height)
    assert got["before"] == ([hand] if hand else []), got
    assert got["during"] > 1, got
    assert got["after"] == got["before"], got
    # `UX-4494`, `UX-4625`: the landed page is 1,850 px with its findings folded, so its foot is nearer than 3,000.
    # `UX-4633`: 861 px of scroll at 1440, with the findings in their chapters.
    assert got["y"] >= 800 and abs(got["back"] - got["y"]) <= 1, got
