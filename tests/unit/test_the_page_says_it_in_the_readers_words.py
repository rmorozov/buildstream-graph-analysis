"""UX-2922, 2930, 2932, 2933, 2935, 2936: what the page says beside a verdict, a card, a slot, a sheet and a query.

Styleguide §4b, §4g.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import urllib.request
from pathlib import Path

import pytest

from bga import consistency, schemas, shown
from bga.correlate import correlate
from bga.plural import plural
from tests import pages
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.unit.test_correlate import _analysis, _native
from tools import bga_view

REPO = Path(__file__).resolve().parents[2]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

#: UX-2933: `pages.two_plane_uri` at 8 x 14 took 67 A4 pages; 70 and 75 with either half of the row undone.
#: `UX-4482`: 68 -> 69, the picture of the build.
PAGES_BOUND = 69


def _node(body, **given):
    source = (
        "const { makeNode, installDocument } = await import(process.env.BGA_DOM_SHIM); installDocument();\n"
        f"const given = {json.dumps(given)};\n{body}"
    )
    done = subprocess.run(
        ["node", "--input-type=module", "-e", source],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=90,
        env=dict(os.environ, BGA_DOM_SHIM=str(REPO / "tests" / "dom_shim.mjs")),
    )
    assert done.returncode == 0, done.stderr[-3000:]
    return json.loads(done.stdout)


# ----------------------------------------------------------------- UX-2922


def _every_disagreement():
    from tests.unit.test_the_page_checks_its_verdicts_agree import AGREEING, DISAGREEING

    return [consistency.disagreements({**AGREEING, **case})[0] for case in DISAGREEING.values()]


def test_a_disagreement_is_said_in_the_sections_names():
    found = _every_disagreement()
    assert len(found) == len(consistency.PAIRS)
    for row in found:
        assert not re.search(r"[a-z]_[a-z]|[a-z]\.[a-z]", row["detail"]), row["detail"]
        assert row["decides"] == bool({row["left"]["verdict"], row["right"]["verdict"]} & consistency.DECIDING)


@needs_node
def test_the_evidence_line_counts_and_links_the_ones_that_decide():
    found = _every_disagreement()
    deciding = sum(row["decides"] for row in found)
    assert deciding > 0
    out = _node(
        """
const { partTrust } = await import("./tests/viewer.mjs");
const read = (violations) => {
  // `UX-4660`: the chapter's own answer counts them, and the row under it lists them.
  const payload = { schema: "x", confidence: { primary: 1, band: "high" }, violations };
  const said = partTrust.answer({ payload }).match(/\d+ verdicts? disagrees?/);
  return said ? [said[0], partTrust.draw({ payload, schemas: {} }).filter(Boolean).some((row) => row.id === "violations")] : null;
};
const one = given.found.find((row) => row.decides);
console.log(JSON.stringify([read(given.found), read([one]), read([{ ...one, decides: false }]), read([])]));
""",
        found=found,
    )
    assert out[0] == [f"{deciding} verdicts disagree", True]
    assert out[1][0].startswith("1 verdict disagrees")
    assert out[2] is None and out[3] is None


def test_the_table_leaves_the_payloads_keys_to_the_json():
    undrawn = schemas.schema(schemas.ANALYZE)["properties"]["violations"]["bga:undrawn"]
    assert {"pair", "left", "right"} <= set(undrawn)


@needs_node
@pytest.mark.parametrize("rows", [1, 2])
def test_and_neither_one_row_nor_two_draws_them(rows):
    text = _node(
        """
