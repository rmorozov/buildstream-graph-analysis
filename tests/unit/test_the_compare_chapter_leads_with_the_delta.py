"""UX-1257: the compare chapter leads with the wall delta and its band verdict.

`compare/v2` publishes `total_duration_delta_share`; `compareLead` in
`chapters.js` is the one sentence, drawn as the chapter's lead and in the
decision panel. A single snapshot has no chapter and one absence sentence.

Styleguide §6.
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

ABSENT = "No earlier run to compare against."
LEAD = re.compile(r"^[+-]?\d+\.\d% \([^)]+ (faster|slower)\) than the run before, (inside|outside) the noise band")

_MEASURE = r"""
(() => {
  const text = (q) => [...document.querySelectorAll(q)].map((n) => n.textContent.trim());
  return {
    chapter: !!document.querySelector("#chapter-compare"),
    lead: text('[data-chapter-answer="compare"]'),
    panel: text('#decision [data-role="compare-lead"]'),
    panel_href: [...document.querySelectorAll('#decision [data-role="compare-lead"] a')].map((a) => a.getAttribute("href")),
    absent: document.body.innerText.split(%r).length - 1,
  };
})()
""".replace("%r", repr(ABSENT))


def _page(tmp_path_factory, runs):
    into = tmp_path_factory.mktemp(f"u1257-{runs}")
    import tools.bga_view as view

    run = pages.two_plane_run(into, ("--layers", "8", "--width", "14"), runs=runs)
    # In place, not `export_uri`: its copy leaves the store behind, and with it the run before.
    view.export(str(run), str(into / "report.html"))
    with Browser(chrome) as opened:
        return opened.measure((into / "report.html").as_uri(), _MEASURE)


@needs_browser
def test_the_lead_is_the_delta_and_the_panel_links_it(tmp_path_factory):
    page = _page(tmp_path_factory, 2)
    assert page["chapter"] and len(page["lead"]) == 1, page
    assert LEAD.match(page["lead"][0]), page
    # Each sentence drawn once: the panel carries the delta clause, linking the chapter's lead.
    assert page["panel"] == [page["lead"][0].split(", ")[0]] and page["absent"] == 0, page
    assert page["panel_href"] == ["#chapter-compare"], page


@needs_browser
def test_one_snapshot_reads_one_absence_sentence(tmp_path_factory):
    page = _page(tmp_path_factory, 1)
    assert page == {"chapter": False, "lead": [], "panel": [ABSENT], "panel_href": [], "absent": 1}, page


_CONSTRUCTED = (
    (
        {"total_duration_delta_share": 0.05, "deltas": {"total_duration_us": 3e6}, "verdict_kind": "regressed"},
        "+5.0% (3.0 s slower) than the run before, outside the noise band: regressed.",
    ),
    (
        {
            "total_duration_delta_share": -0.001,
            "deltas": {"total_duration_us": -2.4e6},
            "verdict_kind": "no_significant_change",
        },
        "-0.1% (2.4 s faster) than the run before, inside the noise band.",
    ),
    (
        {"total_duration_delta_share": 0.104, "deltas": {"total_duration_us": 1.8e6}, "verdict_kind": "host_speed"},
        "+10.4% (1.8 s slower) than the run before, no change beyond host speed.",
    ),
    # Twice as long or more: the time alone, where a percentage would read +1798.3%.
    (
        {"total_duration_delta_share": 17.983, "deltas": {"total_duration_us": 5820e6}, "verdict_kind": "regressed"},
        "1 h 37 min slower than the run before, outside the noise band: regressed.",
    ),
    # `UX-3415`: a wide range hides a change, so the lead says how wide.
    (
        {
            "total_duration_delta_share": -0.061,
            "deltas": {"total_duration_us": -1.1e6},
            "verdict_kind": "host_speed",
            "shift_discount": {"ratio_low": 0.784, "ratio_high": 1.073},
        },
        "-6.1% (1.1 s faster) than the run before, no change beyond host speed: the elements that did not change ran "
        "from 22% shorter to 7% longer, and a change smaller than that does not show.",
    ),
    # `UX-3425`: what the re-keyed elements did by themselves, in place of that.
    (
        {
            "total_duration_delta_share": 0.02,
            "deltas": {"total_duration_us": 1.1e6},
            "verdict_kind": "no_significant_change",
            "shift_discount": {"rekeyed": {"n": 10, "ratio": 1.25, "ratio_high": 1.32, "moved": "slower"}},
        },
        "+2.0% (1.1 s slower) than the run before, inside the noise band; the 10 elements with a new cache key ran 25% "
        "longer than the unchanged ones predict.",
    ),
    (
        {
            "total_duration_delta_share": -0.061,
            "deltas": {"total_duration_us": -1.1e6},
            "verdict_kind": "host_speed",
            "shift_discount": {
                "ratio_low": 0.784,
                "ratio_high": 1.073,
                "rekeyed": {"n": 1, "ratio": 0.97, "ratio_high": 1.06, "moved": None},
            },
        },
        "-6.1% (1.1 s faster) than the run before, no change beyond host speed; the one element with a new cache key ran "
        "within 9% of what the unchanged ones predict, which is noise.",
    ),
)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
@pytest.mark.parametrize(
    "comparison,sentence",
    _CONSTRUCTED,
    ids=[
        "slower-regressed",
        "faster-inside",
        "host-speed",
        "twice-as-long",
        "host-speed-ranged",
        "rekeyed-named",
        "rekeyed-noise",
    ],
)
def test_the_sign_and_the_verdict_word_are_the_comparisons(comparison, sentence):
    source = (
        f"import {{ compareLead }} from {json.dumps((REPO / 'bga/viewer/findings.js').as_uri())};"
        f"console.log(compareLead({json.dumps(comparison)}));"
    )
    said = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-e", source], capture_output=True, text=True, check=True
    )
    assert said.stdout.strip() == sentence


def test_compare_publishes_the_delta_as_a_share_of_the_baseline():
    from bga.compare import _delta_share

    assert _delta_share({"total_duration_us": 2_000_000}, {"total_duration_us": -50_000}) == -0.025
    assert _delta_share({"total_duration_us": None}, {"total_duration_us": -50_000}) is None
