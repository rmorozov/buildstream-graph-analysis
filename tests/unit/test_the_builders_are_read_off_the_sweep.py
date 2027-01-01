"""UX-4659: the machine's rows are the run's own record: the sweep it published, the wait it measured.

The bars of the builder count are the published lengths, the run's own marked. Where a length grows
with one builder more, the page says that this is the model and not the machine. Styleguide §2d.
"""

import pytest

from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_a_fix_says_why_it_is_slow import rewritten
from tests.unit.test_an_element_opens_inside_its_table import payload

chrome = find_chrome()

_READ = r"""(async () => {
  const wait = (ms) => new Promise((go) => setTimeout(go, ms));
  await wait(300);
  document.querySelector('section.chapter[data-chapter="machine"][data-open="false"] [data-chapter-open]')?.click();
  const open = async (id) => { const row = document.getElementById(id), fold = row?.querySelector("details"); if (fold) { fold.open = true; await wait(100); } return row; };
  const bars = (row) => [...row?.querySelectorAll(".bar-lines > li") ?? []].map((li) => ({ name: li.querySelector(".bar-name").textContent.trim(),
    value: li.querySelector(".bar-value").textContent, parts: [...li.querySelector(".track").children].map((n) => [Number(n.style.getPropertyValue("--from")), Number(n.style.getPropertyValue("--w")), n.dataset.tone]) }));
  const builders = await open("capacity_recommendation"), cores = await open("cores-asked");
  return { answer: builders?.querySelector(".section-answer").textContent, builders: bars(builders), notes: [...builders?.querySelectorAll(".note") ?? []].map((n) => n.textContent),
    cores: bars(cores), wide: document.documentElement.scrollWidth - innerWidth };
})()"""


def _advice(said, sweep, builders=3, recommended=3):
    said["capacity_recommendation"] = {
        **(said.get("capacity_recommendation") or {}),
        "builders": builders,
        "recommended_builders": recommended,
        "binding_constraint": "CPU",
        "constraints": [],
        "sweep": sweep,
        "sweep_binding": {"builders": 5},
    }
    return said


def _waited(said):
    """Three elements whose processes waited for a core, the longest wait last, and one that never did; a third of each one's CPU is of processes whose wait was read."""
    for row, (cpu, runq) in zip(said["element_join"], [(9e6, 1e6), (2e6, 4e6), (5e6, 8e6), (7e6, 0)], strict=False):
        row.update(cpu_us=int(cpu * 3), runq_cpu_us=int(cpu), runq_us=int(runq))
    return said


#: Two builders replay faster than three: what a sweep reads when it takes off a wait one run measured.
_RISES = [9_000_000, 4_000_000, 6_000_000, 3_000_000, 2_000_000, 2_000_000, 2_000_000]
_FALLS = [9_000_000, 7_000_000, 6_000_000, 3_000_000, 2_000_000, 2_000_000, 2_000_000]


@pytest.fixture(scope="module")
def got(tmp_path_factory):
    root = tmp_path_factory.mktemp("machine")
    uri = pages.export_uri(pages.FIXTURES["macro_micro"], root, name="small.html")
    uris = {
        "rises": rewritten(uri, lambda said: _advice(said, _RISES), root / "rises.html"),
        "falls": rewritten(uri, lambda said: _advice(said, _FALLS, recommended=5), root / "falls.html"),
        "waited": rewritten(uri, _waited, root / "waited.html"),
    }
    with Browser(chrome) as browser:
        return {name: {**browser.measure(uri, _READ, 1440, 900), "payload": payload(uri)} for name, uri in uris.items()}


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
class TestTheBuildersAreThePublishedSweep:
    def test_a_bar_is_as_long_as_its_replay_and_the_run_s_own_is_marked(self, got):
        bars = got["rises"]["builders"]
        assert [bar["parts"][0][1] for bar in bars] == pytest.approx([us / 9_000_000 for us in _RISES[: len(bars)]])
        assert [bar["parts"][0][2] for bar in bars] == ["rest", "rest", "time", "rest", "rest", "rest"]
        assert bars[2]["name"].split() == ["3", "as", "now"] and bars[-1]["name"] == "6 to 7"

    def test_a_length_that_grows_is_called_the_model(self, got):
        rises, falls = (" ".join(got[name]["notes"]) for name in ("rises", "falls"))
        assert "not the machine" in rises and "not the machine" not in falls
        assert all("A replay is not a build" in notes for notes in (rises, falls))

    def test_the_answer_says_what_to_set(self, got):
        assert "3, as now: the cores are the limit." in got["rises"]["answer"]
        assert "5, not 3" in got["falls"]["answer"]


@pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
def test_a_wait_for_a_core_is_the_wait_that_was_measured(got):
    page = got["waited"]
    rows = sorted(
        (row for row in page["payload"]["element_join"] if (row.get("runq_us") or 0) > 0 and row["runq_cpu_us"] > 0),
        key=lambda row: -row["runq_us"],
    )[:8]
    assert len(rows) >= 3 and [bar["name"] for bar in page["cores"]] == [row["element"] for row in rows]
    most = max(row["runq_cpu_us"] + row["runq_us"] for row in rows)
    for bar, row in zip(page["cores"], rows, strict=True):
        ran, waited = bar["parts"]
        assert ran[:2] == pytest.approx([0, row["runq_cpu_us"] / most], abs=1e-6)
        assert waited[:2] == pytest.approx([row["runq_cpu_us"] / most, row["runq_us"] / most], abs=1e-6)
    assert page["wide"] <= 0
