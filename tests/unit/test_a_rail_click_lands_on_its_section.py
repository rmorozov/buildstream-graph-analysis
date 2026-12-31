"""UX-670: a rail click into a folded chapter lands on its section.

`content-visibility: auto` (`UX-399`) estimates the height of a folded
chapter's unrendered sections. The scroll that follows the fold opening
runs against the estimate, and the reader arrives somewhere else.
Measured on `macro_micro`, exported and booted at 1440x900, one fresh
load per link, section top against the 104 px a correct landing gives:

```text
whatif                -736     perfetto-questions    -576
restructuring         -317     critical_path_detail  +673
```

Both directions, so it is not an offset anyone could subtract.
`revealAndLand` opens the chapter and lands again as later frames
settle, after the real height is in - three, since `UX-668`.

The six sections at the document's end land where the page runs out of
scroll, not under the header: that is the page's height, not this
defect, and the split below is asserted rather than allowed for.

`UX-4654`: the side list names the questions and the sections are a link's: every section and fold
in a folded question is pressed as a link the page was given, so a pasted link is what is held.

UX-722: two rail sub-entries do not name a section at all - `nav.js`
names a fold (`<details class="map">`) too, and both
`restructuring--edges` and `restructuring--projection` sit in a `<td>`
of a table whose `overflow-x: auto` (`main table`, UX-254) makes it a
scroll container. `node.scrollIntoView()` aligned *that* ancestor to
the viewport top - nothing to actually scroll, so the alignment was
free - and the document scroll that followed ran against the rect it
had already touched: 44 px, same as before this file's own fix.
Wrapping the table changes which element that scroll container is and
not the outcome (measured: still ~50 px) - any `overflow-x: auto`
ancestor, table or wrapper, is one to `scrollIntoView`. `revealAndLand`
computes the document scroll itself, from the rect and
`scroll-margin-top`, so no ancestor's scroll runs at all.
"""

import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: How far below the viewport top a correct landing may sit.
#: `scroll-margin-top` is `--head + .5rem`, read per-measurement below
#: rather than pasted here - `UX-668` moved it once already.
SLACK_PX = 20

#: Every section, not an element's card, in a question that is **folded on a fresh load**. Read from the
#: page rather than listed: a list goes stale the round a question's contents move.
_FOLDED = r"""
(() => [...document.querySelectorAll("section.chapter[data-open='false'] section[data-section][id]")]
   .filter((t) => !t.closest("section[data-element]") && !t.closest("details:not([open])"))
   .map((t) => t.id))()
"""

#: One click, on a page that has just loaded. `fromEnd` is what tells a
#: miss from a section the page cannot scroll any further towards.
_CLICK = (
    r"""
(async () => {
  const wait = (n) => new Promise((r) => {
    let i = 0;
    const step = () => (++i >= n ? r() : requestAnimationFrame(step));
    requestAnimationFrame(step);
  });
  const head = Math.round(
    document.querySelector("header").getBoundingClientRect().height);
  __LINK__
  linkTo("__ID__").click();
  await wait(6);
  const target = document.getElementById("__ID__");
  const max = document.documentElement.scrollHeight - window.innerHeight;
  return {id: "__ID__", head,
          top: Math.round(target.getBoundingClientRect().top),
          // `scrollHeight` is a whole number and the page's height is not: a pixel from the end is the end.
          fromEnd: max - window.scrollY <= 1 ? 0 : Math.round(max - window.scrollY)};
})()
"""
).replace("__LINK__", pages.LINK_JS)

#: `UX-800`: `--head` is what `revealAndLand`'s landing math reads for
#: the sticky header's height (`scroll-margin-top: calc(var(--head) +
#: .5rem)`, `style.css:266`); raising it 4rem simulates a taller
#: header without editing the fixture's own markup. The pass criterion
#: is the target's own `scroll-margin-top`, not a re-measured band -
#: the band in `TestARailClickLandsUnderTheHeader` is only valid at
#: the current `--head`.
#: A literal px value, not `calc(var(--head) + 4rem)`: the same
#: selector already sets `--head`, and a custom property that refers
#: to itself is guaranteed-invalid - `--head` came back `""` and the
#: margin below read `0px` before this was a literal.
_RAISE_HEAD = r"""
  const remPx = parseFloat(getComputedStyle(document.documentElement).fontSize);
  const base = getComputedStyle(document.body).getPropertyValue("--head").trim();
  const basePx = base.endsWith("rem") ? parseFloat(base) * remPx : parseFloat(base);
  document.head.insertAdjacentHTML("beforeend",
    `<style>body[data-has-toc]{--head:${basePx + 4 * remPx}px}</style>`);
"""