const { renderSection } = await import("./bga/viewer/sections.js");
console.log(JSON.stringify(renderSection("violations", given.rows, given.node).textContent));
""",
        rows=_every_disagreement()[:rows],
        node=schemas.schema(schemas.ANALYZE)["properties"]["violations"],
    )
    assert "The diagnosis" in text or "The wall-clock" in text or "What the machine" in text, text
    assert "headline." not in text and "_vs_" not in text, text


# ----------------------------------------------------------------- UX-2930


@pytest.fixture(scope="module")
def macro_micro():
    return bga_view.payloads(str(REPO / "tests/fixtures/macro_micro/run"))["report.json"]


def test_a_cards_notes_do_not_repeat_its_worth(macro_micro):
    several = 0
    for entry in macro_micro["element_join"]:
        advice = entry.get("recommendations") or []
        notes = [a.get("note") or a["text"] for a in advice]
        several += len(notes) > 1 and "of the critical path" in advice[0]["text"]
        assert not any("of the critical path" in n or "envelope above" in n for n in notes), notes
        assert all(a["note"][:1].isupper() for a in advice if "note" in a), notes
        assert len({n.split(",")[0] for n in notes}) == len(notes), notes
    assert several


def test_an_absent_measurement_is_info():
    joined = correlate(
        _analysis(critical_path=["core.bst"], opportunities=[("core.bst", 0.25, 25.0)]),
        _native(
            parallelism=[{"element": "core.bst", "requested_jobs": 4, "findings": []}],
            cpu={"core.bst": {"cpu_per_wall_second": 3.8, "coverage": 1.0}},
        ),
    )
    (absent,) = [a for a in joined["actionable"][0]["recommendations"] if a["id"] == "serial-share-unknown"]
    assert absent["severity"] == "info" and absent["note"].startswith("3.80 cores busy"), absent


# ----------------------------------------------------------------- UX-2932


def test_slot_time_is_not_called_cpu_and_the_cores_stand_beside_it(macro_micro):
    node = schemas.schema(schemas.ANALYZE)["properties"]["utilisation"]["properties"]
    for key in ("capacity_cpu_us", "useful_share", "idle_share", "wasted_share"):
        assert "slot" in node[key]["title"].lower() and "cpu" not in node[key]["title"].lower(), key
    capacity = macro_micro["capacity_recommendation"]
    share = macro_micro["utilisation"]["cores_busy_share"]
    assert share == pytest.approx(capacity["cores_busy"] / capacity["host_cpu_count"])
    assert node["cores_busy_share"]["title"] == "Cores busy"


# ----------------------------------------------------------------- UX-2933


@pytest.mark.medium
@needs_browser
def test_the_decision_and_its_runbook_fit_two_pages_and_the_print_is_bounded(tmp_path):
    page = pages.two_plane_uri(shape=("--layers", "8", "--width", "14"))
    after_the_runbooks_heading = """
(() => {
  // `UX-4494`: the fixes and what to run next are one list.
  let at = document.querySelector('#decision [aria-label="What should I run next?"]');
  for (; at !== document.body; at = at.parentElement) while (at.nextElementSibling) at.nextElementSibling.remove();
})()
"""
    held = """
(() => { const all = document.querySelectorAll("section[data-element]").length;
  const shown = [...document.querySelectorAll("section[data-element]")].filter((s) => getComputedStyle(s).display !== "none").length;
  const note = document.querySelector("[data-print-held]");
  return { all, shown, note: getComputedStyle(note).display !== "none" && note.textContent }; })()
"""
    with Browser(chrome) as browser:
        # `macro_micro`: its actions carry the most pairs of the committed pages.
        dense = pages.export_uri(pages.FIXTURES["macro_micro"], tmp_path)
        assert browser.printed_pages(dense, after_the_runbooks_heading) <= 2
        assert browser.printed_pages(page) <= PAGES_BOUND
        paper = browser.measure(page, held, width=718, media="print")
        screen = browser.measure(page, held)
    assert paper["shown"] == 5 < paper["all"], paper
    assert paper["note"].startswith(f"{paper['all'] - 5} more element cards"), paper
    assert screen["shown"] == screen["all"] and screen["note"] is False, screen


# ----------------------------------------------------------------- UX-2935


def test_counts_commands_and_sizes_read_as_the_page_writes_them():
    assert plural(3869626, "process", "processes") == "3,869,626 processes"
    assert plural(1, "element") == "1 element"
    long = "gcc -c " + " ".join(f"file{i}.c" for i in range(30))
    cut = shown.command(long)
    assert cut.endswith(" …") and long.startswith(cut[:-2]) and long[len(cut) - 2] == " " and len(cut) <= 62
    assert shown.command("make") == "make"
    assert [shown.bytes_(n) for n in (0, 1023, 1024, 2_037_760_000)] == ["0 B", "1023 B", "1.0 KiB", "1.9 GiB"]


@needs_node
def test_a_size_reads_the_same_in_a_sentence_and_a_cell():
    sizes = [0, 1023, 1024, 1536, 380_000_000, 2_037_760_000]
    drawn = _node(
        """
