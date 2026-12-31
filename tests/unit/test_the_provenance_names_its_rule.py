"""UX-357: the provenance showed the claim and withheld the rule.

`UX-229` published the tool's reasoning: for every claim, the rule that
produced it, the evidence it read, the threshold it compared against,
and the inputs it wanted and did not have. `provenance` is drawn as a
section on both fixtures. Round 55 measured which of its fields reach a
rendered node:

```text
macro_micro, provenance (12 entries)          on page / not
  claim / kind / evidence[].value                  12 / 0
  evidence[].path                                   7 / 22
  rule.threshold                                    1 / 2
  rule.sentence                                     1 / 11
  rule.module                                       0 / 12
  rule.name                                         0 / 5
  rule.observed_path                                0 / 5
  unpublished_inputs[]                              0 / 3
```

The cause is a declaration, not a renderer. The schema gives
`provenance` a `bga:columns` of `claim` and `kind`, so the section
renders as a two-column table - and a table takes the scalar columns
and drops everything nested. Every field that makes a provenance record
*provenance* is nested:

- **`rule.name` and `rule.module`** - which rule fired and where it
  lives. `CHAIN_BOUND_RATIO` in a named module is the difference
  between "the tool says so" and a claim a reader can go and read.
- **`rule.sentence`** - the rule stated in words.
- **`rule.observed_path`** - which published number it compared.
- **`evidence[].path`** - where each number came from. The value was
  shown; the address that lets a reader check it was not.
- **`unpublished_inputs[]`** - the inputs the rule wanted and this run
  does not have. The one field whose whole purpose is to be read by a
  sceptic, drawn zero times of three.

The fix is the page's own shape, not a new one: an **index table plus a
detail block per row**, which is exactly what `elements` and the
element sections are. `renderProvenance` has existed since `UX-229`;
nothing reached it from the section path.
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: The fields this rule does not reach, and why they are not findings.
#:
#: `trace_query` is a Perfetto query id (`element-time`), and what it
#: names is a query in the handoff's own library - so it belongs beside
#: the timeline, not inside the reason for a claim. It is carried on the
#: block as `data-query` so the handoff can find it, which is a
#: machine's channel and not a reader's; this file counts it withheld
#: and exempts it here rather than pretending an attribute is rendered.
#:
#: `UX-448` added `trace_queries` - the other grains, where a claim
#: reads at more than one - and it is exempt for the same reason and
#: on the same terms: `data-queries` beside `data-query`. The reader
#: does get both grains, on the Investigate button, which pastes one
#: query block per grain; what neither reaches is the *reason* fold,
#: which is about the rule and not about where to look next.
EXEMPT = {"trace_query", "trace_queries"}

#: `UX-1141` (styleguide §4g.2): the rule's constant and its source file
#: are the producer's - on `data-rule`/`data-module` and in the JSON
#: door, never in the text.
BEHIND_THE_DOOR = {"rule.name", "rule.module"}

#: `UX-1159` (§4g.2): a path is text only where a reader copies it. The
#: block says each path's label and carries the path on the label's hover
#: (`title`) - `ON_THE_HOVER` - and the document every path walks on
#: `data-document`, a machine's channel like `data-query`.
ON_THE_HOVER = {"evidence[].path", "rule.observed_path", "unpublished_inputs[]"}
BEHIND_THE_DOOR |= {"document"}
#: An evidence row's `quantity` (`duration_us`) is the unit its value is
#: formatted in (`UX-1140`); it read as "reached" only as a substring of
#: the paths the rows used to print.
BEHIND_THE_DOOR |= {"evidence[].quantity"}


def _typeset(text):
    """`UX-1149`: the page sets a backtick span as `<code>` and `->` as `→`;
    `UX-1140`: and spaces a number from its `s`/`ms`."""
    text = text.replace("`", "").replace("→", "->")
    return re.sub(r"(?<![\w.])(\d+(?:\.\d+)?) (ms|s)\b", r"\1\2", text)


_LOOK = """
(async () => {
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
  }
  for (const fold of document.querySelectorAll("details")) fold.open = true;
  for (const more of document.querySelectorAll("button.more-rows")) if (!more.hidden) more.click();  // `UX-4491`
  await new Promise((done) => setTimeout(done, 50));  // `UX-4660`: a row makes its lines as it opens
  for (const more of document.querySelectorAll(":is(#provenance, #figures) button.more-lines")) more.click();
  const section = document.querySelector('[data-section="provenance"]');
  const main = document.querySelector("main") || document.body;
  return {
    exists: Boolean(section),
    lists: section ? section.querySelectorAll("ul.statements").length : 0,
    blocks: [...(section?.querySelectorAll("li[data-provenance]") ?? [])]
      .map((line) => ({
        claim: line.getAttribute("data-provenance"),
        named: line.children[0].textContent.trim(),
        why: line.children[1].textContent.trim(),
        rests: (line.children[2]?.textContent ?? "").trim(),
        hover: (line.children[2]?.getAttribute("title") ?? "").split(", ").filter(Boolean),
        rule: line.getAttribute("data-rule"),
        module: line.getAttribute("data-module"),
        document: line.getAttribute("data-document"),
      })),
    text: main.textContent || "",
    raws: [...main.querySelectorAll("[data-raw]")]
      .map((n) => n.getAttribute("data-raw")),
    hovers: [...(section?.querySelectorAll("li[data-provenance] [title]") ?? [])]
      .flatMap((n) => n.getAttribute("title").split(", ")),
  };
})()
"""


def _leaves(node, prefix=""):
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _leaves(value, f"{prefix}.{key}" if prefix else key)
    elif isinstance(node, list):
        for value in node:
            yield from _leaves(value, f"{prefix}[]")
    else:
        yield prefix, node


def _records(label):
    from tools.bga_view import payloads

    return payloads(str(pages.FIXTURES[label]))["report.json"].get("provenance") or []


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def booted(tmp_path_factory):
    return pages.pages(tmp_path_factory, "provenance")


@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestThePopulationIsThePublishedRecords:
    def test_both_fixtures_publish_provenance(self, label):
        assert len(_records(label)) >= 5, len(_records(label))

    def test_the_records_carry_a_rule(self, label):
        """The nested half is what this file is about; a payload whose
        records were flat would make every clause below vacuous."""
        ruled = [record for record in _records(label) if record.get("rule")]
        assert len(ruled) == len(_records(label)), f"{len(ruled)} of {len(_records(label))} records carry a rule"


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestEveryPublishedFieldReachesAReader:
    def test_no_field_is_withheld(self, browser, booted, label):
        """The rule, asserted against the payload rather than a list of
        field names - so a field added to `analyze/v5` joins the check
        without an edit here."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        reachable = set(out["raws"])
        hovers = set(out["hovers"])
        shown = _typeset(out["text"])
        withheld = {}
        for record in _records(label):
            for field, value in _leaves(record):
                if value is None or isinstance(value, bool):
                    continue
                spelled = str(value)
                # `UX-1141`: "present" with no observed path is the no-threshold marker, drawn as "No named threshold".
                if field == "rule.comparison" and spelled == "present" and not record["rule"].get("observed_path"):
                    continue
                if len(spelled) < 2:
                    continue
                if field in ON_THE_HOVER:
                    reached = spelled in hovers
                else:
                    reached = spelled in reachable or _typeset(spelled) in shown
                if reached:
                    continue
                withheld.setdefault(field, 0)
                withheld[field] += 1
        unexpected = {
            field: count
            for field, count in withheld.items()
            if field.split(".")[-1].rstrip("[]") not in EXEMPT and field not in BEHIND_THE_DOOR
        }
        assert unexpected == {}, f"{label}: provenance field(s) that reach no rendered node: {unexpected}"

    def test_the_exemption_is_still_withheld(self, browser, booted, label):
        """An exemption for a field the page draws anyway is an
        exemption that quietly covers the next thing to fall under it.
        `trace_query` is out of scope *because* it is a machine's
        channel; if it starts rendering, this should say so."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        queries = {record.get("trace_query") for record in _records(label) if record.get("trace_query")}
        # `UX-448`: both exempt fields, or the second one could start
        # rendering under an exemption written for the first.
        queries |= {query for record in _records(label) for query in record.get("trace_queries") or []}
        assert queries, f"{label}: no record carries a trace_query"
        shown = [query for query in queries if query in out["text"]]
        assert len(shown) < len(queries), (
            f"{label}: every trace_query renders now - EXEMPT is covering a field the page draws"
        )


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestTheSectionIsAnIndexAndItsRecords:
    def test_one_block_per_published_claim(self, browser, booted, label):
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        assert out["exists"], f"{label}: no provenance section"
        claims = [record.get("claim") for record in _records(label)]
        assert [block["claim"] for block in out["blocks"]] == claims, (
            f"{label}: the blocks do not match the published claims"
        )

    def test_the_claims_are_one_list(self, browser, booted, label):
        """`UX-4660`: the index over the claims and the blocks under it
        are one list, a claim and its rule on each line; nothing
        is folded deeper, so §3a.1 has no depth to announce."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        assert out["lists"] == 1, out["lists"]
        for block, record in zip(out["blocks"], _records(label)):
            # `UX-1020`: the label reads sentence case, not the raw kebab-case claim id.
            assert block["named"] == record["claim"].replace("-", " ").replace("_", " ").capitalize(), block

    def test_each_block_names_its_rule_and_where_it_lives(self, browser, booted, label):
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        named = 0
        for block, record in zip(out["blocks"], _records(label)):
            rule, said = record["rule"], block["why"] + " " + block["rests"]
            # A record can publish a module and a sentence and no named
            # threshold, because the claim is computed rather than gated.
            assert rule.get("module") or "", rule
            assert block["module"] == rule["module"] and rule["module"] not in said, (block, rule)
            assert _typeset(rule.get("sentence") or "Computed, with no rule.") == _typeset(block["why"]), block
            assert ("Line: " in block["rests"]) == bool(rule.get("name")), block
            if rule.get("name"):
                named += 1
                assert block["rule"] == rule["name"] and rule["name"] not in said, (block, rule)
            if rule.get("observed_path"):
                # The line says which number the rule compared by its label, the path on the hover (`UX-1159`).
                assert rule["observed_path"] in block["hover"] and rule["observed_path"] not in said, (block, rule)
                assert re.match(rf"(Line|Needs): \w.* {re.escape(rule['comparison'])}", block["rests"]), block
        assert named, f"{label}: no record publishes a named rule"

    def test_each_evidence_row_carries_its_path(self, browser, booted, label):
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        for block, record in zip(out["blocks"], _records(label)):
            rests = record.get("evidence") or []
            assert {ref["path"] for ref in rests} <= set(block["hover"]), (block, rests)
            assert ("Read from: " in block["rests"]) == bool(rests), block

    def test_the_unpublished_inputs_are_stated(self, browser, booted, label):
        """`UX-329`'s rule - absence is stated, never drawn - on the one
        field whose whole purpose is to be read by a sceptic. And the
        other direction: a record with none draws no sentence, so the
        clause is a distinction rather than a decoration."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        seen = 0
        for block, record in zip(out["blocks"], _records(label)):
            missing = record.get("unpublished_inputs") or []
            assert ("not in this report: " in block["rests"]) == bool(missing), (block, missing)
            seen += bool(missing)
            # `UX-1159`: stated by its label, the name itself on the hover.
            assert set(missing) <= set(block["hover"]), (block, missing)
            assert not any(name in block["rests"] for name in missing), block
        if label == "macro_micro":
            assert seen, "no record on this page names an unpublished input"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
