"""UX-348: the two things this tool does that others do not, on the page.

Measured on the exported report - the shape a reader is most likely to
be handed - when this was filed:

```text
                        golden      macro_micro
perfetto-questions      216 px       216 px      4 details, 0 open
blast (the export's)    103 px       103 px      `bga blast <target> <run>`
rail entry                         "Blast offline"
```

The Perfetto section was one paragraph of instructions over thirteen
queries in four closed folds, and nothing on the page said what a query
*returns* - the one thing a reader cannot get from SQL they have not
run. The blast section was a placeholder command with angle brackets,
in a chapter titled "What if I change this?", under a rail entry
announcing the capability as unavailable - while two `next_steps`
entries on the first screen already printed a real
`bga blast core.bst <this run>` with a Copy button.

So: the query section leads with the handoff and one query worked
through, open, before any fold; and the export's blast section prints
the command the pipeline published for this run.
"""

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

from browser import NO_BROWSER, Browser, find_chrome
from pages import snapshot_copy

from tests.unit.test_the_page_has_a_volume_budget import LANDED_HEIGHT_PX
from tests.viewer_source import source

GOLDEN = REPO / "tests/fixtures/golden/mixed_task_kinds"
MACRO = REPO / "tests/fixtures/macro_micro/run"
chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

