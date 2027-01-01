"""`UX-4657`: an opened element says in one line what became of it, then what ran beside what a change to it does.

What it needs and what needs it stood behind a fold, and its marks were three buttons (styleguide §3v).
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()

_READ = r"""
(async () => {
  const frames = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((d) => requestAnimationFrame(d)); };
  await frames(10);
  document.querySelector('section.chapter[data-chapter="elements"] [data-chapter-open]').click();
  await frames(4);
  const drawn = document.querySelectorAll("section[data-element]").length;
  const table = document.querySelector('#elements table[data-table="elements"]');
  const nearOf = (card, key) => { const held = card.querySelector(`[data-role="if-changed"] [data-list="${key}"]`);
      return held && { named: [...held.querySelectorAll("a[data-raw]")].map((a) => a.dataset.raw), more: Number(held.querySelector("[data-more]")?.dataset.more ?? 0), seen: [...held.querySelectorAll("a[data-raw]")].every((a) => a.checkVisibility()) }; };
  const cards = [];
  for (const uid of [...table.tBodies[0].rows].filter((tr) => tr.dataset.element).map((tr) => tr.dataset.element).slice(0, 8)) {
    const press = () => [...table.tBodies[0].rows].find((tr) => tr.dataset.element === uid).querySelector('td[data-column="element"]').click();
    press();
    await frames(4);
    const card = document.querySelector(`section[data-element="${uid}"]`), body = card.querySelector(".element-row");
    const near = (key) => nearOf(card, key);
    const programs = [...card.querySelectorAll('[data-role="what-ran"] [data-program]')].map((one) => Number(one.dataset.cpuUs));
    const sides = [...card.querySelectorAll(".element-sides > *")].map((one) => one.getBoundingClientRect());
    cards.push({ uid, first: [...body.children].find((one) => one.tagName !== "SUMMARY").dataset.role, verdict: card.querySelector('[data-role="verdict"]').textContent,
      needs: near("direct"), by: near("dependents"), rebuilds: Number(card.querySelector("[data-rebuilds]")?.dataset.rebuilds ?? -1), programs,
      beside: sides.length === 2 ? sides[0].top === sides[1].top : null, folds: [...card.querySelectorAll("details details")].filter((one) => one.open).length,
      wide: body.scrollWidth - body.clientWidth });
    press();
    await frames(2);
  }
  const uid = cards[0].uid, mark = document.querySelector(`select[data-mark-element="${uid}"]`);
  const pick = async (value) => { mark.value = value; mark.dispatchEvent(new Event("change", { bubbles: true })); await frames(2); return [mark.value, document.querySelector("[data-role=mark-summary]")?.textContent ?? null, location.hash.length > 1]; };
  const marks = { set: await pick("done"), other: await pick("aside"), none: await pick("") };
  const only = document.querySelector(`[data-focus-element="${uid}"]`);
  only.click(); await frames(4);
  const focused = [only.getAttribute("aria-pressed"), Boolean(document.querySelector("[data-role=focus-bar]"))];
  // One the page draws no card for until a link asks: it says where else it is named as a drawn one does.
  const late = [...document.querySelectorAll("[data-element]")].map((one) => one.dataset.element).find((one) => !document.querySelector(`section[data-element="${one}"]`));
  location.hash = `#element-${late.replace(/[^\w-]+/g, "-")}`;
  await new Promise((done) => setTimeout(done, 600));
  const built = document.querySelector(`section[data-element="${late}"]`);
  const named = [...built.querySelectorAll("a[data-where]")].map((a) => [a.textContent, Boolean(document.getElementById(a.dataset.where))]);
  // And the one every other needs, whose list is longer than a card.
  location.hash = "#element-toolchain-bst";
  await new Promise((done) => setTimeout(done, 600));
  const long = nearOf(document.querySelector('section[data-element="toolchain.bst"]'), "dependents");
  return { long, late: { demand: built.dataset.onDemand, named }, drawn, cards, marks, focused, copies: document.querySelector(`section[data-element="${uid}"] [data-copy]`).dataset.copy,
    controls: document.querySelector(`section[data-element="${uid}"] .element-controls`).children.length };
})()
"""


@pytest.fixture(scope="module")
def got():
    uri = pages.two_plane_uri(pages.REVIEW_SHAPE)
    said = pages_payload(uri)
    with Browser(chrome) as browser:
        yield said, {w: browser.measure(uri, _READ, w, h) for w, h in ((1440, 900), (390, 844))}


def pages_payload(uri):
    from tests.unit.test_an_element_opens_inside_its_table import payload

    return payload(uri)


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
@pytest.mark.parametrize("width", [1440, 390])
class TestAnOpenedElementSaysWhatBecameOfIt:
    def test_its_first_line_is_what_became_of_it(self, got, width):
        said, seen = got
        built = said["elements"]["element_durations"]
        assert len(seen[width]["cards"]) == 8
        for card in seen[width]["cards"]:
            assert card["first"] == "verdict", card
            lead = ("It took ", "It ran for ") if card["uid"] in built else ("It was not built in this run.",)
            assert card["verdict"].startswith(lead) or " of its " in card["verdict"], card["verdict"]

    def test_what_it_needs_and_what_needs_it_are_in_sight(self, got, width):
        said, seen = got
        fans = said["elements"]["fan_in"]
        for card in seen[width]["cards"]:
            fan = fans[card["uid"]]
            for held, names, count in (
                (card["needs"], fan["direct"], fan["direct_count"]),
                (card["by"], fan["dependents"], fan["dependent_count"]),
            ):
                if not count:
                    assert held is None, card
                    continue
                assert held["seen"] and held["named"] == names[:12] and len(held["named"]) + held["more"] == count, (
                    card["uid"],
                    held,
                )
            assert card["rebuilds"] == said["elements"]["blast_radius"][card["uid"]]["rebuild_count"], card
            assert card["folds"] == 0 and card["wide"] <= 0, card
        long, fan = seen[width]["long"], fans["toolchain.bst"]
        assert len(long["named"]) == 12 and 12 + long["more"] == fan["dependent_count"], long

    def test_what_ran_stands_beside_it_and_under_it_on_a_phone(self, got, width):
        drawn = [card for card in got[1][width]["cards"] if card["programs"]]
        assert drawn and all(
            card["programs"] == sorted(card["programs"], reverse=True) and len(card["programs"]) <= 4 for card in drawn
        )
        assert {card["beside"] for card in drawn} == {width == 1440}, drawn

    def test_a_mark_is_one_choice_and_can_be_taken_back(self, got, width):
        marks = got[1][width]["marks"]
        assert [marks[one][0] for one in ("set", "other", "none")] == ["done", "aside", ""], marks
        assert (
            marks["set"][1] and marks["other"][1] and marks["set"][1] != marks["other"][1] and marks["none"][1] is None
        ), marks
        assert marks["set"][2], "a mark travels in the link"

    def test_one_built_when_asked_names_where_else_it_stands(self, got, width):
        """Its links were letters of the blocks' names; the twelve drawn at once and the others are one card."""
        seen = got[1][width]
        assert seen["drawn"] == 12 and seen["late"]["demand"] == "true" and seen["late"]["named"], seen["late"]
        assert all(len(name) > 3 and there for name, there in seen["late"]["named"]), seen["late"]

    def test_its_controls_are_three_and_name_it(self, got, width):
        seen = got[1][width]
        assert seen["controls"] == 3 and seen["focused"] == ["true", True], seen
        assert seen["copies"] == f"bga blast {seen['cards'][0]['uid']} RUN"
