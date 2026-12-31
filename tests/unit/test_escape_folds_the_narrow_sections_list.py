"""UX-998 (round 169, walk seed 4): Escape leaves what the keyboard opened, and focus returns to the control that opened it.

Styleguide §4c. `UX-4654`: the narrow list the reader opened is a select the browser shuts; what the
page itself opens is its menu and the search's answers, at both widths.
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_MENU = r"""(() => { const menu = document.querySelector("#run-menu .row-menu"); menu.querySelector("summary").focus(); menu.open = true;
  if (START === "item") menu.querySelector(".menu-list button").focus(); return null; })()"""
_SEARCH = r"""(() => { const box = document.getElementById("jump"); box.focus(); box.value = "b";
  box.dispatchEvent(new Event("input", { bubbles: true })); return null; })()"""
_READ = r"""(() => ({ open: document.querySelector("#run-menu .row-menu").open, answers: document.querySelectorAll(".jump-hits li").length,
  typed: document.getElementById("jump").value, focus: [document.activeElement.tagName, document.activeElement.id, Boolean(document.activeElement.closest("#run-menu"))] }))()"""


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    return pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path_factory.mktemp("escape-rail"))


@pytest.fixture(scope="module")
def browser():
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        yield opened


def _journey(browser, page, opener, width):
    steps = [{"wait": 100}, {"read": opener}, {"read": _READ}, {"key": "Escape"}, {"read": _READ}]
    return browser.journey(page, steps, width, 844)[-2:]


@needs_browser
@pytest.mark.parametrize("width", [390, 1440])
@pytest.mark.parametrize("start", ["summary", "item"])
def test_escape_shuts_the_menu_and_focuses_its_button(browser, page, start, width):
    opened, after = _journey(browser, page, _MENU.replace("START", f'"{start}"'), width)
    assert opened["open"] is True, opened
    assert after["open"] is False and after["focus"] == ["SUMMARY", "", True], after


@needs_browser
@pytest.mark.parametrize("width", [390, 1440])
def test_escape_clears_the_search_and_stays_in_it(browser, page, width):
    opened, after = _journey(browser, page, _SEARCH, width)
    assert opened["answers"] > 0, opened
    assert (after["answers"], after["typed"], after["focus"][1]) == (0, "", "jump"), after