_CLICK_TALL = (
    _CLICK.replace(
        "(async () => {",
        "(async () => {" + _RAISE_HEAD,
    )
    .replace(
        "const max = document.documentElement.scrollHeight - window.innerHeight;",
        """const margin = parseFloat(
    getComputedStyle(target).scrollMarginTop) || 0;
  const max = document.documentElement.scrollHeight - window.innerHeight;""",
    )
    .replace(
        "return {id: \"__ID__\", head,",
        "return {id: \"__ID__\", head, margin,",
    )
)


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def landings(browser, tmp_path_factory):
    """One fresh load per link. **Not one load driven many times**: the
    first click renders the chapter, and a rendered chapter has a real
    height, so the second link would be measured against the fix rather
    than the defect."""
    into = tmp_path_factory.mktemp("u670")
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], into)
    ids = browser.measure(uri, _FOLDED, 1440, 900)
    return [browser.measure(uri, _CLICK.replace("__ID__", one), 1440, 900) for one in ids]


#: `UX-722`: every named fold in a question's own section - a link is not only ever a way into a section.
_FOLDS = r"""
(() => [...document.querySelectorAll("section.chapter section[data-section] details.map[id]")]
   .filter((t) => !t.closest("section[data-element]"))
   .map((t) => t.id))()
"""


@pytest.fixture(scope="module")
def fold_landings(browser, tmp_path_factory):
    """Same method as `landings`, a fresh load per fold rather than per
    section - the two are a different DOM shape (`<details>` in a
    table cell, not `<section>` in a chapter) and neither fixture
    stands in for the other."""
    into = tmp_path_factory.mktemp("u722")
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], into)
    ids = browser.measure(uri, _FOLDS, 1440, 900)
    return [browser.measure(uri, _CLICK.replace("__ID__", one), 1440, 900) for one in ids]


@pytest.fixture(scope="module")
def tall_landings(browser, tmp_path_factory):
    """`UX-800`: `landings`, under a header 4rem taller (`_CLICK_TALL`)."""
    into = tmp_path_factory.mktemp("u800")
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], into)
    ids = browser.measure(uri, _FOLDED, 1440, 900)
    return [browser.measure(uri, _CLICK_TALL.replace("__ID__", one), 1440, 900) for one in ids]


@pytest.fixture(scope="module")
def tall_fold_landings(browser, tmp_path_factory):
    """`UX-800`: `fold_landings`, under a header 4rem taller."""
    into = tmp_path_factory.mktemp("u800fold")
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], into)
    ids = browser.measure(uri, _FOLDS, 1440, 900)
    return [browser.measure(uri, _CLICK_TALL.replace("__ID__", one), 1440, 900) for one in ids]


class TestTheEntryPointsLandRatherThanScroll:
    def test_every_way_in_goes_through_the_settle(self):
        """The rail, the jump box, a pasted `#anchor`, `popstate`'s
        re-landing (`UX-1171`) and a card's "Also in" row (`UX-1196`)
        are five callers of one helper. A site
        left on `revealChapter` scrolls
        against the estimate and this file cannot see it: the rail is
        the only one it drives."""
        app = (REPO / "bga" / "viewer" / "app.js").read_text()
        assert "revealChapter" not in app
        assert app.count("revealAndLand") == 5

    def test_the_helper_lands_now_and_again_once_the_rect_settles(self):
        """Both, and the source is where it is asserted: the browser
        clauses below cannot tell the landings apart on this fixture,
        because the rail link's own anchor scroll supplies the first.
        The jump box has no such scroll, and one frame lands 6 of 61 -
        worse than none - so neither half is spare. `UX-800`: a count
        of frames needed hand-retuning every time the header grew
        (`UX-668`, two to three) - the wait it stood in for, two
        consecutive equal reads of the target's rect, does not, and a
        bare frame count cannot reappear as its cap."""
        text = (REPO / "bga" / "viewer" / "chapters.js").read_text()
        body = text[text.index("export function revealAndLand(") :]
        body = body[: body.index("\n}\n")]
        assert "\n  land();\n" in body
        assert "frame(() => frame(() => frame(land)))" not in body
        assert "getBoundingClientRect().top" in body
        assert "cur === prev" in body
        assert "LAND_SETTLE_FRAME_CAP" in body
        assert "seen >= LAND_SETTLE_FRAME_CAP" in body
        const_line = next(line for line in text.splitlines() if "LAND_SETTLE_FRAME_CAP =" in line)
        assert const_line.rstrip().split("=")[1].strip().rstrip(";").isdigit()

    def test_the_landing_is_computed_not_delegated(self):
        """`UX-722`: `scrollIntoView` aligns the nearest scroll
        container - a wide table or its wrapper alike - to the
        viewport top, which is free when there is nothing to scroll
        and wrong regardless. The document scroll is computed from the
        rect and the node's own `scroll-margin-top` instead."""
        text = (REPO / "bga" / "viewer" / "chapters.js").read_text()
        body = text[text.index("export function revealAndLand(") :]
        body = body[: body.index("\n}\n")]
        assert "scrollIntoView" not in body
        assert "getBoundingClientRect" in body
        assert "scrollMarginTop" in body


