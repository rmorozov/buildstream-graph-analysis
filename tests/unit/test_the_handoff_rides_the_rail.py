"""UX-397 (styleguide §6b): the Perfetto handoff is in reach wherever the reader is, not a header that scrolled away.

The decision to open the trace is made at a finding, screens down. `UX-4654`: the group moved from the
side list to the page's menu, whose button is in the part of the header that stays, at both widths.

**The whole group moves, not the button**: `UX-282`'s rule is that the fallback is not below the button
that fails and `UX-317`'s that a control's explanation lives with it, so `#actions-group` is one node.
"""

import pathlib
import sys
import threading
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

#: Scroll to the end of the document, open the menu and ask where the handoff is.
_AT_THE_BOTTOM = """(async () => {
  const settle = () => new Promise((go) => setTimeout(go, 300));
  const group = document.getElementById("actions-group"), menu = group?.closest("header .row-menu");
  if (!menu) return { found: false };
  // `UX-4652`: the landed page is under two screens in one of the two fonts, so the end is that of every chapter open.
  for (const one of document.querySelectorAll("section.chapter[data-open]")) one.setAttribute("data-open", "true");
  window.scrollTo({ top: document.body.scrollHeight, behavior: "instant" });
  await settle();
  const button = menu.querySelector("summary"), at = button.getBoundingClientRect();
  const reach = at.top >= 0 && button.contains(document.elementFromPoint(at.left + at.width / 2, at.top + at.height / 2));
  // An export has no server behind the trace, so its group is empty; the seat is what is measured.
  document.getElementById("actions").hidden = false;
  button.click();
  await settle();
  const box = document.getElementById("perfetto").getBoundingClientRect();
  return { found: true, reach, height: innerHeight, scrolled: scrollY, pageHeight: document.body.scrollHeight,
    inViewport: box.height > 0 && box.top >= 0 && box.bottom <= innerHeight && box.left >= 0 && box.right <= innerWidth,
    carries: ["actions", "actions-fallback", "actions-download"].filter((id) => group.querySelector(`#${id}`)) };
})()"""

#: Served, where the button is not hidden: an export has no server
#: behind the trace, so `UX-194`'s rule keeps the control undrawn
#: there and only a served page can be asked whether it opens.
_SERVED = """(() => {
  const group = document.getElementById("actions-group");
  const button = document.getElementById("perfetto");
  return {
    inMenu: Boolean(group?.closest("header .row-menu .menu-list")),
    offered: Boolean(button) && !document.getElementById("actions").hidden,
    label: button?.textContent ?? "",
  };
})()"""


@pytest.fixture(scope="module")
def at_the_bottom(tmp_path_factory):
    if find_chrome() is None:
        pytest.skip(NO_BROWSER)
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("handoff"))
    with Browser(find_chrome()) as browser:
        return {width: browser.measure(uri, _AT_THE_BOTTOM, width, 600) for width in (1440, 390)}


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    """The same page with a server behind it, so the button is drawn."""
    if find_chrome() is None:
        pytest.skip(NO_BROWSER)
    from tools.bga_view import payloads, serve

    # `UX-358`'s two-plane snapshot, not `macro_micro`: the button is
    # offered only where a timeline could exist, and that is the one
    # committed capture whose trace carries both planes. Asking
    # `macro_micro` gives a page with the control correctly undrawn,
    # which measures `UX-194` rather than this item.
    into = tmp_path_factory.mktemp("handoff-served")
    run = pages.two_plane_snapshot(into)
    httpd, url = serve(str(run), port=0, documents=dict(payloads(str(run))))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    time.sleep(0.3)
    try:
        with Browser(find_chrome()) as browser:
            return browser.measure(url, _SERVED, 1440, 900)
    finally:
        httpd.shutdown()


@pytest.mark.skipif(find_chrome() is None, reason=NO_BROWSER)
@pytest.mark.parametrize("width", [1440, 390])
class TestItIsReachableFromTheLastScreen:
    def test_it_is_still_on_screen_at_the_bottom_of_the_report(self, at_the_bottom, width):
        """The Falsification, as written: two screens down, the control is where it was at the top."""
        seen = at_the_bottom[width]
        assert seen["found"], "the handoff group is not in the page's menu"
        assert seen["pageHeight"] > 2 * seen["height"] and seen["scrolled"] > 0, seen
        assert seen["reach"], "the menu's button scrolled away with the header"
        assert seen["inViewport"], seen

    def test_the_fallback_travelled_with_it(self, at_the_bottom, width):
        """`UX-282`: the fallback is not below the button that fails."""
        assert at_the_bottom[width]["carries"] == ["actions", "actions-fallback", "actions-download"]


@pytest.mark.skipif(find_chrome() is None, reason=NO_BROWSER)
class TestServedItStillOpensTheTrace:
    """An export draws no button - there is no server behind the trace,
    and `UX-194`'s rule is that an affordance whose precondition is
    absent is not drawn as a dead one. So "and still opens the trace"
    is asked of the page that has one."""

    def test_the_button_is_offered_and_in_the_menu(self, served):
        assert served["inMenu"], served
        assert served["offered"], (
            "the served page no longer offers the handoff at all, so its position is not what this file is measuring"
        )
        assert "Perfetto" in served["label"], served["label"]
