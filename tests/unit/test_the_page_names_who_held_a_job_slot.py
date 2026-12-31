"""UX-3742: the page's pool chapter names the elements that held the pool's slots longest and waited longest for one.

Cites styleguide §1b: every published field reaches a reader.
"""

import json
import pathlib

import pytest

from bga.run_store import PLANE2_NAME
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tools import bga_view as view
from tools.jobserver import slots

FIXTURE = pathlib.Path(__file__).parents[1] / "fixtures" / "two_makes_one_pool" / "ledger.jsonl"


@pytest.mark.skipif(not find_chrome(), reason=NO_BROWSER)
def test_the_page_names_the_holder_and_the_waiter(tmp_path):
    run = pages.two_plane_run(tmp_path)
    where = run.parent / PLANE2_NAME
    report = json.loads(where.read_text())
    holder, waiter = [row["element"] for row in report["per_element_parallelism"]][:2]
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
    read = slots.summarize_jobserver_slots(rows)
    read["by_element"] = {holder: read["by_element"]["h.bst"], waiter: read["by_element"]["w.bst"]}
    decisions = [{"element": uid, "build_root": uid, "decision": "joined", "max_jobs": 4} for uid in (holder, waiter)]
    where.write_text(json.dumps(report | {"jobserver": 4, "jobserver_decisions": decisions, "jobserver_slots": read}))
    view.export(str(run), str(tmp_path / "page.html"), reanalyse=True)
    with Browser(find_chrome()) as browser:
        text = browser.measure(
            (tmp_path / "page.html").as_uri(),
            pages.every_table("""(() => {
            const said = (id) => document.getElementById(id).textContent;
            return { row: said("jobserver"), holders: said("table-jobserver.longest_holders"), waits: said("table-jobserver.longest_waits"),
                     lost: document.querySelectorAll("[data-section-failed]").length };
        })()"""),
        )
    # `UX-4659`: the row answers, and the two lists are tables of the list of every figure.
    assert text["lost"] == 0 and "Slot time unused" in text["row"] and "42.6 s" in text["row"], text
    assert f"{holder}42.0 s" in text["holders"], text
    assert f"{holder}7.0 sno{waiter}3.0 sno" in text["waits"], text
