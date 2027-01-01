"""`UX-4655`: the first screen says how long, why and what to fix on any build, and draws no row it has nothing for.

One screen for five builds: bound by its path, by its builders, failed, read by one plane, of four elements (styleguide §2d).
"""

import json
import shutil

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

pytestmark = pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)

_READ = """(async () => {
  const at = document.getElementById("decision"), text = (q) => [...at.querySelectorAll(q)].map((n) => n.textContent.trim());
  const bars = [...at.querySelectorAll(".decision-fix > .plan .horizon > .fix-line")].map((row) => {
    const [rest, cut] = row.querySelectorAll(".track > span"), n = (node, name) => Number(node.style.getPropertyValue(name));
    return { after: Number(row.dataset.makespanAfterUs), saving: Number(row.dataset.savingUs), rest: n(rest, "--w"), from: n(cut, "--from"), cut: n(cut, "--w") };
  });
  const reader = document.querySelector("[data-role=reader]"), below = document.getElementById("chapter-time").getAttribute("data-open");
  if (reader) { reader.value = "local-optimizer"; reader.dispatchEvent(new Event("change", { bubbles: true })); }
  const mark = at.querySelector(".lane-mark"); mark?.click();
  await new Promise((go) => setTimeout(go, 100));
  return { length: text(".build-length")[0], said: text(".diagnosis")[0], lanes: text(".lane-label").map((one) => one.split(/\\d/)[0]), ends: at.querySelectorAll(".lane-end").length,
    rows: [...at.querySelectorAll(".fix-card .fix-line:not(.fix-head)")].filter((row) => row.checkVisibility()).map((row) => row.querySelector(".fix-name").textContent),
    failed: text('[data-role="failed"] .fix-name > span'), saves: text(".decision-fix > .fix-card .fix-saves, .decision-fix > .plan .fix-saves").filter(Boolean),
    answer: at.querySelector("#whatif")?.textContent, bars, reader: [text(".reader-lead > p").length, document.getElementById("chapter-time").getAttribute("data-open") === below],
    opened: mark ? decodeURIComponent(location.hash).startsWith("#element-") : null, plan: Boolean(at.querySelector(".decision-fix > .plan")),
    head: document.querySelector("#chapter-decide > .chapter-head").getBoundingClientRect().height, wide: document.documentElement.scrollWidth - innerWidth };
})()"""


def _failed(work):
    run = work / "run"
    shutil.copytree(pages.REPO / "tests/fixtures/macro_micro/run", run)
    context = json.loads((run / "run-context.json").read_text())
    context["build_outcome"] = {"failed_elements": ["lib-d.bst", "tool-a.bst"], "failed_count": 2, "interrupted": False}
    context["queue_summary"]["build"] = {"processed": 9, "skipped": 0, "failed": 2}
    (run / "run-context.json").write_text(json.dumps(context))
    return run


@pytest.fixture(scope="module")
def screen(tmp_path_factory):
    drawn = {}

    def read(build, width=1440):
        if (build, width) not in drawn:
            into = tmp_path_factory.mktemp("first")
            fixture = _failed(into) if build == "failed" else pages.REPO / "tests/fixtures" / build
            uri = pages.export_page(fixture, into).as_uri()
            with Browser(find_chrome()) as page:
                drawn[build, width] = page.measure(uri, _READ, width=width, height=900)
        return drawn[build, width]

    return read


def test_a_build_bound_by_its_path_opens_on_the_plan(screen):
    out = screen("macro_micro/run")
    assert out["lanes"] == ["Critical path", "Elements building"]
    assert out["said"].startswith("One chain of 8 elements sets the length of this build.")
    assert out["plan"] and "ticked took no time at all" in out["answer"]
    assert out["head"] <= 1 and out["opened"]


def test_a_saving_is_drawn_where_it_comes_off(screen):
    """The bright end of a bar is the published saving, against the path as it was, after the dim rest."""
    bars = screen("macro_micro/run")["bars"]
    now = bars[0]["after"] + bars[0]["saving"]
    assert len(bars) >= 3
    for bar in bars:
        assert [bar["rest"], bar["from"], bar["cut"]] == pytest.approx(
            [bar["after"] / now, bar["after"] / now, bar["saving"] / now], abs=1e-4
        )


def test_a_build_bound_by_its_builders_draws_no_path(screen):
    out = screen("shared_base_wide/run")
    assert out["lanes"] == ["Elements building"]
    assert "number of builders sets the length" in out["said"]
    assert not out["plan"] and out["rows"][0].startswith("Try other builder counts")


def test_a_failed_build_names_what_failed_and_promises_nothing(screen):
    out = screen("failed")
    assert out["length"].startswith("Failed after ") and out["said"].startswith(
        "The build stopped at lib-d.bst and 1 more element."
    )
    assert out["failed"] == ["lib-d.bst failed", "tool-a.bst failed"]
    assert not out["saves"] and not out["plan"] and out["ends"] == 1


def test_a_build_read_by_one_plane_says_how_to_read_the_other(screen):
    assert screen("golden/mixed_task_kinds")["rows"][-1].startswith("See why they are slow")
    assert not any(row.startswith("See why") for row in screen("macro_micro/run")["rows"])
    assert "Cores busy" in screen("host_cpu/run")["lanes"]


def test_a_build_of_four_elements_has_the_same_screen(screen):
    out = screen("golden/mixed_task_kinds")
    assert out["length"] == "16 ms" and len(out["bars"]) == 4 and out["said"].startswith("One chain of 3 elements")


def test_a_reader_gets_three_answers_and_the_page_stays(screen):
    said, same = screen("macro_micro/run")["reader"]
    assert 2 <= said <= 4 and same


def test_a_phone_shows_three_fixes_and_never_scrolls_sideways(screen):
    wide, phone = screen("macro_micro/run"), screen("macro_micro/run", 390)
    assert phone["wide"] <= 0 and wide["wide"] <= 0
    assert len(phone["rows"]) < len(wide["rows"])