_LOOK = """
(() => {
  // The chapters fold (`UX-347`), so open them: this measures where a
  // section is in the document, not whether it is drawn right now.
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
  }
  document.querySelector("#perfetto-questions > details")?.dispatchEvent(new Event("toggle"));  // its body is made as it opens
  const vh = window.innerHeight;
  const at = (name) => document.querySelector(
    `main section[data-section="${name}"]`);
  const perfetto = at("perfetto-questions");
  const blast = at("blast");
  const asks = [...(perfetto?.querySelectorAll("details.question") ?? [])];
  const firstFold = perfetto?.querySelector("details") ?? null;
  return {
    document: document.documentElement.scrollHeight / vh,
    perfetto: perfetto === null ? null : {
      top: Math.round(perfetto.getBoundingClientRect().top + window.scrollY),
      px: Math.round(perfetto.getBoundingClientRect().height),
      // `UX-4660`: each question's own words, whether it copies while shut, and what it says comes back.
      asks: asks.map((one) => ({ title: one.querySelector("summary").textContent.trim(), copy: Boolean(one.parentElement.querySelector(":scope > button")),
        query: one.querySelector("pre code")?.textContent ?? "", returns: one.querySelector('[data-role="answer-shape"]')?.textContent ?? "" })),
      folds: perfetto.querySelectorAll("details:not(.answer-row)").length,
      openFolds: [...perfetto.querySelectorAll("details:not(.answer-row)")]
        .filter((d) => d.open).length,
      lead: (perfetto.querySelector("p")?.textContent ?? ""),
    },
    blast: blast === null ? null : {
      top: (blast.getBoundingClientRect().top + window.scrollY) / vh,
      // UX-668: every section wears its reader chip inside the h2; the
      // heading under test is the text without it.
      heading: [...(blast.querySelector("h2, h3, h4")?.childNodes ?? [])]
        .filter((n) => !(n.matches?.("[data-reader-tag]")))
        .map((n) => n.textContent).join("") ?? "",
      command: blast.querySelector("code")?.textContent ?? "",
      copies: blast.querySelectorAll("button").length,
      text: blast.textContent ?? "",
    },
    // `UX-4654`: the search is the way to a question's parts, so what it says for "rebuild" and "offline" is the navigation.
    rail: ["rebuild", "offline"].flatMap((word) => {
      const box = document.getElementById("jump");
      box.value = word;
      box.dispatchEvent(new Event("input", { bubbles: true }));
      return [...document.querySelectorAll(".jump-hits button")].map((one) => (one.textContent || "").trim());
    }),
  };
})()
"""


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    import tools.bga_view as view

    made = {}
    for name, fixture in (("golden", GOLDEN), ("macro_micro", MACRO)):
        run = snapshot_copy(fixture, tmp_path_factory.mktemp(f"capability-{name}"))
        page = tmp_path_factory.mktemp(f"capability-page-{name}") / "report.html"
        view.export(str(run), str(page))
        # The run directory as well: the published command names the
        # run it was written for, and the page under test was exported
        # from this copy rather than from the fixture in the tree.
        made[name] = {"url": page.as_uri(), "run": run}
    return made


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", ["golden", "macro_micro"])
class TestTheTimelineIsPitchedBeforeItIsCatalogued:
    def test_a_shut_question_says_what_it_asks_and_copies(self, browser, pages, label):
        """The acceptance's first clause. A library of closed folds says
        nothing about what is behind them; each shut line is its question
        in words, with the control that copies its query beside it
        (`UX-4660`)."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        section = out["perfetto"]
        assert section, f"{label}: the page draws no Perfetto section"
        assert len(section["asks"]) >= 13, section["asks"]
        assert [
            one["title"] for one in section["asks"] if not (one["title"].endswith("?") and one["copy"] and one["query"])
        ] == []

    def test_a_question_says_what_comes_back(self, browser, pages, label):
        """What a reader cannot get from SQL they have not run. Declared
        columns, never a sample result - another run's numbers pasted
        into this page would be the lie every other guard here is
        about."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        declared = [one for one in out["perfetto"]["asks"] if one["returns"]]
        assert declared, f"{label}: no question says what its query returns"
        for one in declared:
            columns = [part.split(",")[0].strip() for part in one["returns"].removeprefix("It returns ").split(";")]
            assert len(columns) >= 3, f"{label}: {one['title']} declares {columns}"
            for column in columns:
                assert re.search(rf"\bas {re.escape(column)}\b", one["query"]), (
                    f"{label}: `{column}` is not a column this query returns:\n{one['query']}"
                )

    def test_the_library_stays_folded(self, browser, pages, label):
        """Thirteen queries opened by default is the height this page
        spent `UX-347` recovering; `UX-4660`: a fold a question."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        assert out["perfetto"]["folds"] == len(out["perfetto"]["asks"]), out["perfetto"]["folds"]
        assert out["perfetto"]["openFolds"] == 0, (
            f"{label}: {out['perfetto']['openFolds']} of the library's folds open by default"
        )

    def test_the_lead_says_how_to_open_the_timeline(self, browser, pages, label):
        """A section that catalogues queries for a trace and never says
        how to get the trace open is the fold this item was filed
        about, one level up."""
        lead = browser.measure(pages[label]["url"], _LOOK, 1440, 900)["perfetto"]["lead"]
        # Both fixtures are snapshots without a build log, so the honest
        # lead names the absence rather than a button that is not there
        # (`UX-194`, `UX-329`). A run that has one is told where the
        # button is instead.
        assert "no build log" in lead, lead
        assert "bga timeline" in lead, f"{label}: the lead names no way to get a trace: {lead}"
        # `UX-364` removed the clause that used to be asserted here -
        # `"one trace" in lead`, from the opener "Both planes of this
        # run land in one trace". That sentence was unconditional, and
        # on these two fixtures it described a trace that does not
        # exist. What the lead says about a trace's *contents* is now
        # `test_the_lead_names_the_planes_it_has.py`, across all three
        # states; what it says about *opening* one is the pair above,
        # which is what this clause was named for.

    def test_the_section_is_inside_the_document_a_reader_lands_on(self, browser, pages, label):
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        assert out["perfetto"]["top"] <= LANDED_HEIGHT_PX, (
            f"{label}: the Perfetto section starts "
            f"{out['perfetto']['top']:,} px down, against the landed "
            f"budget of {LANDED_HEIGHT_PX:,}"
        )


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", ["golden", "macro_micro"])
class TestTheBlastSectionSpellsItsCommand:
    def test_the_command_names_this_run_and_no_placeholder(self, browser, pages, label):
        """The defect, exactly: `bga blast <target> <run>`. An export
        can spell the real command - two `next_steps` entries already
        do - and this section is the one named for the capability."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        blast = out["blast"]
        assert blast, f"{label}: the export drew no blast section"
        assert "<" not in blast["command"], f"{label}: the command still carries a placeholder: {blast['command']}"
        assert blast["command"].startswith("bga blast "), blast["command"]
        assert blast["copies"] >= 1, f"{label}: the command cannot be copied"

    def test_the_command_is_the_published_one(self, browser, pages, label):
        """Read, not composed. Which element to ask about is the
        pipeline's decision (`next_steps`), and a page that picked its
        own would be a second ranking."""
        from tools.bga_view import payloads

        steps = payloads(str(pages[label]["run"]))["report.json"].get("next_steps") or []
        run = str(pages[label]["run"])
        published = [
            " ".join("RUN" if part == run else part for part in step["argv"])
            for step in steps
            if (step.get("argv") or [None, None])[1] == "blast"
        ]
        assert published, f"{label}: the run publishes no blast step"
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        assert out["blast"]["command"] in published, (
            f"{label}: {out['blast']['command']!r} is not one of the published steps {published}"
        )

    def test_the_run_is_the_readers_own(self, browser, pages, label):
        """An export is read on another machine, so it says RUN and not the capture host's path (`UX-2854`)."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        assert out["blast"]["command"].endswith(" RUN"), f"{label}: {out['blast']['command']}"

    def test_the_section_names_the_capability_not_its_absence(self, browser, pages, label):
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        assert out["blast"]["heading"].startswith("Ask it of one element"), out["blast"]["heading"]
        # `UX-282`'s rule: the served/exported difference is stated
        # inside the section, where a reader meets it.
        assert "server" in out["blast"]["text"], out["blast"]["text"][:200]

    def test_the_rail_names_the_capability_not_its_absence(self, browser, pages, label):
        """The navigation announced the capability as unavailable - and
        the key alone titles to "Blast", which names a verb rather than
        the question the section answers."""
        out = browser.measure(pages[label]["url"], _LOOK, 1440, 900)
        offline = [entry for entry in out["rail"] if "offline" in entry.lower()]
        assert offline == [], f"{label}: the rail still says {offline}"
        # `UX-4656`: the chapter on the elements asks it, and the full answer is under the sources.
        assert {"Which sources rebuild the most?", "Rebuilds the most"} <= {
            re.sub(r" \(.*", "", one) for one in out["rail"]
        }, f"{label}: the rail entries for this section are {[e for e in out['rail'] if 'rebuild' in e.lower()]}"


class TestTheLeadQuotesAControlThatExists:
    """`UX-326`: the tool's own sentences are contracts. The lead tells a
    reader with a timeline to press a button by name, and a renamed
    button would make that sentence a dead pointer - the defect
    `UX-194` is about, one level of indirection away.

    Source-level, so it holds for the run shape neither fixture has:
    both committed fixtures are snapshots without a build log, so no
    browser measurement of this page can ever reach the branch that
    prints the label.
    """

    def test_the_quoted_button_label_is_the_one_the_page_draws(self):
        questions = source("renderQuestions")
        page = (REPO / "bga/viewer/index.html").read_text(encoding="utf-8")
        # The source spells the quotation marks as JS escapes, so
        # this reads what a reader will see, not the bytes - and joins
        # adjacent string literals first, because a label wrapped
        # across a `"` + `"` reads as a label containing the
        # concatenation. That is not hypothetical: `UX-364` split this
        # one while rewriting the sentence around it, and the clause
        # reported a control named `Open "       + "timeline in
        # Perfetto` rather than the split.
        joined = re.sub(r'"\s*\+\s*"', "", questions.replace("\n", " "))
        quoted = re.findall(r"\\u201c(.+?)\\u201d", joined)
        assert quoted, "the lead quotes no control at all"
        for label in quoted:
            assert f">{label}<" in page, f"the lead sends the reader to {label!r}, which index.html does not draw"