@needs_browser
class TestARailClickLandsUnderTheHeader:
    def test_every_link_lands_or_runs_out_of_page(self, landings):
        missed = [row for row in landings if not (0 <= row["top"] <= row["head"] + SLACK_PX) and row["fromEnd"] != 0]
        assert missed == [], (
            f"{len(missed)} of {len(landings)} rail links land away from "
            f"the section they name, and the page had somewhere left to "
            f"scroll: {missed}"
        )

    def test_the_split_is_the_one_measured(self, landings):
        """Pasted, so the escape cannot quietly grow. 61 folded section
        links on `macro_micro`: 56 land under the header, and the 5 in
        the identity block at the foot of the page are where the
        document ends. `UX-1031` described `targets` and `contracts`,
        and the `?` door each drew made the foot 51px taller: 55/6 ->
        56/5, `run_instance` landing at 60 with 30px left below it.
        `UX-1151`'s `cpu_time` lead (+39 px) lands it too: 57/4, 31px left.
        Round 155: `UX-1156`'s dropped repeats shorten the foot; `cpu_time`
        lands at 89 again, 56/5 (3 runs alike). `UX-1254`'s `agent_sizing` adds
        one link that lands under the header: 62, 57/5. `UX-2440`'s longer `cpu_time` lead lands it: 58/4.
        `UX-4483` folds `overview` into the time chapter, one more link that lands: 63, 59/4.
        `UX-4486`: the cards are rows, so the last two of them now stand where the page ends: 63, 57/6.
        `UX-4490`, `UX-4491`: ten rows and one-line sections shorten the foot, and `cpu_time` lands at 118: 56/7.
        `UX-4495`, `UX-4496`: one line a block shortens the foot again, and the two pickers of fixes are one: 62, 49/13.
        `UX-4622`, `UX-4623`: a part of a question left the rail and the foot is rows: 34, 25/9.
        `UX-4624`, `UX-4626`: the figures behind the plan and the path left the rail too: 28, 19/9.
        `UX-4633`, `UX-4635`: the findings are in five chapters and the run's identity under its checks: 27, 21/6.
        `UX-4658`, `UX-4659`, `UX-4660`: three questions are rows of one line, so more of them stand where the page ends: 27, 14/13.
        `UX-4652`: a few pixels of the foot are the font's, so what is held is who may escape, and that nobody joins them."""
        at_end = {row["id"] for row in landings if row["fromEnd"] == 0}
        assert len(landings) >= 20, len(landings)
        assert at_end <= {
            "also-believe",
            "also-machine",
            "also-time",
            "cache",
            "confidence",
            "latent_heavies",
            "nothing-elements",
            "peak_memory",
            "remote-execution",
            "run_instance",
            "serialization_point_risks",
            "utilization_envelope",
        }, sorted(at_end)

    #: `scroll-margin-top` is `--head + .5rem`. `UX-828` shrank the
    #: header (the path and the version line left it) and `--head` with
    #: it, 7rem -> 3.25rem, so the landing moved 119-121 -> 59-60. A set
    #: equality was this clause's first form and it went red in the
    #: suite for that pixel, so the band is +-3 and stated.
    #: `UX-2927`: the 46 px header itself and the 8 px gap; the constant had read 52.
    #: `UX-4654`: 48 px of header with the tools in it, and the same gap.
    BAND = (55, 59)

    def test_the_landing_is_the_header_and_not_merely_close(self, landings):
        """A narrow band, not "somewhere near the top" - which is what
        the -317 and +673 above would also satisfy against a loose
        bound. Four pixels wide against a 900 px viewport."""
        low, high = self.BAND
        tops = sorted({row["top"] for row in landings if row["fromEnd"] != 0})
        assert tops and low <= min(tops) and max(tops) <= high, tops


