"""UX-998 (round 169, walk seed 4): Forward after two Back steps puts the anchor where it was left.

Styleguide §4c: a traversal returns the reader to the place they read.
Walk seed 4 read `scrollY` 8218 vs 7952; measured on `macro_micro`, the
anchor holds to 0.9 px while `scrollY` moves 645 px (1440) and
233 px (390): a later entry opened content above it. No drift.
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: Press link A, read 400 px into it, press B; Back, Back, Forward.
_DRIVE = r"""
(async () => {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const pop = (go) => new Promise((done) => {
    addEventListener("popstate", () => setTimeout(done, 1200), { once: true });
    go();
  });
  await wait(800);
  const top = () => document.getElementById(A.slice(1)).getBoundingClientRect().top;
  __LINK__
  const press = (href) => linkTo(href.slice(1)).click();
  press(A);
  await wait(900);
  scrollBy(0, 400);
  await wait(1500);
  const left = { y: scrollY, at: top() };
  press(B);
  await wait(900);
  // `UX-4624`, `UX-4631`: no block above an anchor changes its height by itself any more.
  if (GROWN) document.querySelector(".decision").style.paddingBottom = `${GROWN}px`;
  await pop(() => history.back());
  await pop(() => history.back());
  await pop(() => history.forward());
  return { left, forward: { y: scrollY, at: top() } };
})()
""".replace("__LINK__", pages.LINK_JS)


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    return pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("forward"))


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


#: Measured fresh: scrollY moved 645 px (1440) and 233 px (390); the anchor held to 0.9 px.
#: From UX-1357 on nothing above `#latent_heavies` reflows before Forward, so 1440 reads `#binary_cost`.
#: From UX-4484 on `#element_join_coverage` moves 44 px at 390, so 390 reads `#cpu_time`, which moves 649.
#: From UX-4488 on `#cpu_time` holds still at 390, so 390 read `#binary_cost`, which moves 411 in Inter and 0 in DejaVu Sans;
#: `#capacity_recommendation` moves 881 and 832.
#: From UX-4495 on both of those hold still; `#by_binary` moves 1,031 at 1440 and 588 at 390.
#: From UX-4622 on `#by_binary` is a part of `#binary_cost`, which moves 1,031 at 1440.
#: From UX-4658 on `#binary_cost` is a table of the figures, and its question is `#by_binary`.
#: From UX-4624 on nothing above any anchor moves at 1440, so the findings grow 300 px there; from UX-4631 on, at 390 too.
CASES = {
    "1440": ("#by_binary", "#restructuring--edges", 1440, 900),
    "390": ("#by_binary", "#restructuring--edges", 390, 844),
}


def _driven(a, b, grown=0):
    drive = _DRIVE.replace("GROWN", str(grown)).replace("A.slice", f'"{a}".slice')
    return drive.replace("press(A)", f'press("{a}")').replace("press(B)", f'press("{b}")')


@needs_browser
@pytest.mark.parametrize("case", sorted(CASES))
def test_forward_puts_the_anchor_back_at_its_offset(browser, page, case):
    a, b, width, height = CASES[case]
    got = browser.measure(page, _driven(a, b, 300), width=width, height=height)
    # The layout above the anchor changed, so a restored scrollY alone would land elsewhere.
    assert abs(got["forward"]["y"] - got["left"]["y"]) > 100, got
    assert abs(got["forward"]["at"] - got["left"]["at"]) <= 2, got


@needs_browser
@pytest.mark.parametrize("anchor", ["#by_binary", "#capacity_recommendation"])
def test_forward_holds_the_offset_while_a_block_below_the_anchor_settles(browser, page, anchor):
    """The anchor stands above the view and the block between them is drawn after the landing:
    the view moved with it, 459 and 580 px, and the landing took that for the reader's own scroll."""
    got = browser.measure(page, _driven(anchor, "#restructuring--edges"), width=1440, height=900)
    assert got["left"]["at"] < 0, got
    assert abs(got["forward"]["at"] - got["left"]["at"]) <= 2, got
