"""UX-399: the browser is the library.

`UX-398` decided no dependency and left the follow-on question: then how
does the page grow? Round 65's answer is that the platform already ships
most of what a table/UI library is adopted for, and the page used none
of it. Two primitives landed:

```text
content-visibility: auto   the platform's virtual scrolling, 0 bytes
IntersectionObserver       the rail learns where the reader is
```

Measured on the fully expanded page - every chapter and fold open, which
is the state a reader who opens the report is in - with the optimisation
forced off and on in the same browser, median of 25 forced reflows:

```text
fixture       DOM nodes    off                     on
scale (1,202)    23,040    70,932 px  25.9 ms      41,669 px   2.2 ms
macro_micro       5,366    48,224 px  12.9 ms      42,777 px   2.3 ms
golden            2,441    23,863 px   6.4 ms      27,214 px   1.9 ms
```

Layout cost stops tracking the document: 6.4 -> 25.9 ms as the run grows
tenfold, against ~2 ms at every size once the browser lays out the
viewport instead of the report.

**Two halves, and they hold each other up.** The volume budget forces
`content-visibility` off before measuring, because `scrollHeight` under
it is an estimate until a section has been rendered once - so a guard
there could no longer notice the optimisation being deleted. This file
is the other half: the shipped stylesheet really carries it, applied
where it pays, and the rail really marks where the reader is.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

#: Milliseconds of forced-reflow time that `content-visibility` must
#: save on the `macro_micro` export. `UX-422`: an absolute quantity,
#: because the ratio this replaced was swamped by a fixed additive term
#: on a loaded runner. Sized at a third of the smallest saving measured
#: on two machines (13.2 ms on CI, 13.5 ms here); the table is in
#: `UX-422`'s task file.
LAYOUT_SAVING_FLOOR_MS = 4.5

STYLE = REPO / "bga/viewer/style.css"
NAV = REPO / "bga/viewer/nav.js"
APP = REPO / "bga/viewer/app.js"
STYLEGUIDE = REPO / "docs/design/styleguide.md"


def stylesheet():
    """The stylesheet with its comments removed.

    Not cosmetic. The first version of these clauses searched the raw
    text, and the mutation that comments the declaration out - which is
    how anyone actually disables a CSS line - left the words in place
    and the clause green. The browser clause below caught it; this one
    was decoration until it stopped reading prose.
    """
    return re.sub(r"/\*.*?\*/", "", STYLE.read_text(encoding="utf-8"), flags=re.S)


class TestTheStylesheetCarriesIt:
    """The half the volume budget can no longer see."""

    def test_content_visibility_is_declared_where_it_pays(self):
        css = stylesheet()
        assert "content-visibility: auto" in css, (
            "styleguide §6c's measurement was taken against a stylesheet "
            "that declares content-visibility; the volume guards force it "
            "off before measuring, so nothing else would notice this "
            "being deleted"
        )
        rule = re.search(
            r"section\.chapter > section\[data-section\](?::not\(\[hidden\][^)]*\))?"
            r"\s*\{[^}]*\}",
            css,
        )
        assert rule and "content-visibility: auto" in rule.group(0), (
            "the optimisation belongs on the sections *inside* a chapter: "
            "a folded chapter is hidden by its own hidden=\"until-found\" "
            "attribute now (`UX-1015`), so the chapter level still has "
            "nothing to skip"
        )

    def test_the_placeholder_size_is_declared_and_remembers(self):
        """`auto` is the load-bearing word.

        Without it every offscreen section keeps the placeholder size
        forever and the scrollbar never converges on the real height.
        """
        css = stylesheet()
        declared = re.search(r"contain-intrinsic-size:\s*([^;]+);", css)
        assert declared, (
            "content-visibility with no contain-intrinsic-size collapses every offscreen section to zero height"
        )
        assert declared.group(1).strip().startswith("auto "), (
            "contain-intrinsic-size must start with `auto` so a section "
            f"keeps its real size once rendered; it declares {declared.group(1)!r}"
        )

    def test_the_inventory_is_in_the_styleguide(self):
        """§6c is the living copy, not this file."""
        text = STYLEGUIDE.read_text(encoding="utf-8")
        section = text.split("## 6c.", 1)
        assert len(section) == 2, "styleguide §6c is gone"
        body = section[1].split("\n## ", 1)[0]
        for primitive in ("content-visibility", "IntersectionObserver", "scroll-margin-top", "popover", "@container"):
            assert primitive in body, (
                f"§6c's inventory no longer lists {primitive}, so 'can the platform do it' has lost an answer"
            )


class TestTheRailKnowsWhereYouAre:
    def test_the_scrollspy_needs_no_library_and_degrades(self):
        source = NAV.read_text(encoding="utf-8")
        assert "IntersectionObserver" in source, (
            "the scrollspy is the platform's observer or it is a scroll handler reading layout every frame"
        )
        assert 'typeof IntersectionObserver === "function"' in source, (
            "the shim has no IntersectionObserver, so scrollspy has to "
            "return null rather than throw where there is none"
        )
        assert "scrollspy(root, contents)" in APP.read_text(encoding="utf-8"), (
            "an exported function nothing calls is not a feature"
        )

    def test_the_mark_is_weight_and_a_ground_not_a_tone(self):
        """§4's emphasis budget is spent on findings, not on orientation.
        `UX-4654`: the row's grey ground stands where a marker did."""
        css = stylesheet()
        current = r'button\.toc-chapter-open\[aria-current="location"\]'
        rules = re.findall(current + r"\s*\{([^}]*)\}", css)
        assert rules, "nothing styles the rail's current entry"
        assert any("font-weight" in rule for rule in rules), (
            "the current entry is marked by weight; a color-only mark disappears in forced-colors and on paper"
        )
        assert any("background" in rule for rule in rules), "and by its ground, beside the weight"
        assert not [rule for rule in rules if re.search(r"--(accent|warn|bad|good)", rule)], rules


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    into = tmp_path_factory.mktemp("browser-is-the-library")
    return pages.export_uri(pages.FIXTURES["macro_micro"], into)


