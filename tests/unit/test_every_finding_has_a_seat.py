"""UX-4658: whatever kind a finding is, it stands once, under the question it answers.

A row says its own findings and "Also found" says the rest, so a kind that neither names is a
finding nobody reads. The page here holds every kind the registry has, and one it has never met. Styleguide §3u.
"""

import re

import pytest

from bga.findings import FINDING_READERS
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_a_fix_says_why_it_is_slow import rewritten
from tests.viewer_source import source

chrome = find_chrome()
#: The chapters whose rows say their findings themselves.
DRAWN = ("time", "machine", "believe")


def _homes():
    text = source("ANSWERS_IN")
    block = text[text.index("ANSWERS_IN = {") :].split("\n};")[0]
    named = re.findall(r"(\w+): \[(.*?)\]", block, re.S)
    return {kind: chapter for chapter, ids in named for kind in re.findall(r'"([a-z0-9-]+)"', ids)}


KINDS = sorted({*FINDING_READERS, *_homes(), "nobody-knows-this"})

_READ = r"""(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms));
  await wait(300);
  for (const node of document.querySelectorAll('section.chapter[data-open="false"] [data-chapter-open]')) node.click();
  await wait(100);
  for (let turn = 0; turn < 3; turn += 1) {
    for (const fold of document.querySelectorAll("main details:not([open])")) if (!fold.matches(".row-menu")) fold.open = true;
    for (const more of document.querySelectorAll("main button")) if (/^Show all \d+ finding/.test(more.textContent)) more.click();
    await wait(200);
  }
  const seats = [...document.querySelectorAll("main [data-finding-id]")].filter((n) => !n.parentElement.closest("[data-finding-id]")).map((n) => ({ id: n.dataset.findingId,
    chapter: n.closest("section.chapter")?.dataset.chapter ?? null, seen: n.checkVisibility(), said: n.textContent, anchor: n.id }));
  const out = { seats, landed: {} };
  for (const id of ["host-saturated", "nobody-knows-this"]) {
    for (const fold of document.querySelectorAll("main details[open]")) fold.open = false;
    location.hash = `#finding-${id}`; await wait(300);
    out.landed[id] = document.getElementById(`finding-${id}`)?.checkVisibility() ?? null;
  }
  return out;
})()"""


def _all(said):
    said["findings"] = [
        # Every third one is a note under the finding before it.
        {"id": kind, "severity": "medium", "title": f"What {kind} says", "elements": [], "evidence": {}, "step": None}
        | ({"indent": "    "} if at % 3 == 2 else {})
        for at, kind in enumerate(KINDS)
    ]
    return said


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    root = tmp_path_factory.mktemp("every")
    uris = {name: pages.export_uri(path, root, name=f"{name}.html") for name, path in pages.FIXTURES.items()}
    with Browser(chrome) as browser:
        return {
            name: browser.measure(rewritten(uri, _all, root / f"{name}-all.html"), _READ, 1440, 900)
            for name, uri in uris.items()
        }


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
@pytest.mark.parametrize("name", list(pages.FIXTURES))
class TestEveryKindIsRead:
    def test_each_stands_once_and_in_sight(self, got, name):
        met = [seat["id"] for seat in got[name]["seats"]]
        assert len(KINDS) > 60 and sorted(met) == sorted(KINDS)
        assert [seat["id"] for seat in got[name]["seats"] if not seat["seen"]] == []
        assert [seat["id"] for seat in got[name]["seats"] if f"What {seat['id']} says" not in seat["said"]] == []

    def test_each_is_under_its_question(self, got, name):
        homes = _homes()
        seats = {seat["id"]: seat["chapter"] for seat in got[name]["seats"]}
        # A note stands with the finding it is on.
        noted = {kind: KINDS[at - 1] for at, kind in enumerate(KINDS) if at % 3 == 2}
        wrong = {
            kind: seats[kind]
            for kind in KINDS
            if seats[kind] not in {homes.get(kind, "believe"), homes.get(noted.get(kind, kind), "believe")}
        }
        assert wrong == {} and {homes.get(kind, "believe") for kind in KINDS} >= set(DRAWN)

    def test_an_old_link_opens_the_row_that_says_it(self, got, name):
        assert got[name]["landed"] == {"host-saturated": True, "nobody-knows-this": True}