@needs_browser
class TestARailClickIntoAFoldLandsUnderTheHeader:
    """`UX-722`: `restructuring--edges` and `restructuring--projection`,
    measured on `macro_micro` at 1440x900 before this item's fix:

    ```text
    restructuring--edges        44 px   fromEnd 895
    restructuring--projection   44 px   fromEnd 895
    restructuring               104 px  fromEnd 1042   (the control)
    ```

    Both sit in a `<td>` of the `restructuring` table, whose
    `overflow-x: auto` (UX-254) makes it a scroll container between the
    fold and the document.
    """

    def test_every_fold_link_lands_or_runs_out_of_page(self, fold_landings):
        assert fold_landings, "no rail link targets a fold on this fixture"
        missed = [
            row for row in fold_landings if not (0 <= row["top"] <= row["head"] + SLACK_PX) and row["fromEnd"] != 0
        ]
        assert missed == [], (
            f"{len(missed)} of {len(fold_landings)} fold links land away "
            f"from the fold they name, and the page had somewhere left to "
            f"scroll: {missed}"
        )

    def test_the_two_known_folds_are_the_ones_measured(self, fold_landings):
        """Pasted, so another fold target does not silently join the
        passing set unmeasured. `UX-4622`: the identity section's parts are two more. `UX-4635`: they are under the checks, with the gates' and the figures' own."""
        # `UX-4654`: every named fold of a question is driven, not the eight a section that the side list named.
        assert sorted(row["id"] for row in fold_landings) == [
            "nothing-elements--serialized-pairs",
            "restructuring--edges",
            "restructuring--projection",
            "serialization_point_risks--pinned-elements",
        ]

    def test_the_landing_is_the_header_and_not_merely_close(self, fold_landings):
        low, high = TestARailClickLandsUnderTheHeader.BAND
        tops = sorted({row["top"] for row in fold_landings if row["fromEnd"] != 0})
        assert tops and low <= min(tops) and max(tops) <= high, tops


@needs_browser
class TestARailClickLandsUnderATallerHeader:
    """`UX-800`: the frame count `revealAndLand` used to hardcode was
    hand-retuned every time the header grew (`UX-668`, two to three);
    the settle it replaced that with should track a header it was
    never tuned for, on both fixtures above - `--head` raised 4rem by
    `_CLICK_TALL`, the pass criterion each target's own (now taller)
    `scroll-margin-top`, within `SLACK_PX`."""

    def test_every_link_lands_at_its_own_margin(self, tall_landings):
        missed = [
            row
            for row in tall_landings
            if not row.get("missing") and row["fromEnd"] != 0 and abs(row["top"] - row["margin"]) > SLACK_PX
        ]
        assert missed == [], (
            f"{len(missed)} of {len(tall_landings)} rail links miss their "
            f"own scroll-margin-top by more than {SLACK_PX}px under a "
            f"header 4rem taller: {missed}"
        )

    def test_every_fold_link_lands_at_its_own_margin(self, tall_fold_landings):
        assert tall_fold_landings, "no rail link targets a fold on this fixture"
        missed = [
            row
            for row in tall_fold_landings
            if not row.get("missing") and row["fromEnd"] != 0 and abs(row["top"] - row["margin"]) > SLACK_PX
        ]
        assert missed == [], (
            f"{len(missed)} of {len(tall_fold_landings)} fold links miss "
            f"their own scroll-margin-top by more than {SLACK_PX}px under "
            f"a header 4rem taller: {missed}"
        )


#: A second link pressed while the first landing still settles; it opens a chapter above the first, which moves down.
_TWICE = r"""
(async () => {
  const wait = async (n) => { for (let i = 0; i < n; i += 1) await new Promise((r) => requestAnimationFrame(r)); };
  __LINK__
  const press = (id) => linkTo(id).click();
  await wait(20);
  press(document.querySelector("#restructuring, #graph_metrics").id);
  await wait(__GAP__);
  press("critical_path_detail");
  await wait(60);
  const at = document.getElementById("critical_path_detail");
  return Math.round(at.getBoundingClientRect().top - parseFloat(getComputedStyle(at).scrollMarginTop)) || 0;
})()
"""


@needs_browser
def test_a_second_link_ends_the_first_landing(browser, tmp_path):
    """`UX-4486`: the first landing settled again after the second and took the page back."""
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path)
    off = {
        gap: browser.measure(uri, _TWICE.replace("__GAP__", str(gap)).replace("__LINK__", pages.LINK_JS), 1440, 900)
        for gap in (0, 1, 2, 3)
    }
    assert {gap: px for gap, px in off.items() if abs(px) > 2} == {}
