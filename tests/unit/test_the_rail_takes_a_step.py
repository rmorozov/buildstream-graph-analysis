"""UX-393: a step to the next question, or back, without the pointer going to the side list.

`UX-4654`: the step was three buttons over seventy section links; it is `[` and `]` over the
questions the side list names, and the top is the list's first row.

The order is the list's, and "here" is `UX-399`'s mark, so the step and the list cannot disagree.
The mark an `IntersectionObserver` writes is late, so a step that only read it moved once and stood
still: `test_two_presses_move_two_questions` holds that.
"""

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

needs_browser = pytest.mark.skipif(find_chrome() is None, reason=NO_BROWSER)

#: Walking the whole order and back, in one load, with no wait between presses.
_WALK = """(() => {
  const rows = () => [...document.querySelectorAll("nav.toc li[data-chapter]")];
  const here = () => document.querySelector("nav.toc li[data-current]")?.dataset.chapter ?? null;
  const press = (key, times = 1, on = document.body) => Array.from({ length: times }, () => {
    on.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
    return here();
  });
  const order = rows().map((row) => row.dataset.chapter);
  const out = { order, drawn: [...document.querySelectorAll("section.chapter")].map((box) => box.dataset.chapter), start: here() };
  out.forward = press("]", 3);
  out.open = document.querySelector(`section.chapter[data-chapter="${here()}"]`).dataset.open;
  out.back = press("[", 2);
  out.last = press("]", order.length + 5).at(-1);
  out.first = press("[", order.length + 5).at(-1);
  press("]");
  const box = document.getElementById("jump");
  box.focus();
  out.typing = [here(), press("]", 1, box)[0]];
  box.blur();
  // `UX-592`: no mark at all: a step on goes to the first question.
  for (const row of rows()) row.removeAttribute("data-current");
  out.cold = press("]", 2);
  return out;
})()"""

_TOP = """(async () => {
  const settle = () => new Promise((go) => setTimeout(go, 200));
  document.querySelector("nav.toc li:last-child button").click();
  await settle();
  const down = window.scrollY;
  document.querySelector("nav.toc li button").click();
  for (let i = 0; i < 40 && window.scrollY > 0; i++) await settle();
  return { down, after: window.scrollY };
})()"""

#: `UX-535`: every row of the list, and every choice of the phone's select, names one place.
_LABELS = """(() => {
  const twice = (names) => names.filter((name, at) => names.indexOf(name) !== at);
  const rows = [...document.querySelectorAll("nav.toc [data-toc-chapter]")], select = [...document.querySelectorAll("#go-to option")];
  return { entries: rows.length, twice: twice(rows.map((row) => row.textContent.trim())),
    pairs: rows.map((row, at) => [row.dataset.tocChapter, select[at]?.value]) };
})()"""


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    if find_chrome() is None:
        pytest.skip(NO_BROWSER)
    booted = pages.pages(tmp_path_factory, "stepper")
    with Browser(find_chrome()) as browser:
        return {
            label: {
                name: browser.measure(uri, drive, 1440, 900)
                for name, drive in (("walk", _WALK), ("top", _TOP), ("labels", _LABELS))
            }
            for label, uri in booted.items()
        }


@needs_browser
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestTheStepFollowsTheListsOrder:
    def test_the_list_is_the_page_s_order(self, got, label):
        walk = got[label]["walk"]
        assert walk["order"] == walk["drawn"] and len(walk["order"]) >= 5, walk
        assert walk["start"] == walk["order"][0], walk

    def test_two_presses_move_two_questions(self, got, label):
        """The mark is late, so a step that read only it would name one question three times."""
        walk = got[label]["walk"]
        assert walk["forward"] == walk["order"][1:4], walk
        assert walk["open"] == "true", "a step landed on a shut question"

    def test_previous_walks_back(self, got, label):
        walk = got[label]["walk"]
        assert walk["back"] == [walk["order"][2], walk["order"][1]], walk

    def test_a_step_past_an_end_stops(self, got, label):
        """Clamped, not wrapped: a reader at the end has not asked to start again."""
        walk = got[label]["walk"]
        assert (walk["last"], walk["first"]) == (walk["order"][-1], walk["order"][0]), walk

    def test_a_step_from_no_mark_is_the_first_question(self, got, label):
        walk = got[label]["walk"]
        assert walk["cold"] == walk["order"][:2], walk

    def test_a_key_typed_in_the_search_is_a_letter(self, got, label):
        before, after = got[label]["walk"]["typing"]
        assert before == after == got[label]["walk"]["order"][1]

    def test_the_first_row_goes_back_to_the_top(self, got, label):
        top = got[label]["top"]
        assert top["down"] > 0 and top["after"] == 0, top

    def test_no_label_points_two_ways(self, got, label):
        labels = got[label]["labels"]
        assert labels["entries"] >= 5 and labels["twice"] == [], labels
        assert all(row == choice for row, choice in labels["pairs"]), labels
