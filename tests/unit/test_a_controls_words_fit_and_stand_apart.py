"""`UX-2941`, styleguide §1d: a copy button holds its words on a phone, and a note stands off its button."""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
pytestmark = [pytest.mark.skipif(chrome is None, reason=NO_BROWSER), pytest.mark.medium]

READ = """
(() => {
  document.querySelectorAll("details").forEach((fold) => { fold.open = true; });
  const row = document.querySelector(".finding .step-command");
  row.querySelector("code").textContent = "bga whatif --drop-edge components/doxygen.bst components/libxml2.bst RUN";
  const button = row.querySelector("button");
  row.insertAdjacentHTML("afterend", `<p>${button.outerHTML}<span class="muted query-needs">no process rows</span></p>`);
  const note = row.nextElementSibling.querySelector(".query-needs");
  const beside = note.previousElementSibling.getBoundingClientRect();
  return { shown: button.offsetParent !== null, over: button.scrollWidth - button.clientWidth,
           gap: note.getBoundingClientRect().left - beside.right + parseFloat(getComputedStyle(note).paddingLeft) };
})()
"""


@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    uri = pages.export_uri("tests/fixtures/macro_micro/run", tmp_path_factory.mktemp("words"))
    with Browser(chrome) as opened:
        yield opened.measure(uri, READ, width=390, height=844, coarse=True)


def test_a_long_command_does_not_squeeze_its_button(seen):
    assert seen["shown"] and seen["over"] <= 0, seen


def test_a_note_does_not_touch_the_button_before_it(seen):
    assert seen["gap"] >= 6, seen