const { bytes } = await import("./bga/viewer/format.js");
console.log(JSON.stringify(given.sizes.map((n) => bytes(n))));
""",
        sizes=sizes,
    )
    assert [shown.bytes_(n) for n in sizes] == drawn


def test_the_runbook_names_an_absolute_project(tmp_path, monkeypatch):
    run = pages.two_plane_run(tmp_path, shape=("--layers", "3", "--width", "3"), name="p", runs=1)
    monkeypatch.chdir(tmp_path / "p")
    report = json.loads(
        subprocess.run(
            ["python3", "-m", "bga.cli", "analyze", os.path.relpath(run), "--format", "json"],
            capture_output=True,
            text=True,
            env=dict(os.environ, PYTHONPATH=str(REPO)),
            check=True,
        ).stdout
    )
    said = json.dumps(report["next_steps"])
    assert str(tmp_path / "p") in said, said


# ----------------------------------------------------------------- UX-2936

_ASK = """
const { QUESTIONS, requirementLine } = await import("./bga/viewer/questions.js"); const { renderQuestions } = await import("./bga/viewer/perfetto_questions.js");
const { el } = await import("./bga/viewer/format.js");
const { investigateButton } = await import("./bga/viewer/findings.js");
const reads = QUESTIONS.filter((q) => q.sql.includes("native-process"));
const said = (planes) => QUESTIONS.filter((q) =>
  requirementLine(q, el, new Set(), planes)?.getAttribute("data-needs") === "processes").map((q) => q.id);
"""


@needs_node
def test_every_process_query_says_when_the_timeline_holds_none():
    out = _node(
        _ASK
        + """
console.log(JSON.stringify({ reads: reads.map((q) => q.id), one: said(["1"]), both: said(["1", "2"]), unsaid: said(null) }));
"""
    )
    assert out["reads"] and out["one"] == out["reads"]
    assert out["both"] == [] and out["unsaid"] == []


@needs_node
def test_one_list_says_it_once_and_every_button_keeps_the_sentence():
    # Three rows of it took the phone's first decision past its wheel budget.
    out = _node(
        _ASK
        + """
const { renderFindings } = await import("./bga/viewer/findings.js");
document.body.setAttribute("data-trace-planes", "1");
const rows = [1, 2, 3].map((n) => ({ id: "time-concentration", trace_query: reads[0].id, severity: "high", title: `t${n}`, detail: [], elements: [`e${n}.bst`] }));
const section = renderFindings(rows, () => {});
const all = (sel) => [...section.querySelectorAll(sel)];
console.log(JSON.stringify({ notes: all(".query-needs").length,
  titles: all(".investigate").map((w) => w.children[0].getAttribute("title")) }));
"""
    )
    assert out["notes"] == 1, out
    assert len(out["titles"]) == 3 and all(t and "raw Plane 2 log" in t for t in out["titles"]), out


def _served_run(run):
    httpd, url = bga_view.serve(str(run))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/run.json", timeout=30) as answer:
            return json.load(answer)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_served_run_says_which_planes_its_timeline_holds(tmp_path):
    run = pages.two_plane_snapshot(tmp_path)
    assert _served_run(run)["trace_planes"] == ["1", "2"]
    (run.parent / "plane2.log.gz").unlink()
    assert _served_run(run)["trace_planes"] == ["1"]