@pytest.mark.skipif(find_chrome() is None, reason=NO_BROWSER)
class TestInARealBrowser:
    """The claims that are only true if a layout engine agrees."""

    def test_the_rail_marks_the_question_the_reader_scrolled_to(self, page):
        look = r"""(async () => {
          const wait = () => new Promise((r) => setTimeout(r, 300));
          await wait();
          document.querySelector("#chapter-time [data-chapter-open]").click();
          await wait();
          const shown = [...document.querySelectorAll("section.chapter")];  // `UX-4654`: the rail lists these
          const mark = () => [...document.querySelectorAll(".toc li[data-current]")].map((row) => row.dataset.chapter);
          const out = { atTop: mark(), shown: shown.length, jumps: [] };
          for (const target of [shown.at(1), shown.at(2)]) {  // `UX-4623`: the foot is short, so the last cannot reach the top
            target.scrollIntoView();
            await wait();
            out.jumps.push([target.dataset.chapter, mark()]);
          }
          out.aria = [...document.querySelectorAll(
            '[data-toc-chapter][aria-current="location"]')].length;
          return out;
        })()"""
        with Browser(find_chrome()) as browser:
            # `UX-4655`: 450, so the third question still reaches the top
            seen = browser.measure(page, look, 1440, 450)

        assert seen["shown"] > 1, seen
        assert len(seen["atTop"]) == 1, f"exactly one rail entry is 'here'; got {seen['atTop']}"
        for where, marked in seen["jumps"]:
            assert marked == [where], f"scrolled to {where}, rail says {marked}"
        assert seen["aria"] == 1, "a screen reader learns the same fact through aria-current"

    def test_the_layout_cost_stops_tracking_the_document(self, page):
        """The claim is a layout claim, so the number is a layout number."""
        look = (
            r"""(() => {
          for (const b of document.querySelectorAll("[data-chapter-open]")) b.click();
          for (const b of document.querySelectorAll('[data-all="false"]')) b.click();
          for (const d of document.querySelectorAll("details")) d.open = true;
          void document.documentElement.offsetHeight;
          """
            + pages.FULL_LAYOUT_JS
            + r"""
          const full = document.head.lastElementChild;
          const best = { on: Infinity, off: Infinity };
          for (let i = 0; i < 25; i++) {
            for (const state of ["on", "off"]) {
              full.disabled = state === "on";
              void document.documentElement.offsetHeight;
              document.body.style.setProperty("--probe", `${state}${i}`);
              const t0 = performance.now();
              void document.documentElement.offsetHeight;
              best[state] = Math.min(best[state], performance.now() - t0);
            }
          }
          return { ...best, nodes: document.querySelectorAll("*").length };
        })()"""
        )
        with Browser(find_chrome()) as browser:
            seen = browser.measure(page, look, 1440, 900)

        assert seen["nodes"] > 2000, seen
        # The saving, not the ratio (`UX-422`): a term added to both cancels. The two are timed in turn and the
        # fastest of each is kept (`UX-4602`), so a load that comes for part of the probe falls on neither alone.
        saving = seen["off"] - seen["on"]
        assert saving >= LAYOUT_SAVING_FLOOR_MS, (
            f"content-visibility bought {saving:.1f} ms, under the "
            f"{LAYOUT_SAVING_FLOOR_MS} ms floor: {seen['on']:.1f} ms with it "
            f"against {seen['off']:.1f} ms without, on a "
            f"{seen['nodes']}-element page"
        )
