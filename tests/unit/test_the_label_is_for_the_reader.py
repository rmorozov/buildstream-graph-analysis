"""UX-351: a label does not print the unit its value already carries.

`title(key)` turned a payload key into a label by replacing
underscores with spaces. `UX-341` made every duration key end `_us`
and every memory key end `_bytes` - right for the contract, and it put
this on the page:

```text
Execution on chain us    43.2 s   Time the chain's own elements spent...
Dependency wait us        0 ms    Time a chain element spent ready but...
Idle us                   0 ms    Time with nothing running at all.
```

"Execution on chain us" is not English, and the `us` is answering a
question the number beside it has already answered. Measured on the
exported report when this was filed: **12 such labels on golden, 16 on
`macro_micro`**.

The rule is keyed by the *quantity*, not by the suffix: `_us` comes
off a `duration_us` and stays on anything else. `TestTheRuleIsTheDecl`
below is the half that holds that distinction - a key spelled like a
duration and declared a `count` keeps every token it has, because
there the suffix is telling the reader something true and surprising.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

from browser import NO_BROWSER, Browser, find_chrome
from pages import every_table, snapshot_copy

FIXTURES = {
    "golden": REPO / "tests/fixtures/golden/mixed_task_kinds",
    "macro_micro": REPO / "tests/fixtures/macro_micro/run",
}
chrome = find_chrome()
node = shutil.which("node")
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")

#: The trailing token each quantity accounts for, as the reader would
#: read it - the label spelling of `format.js`'s `UNIT_SUFFIX`, which
#: is the table under test. Only the quantities whose *rendered value*
#: spells its unit: a `count` renders as a bare number, so "Process
#: count" is telling a reader something `1,204` does not.
UNIT_TOKEN = {
    "duration_us": "us",
    "seconds": "seconds",
    "bytes": "bytes",
    "megabytes": "mb",
    "kilobytes": "kb",
    "share": "share",
    "percent": "pct",
}

_LABELS = every_table("""
(() => {
  // `UX-347`'s chapters fold. Open them: this is a claim about every
  // label in the document, not about the ones drawn right now.
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
  }
  // The `<dt>` carries `UX-317`'s `?` marker inside it, so the label is
  // the term's own text - otherwise "Category us?" reads as ending in
  // a question mark and slips past every check below.
  const own = (node) => [...node.childNodes]
    .filter((n) => n.nodeType === 3)
    .map((n) => n.textContent).join("").trim();
  const numeric = (node) => {
    if (!node) return false;
    if (node.querySelector?.(".num")) return true;
    const raw = node.getAttribute?.("data-raw");
    return raw !== null && raw !== undefined && raw !== ""
      && Number.isFinite(Number(raw));
  };
  const out = [];
  for (const node of document.querySelectorAll("dt[data-key]")) {
    out.push({ key: node.getAttribute("data-key"), label: own(node),
               // A term whose value is a sentence carries no unit for
               // the label to repeat; one whose value is a number does.
               numeric: numeric(node.nextElementSibling) });
  }
  // `UX-1252`: a folded run of zero rows keeps each label, as a span in its one sentence.
  for (const node of document.querySelectorAll("dt[data-none] + dd > span[data-key]")) {
    out.push({ key: node.getAttribute("data-key"), label: own(node).replace(/[,.]$/, ""), numeric: true });
  }
  for (const node of document.querySelectorAll("th[data-column]")) {
    const column = node.getAttribute("data-column");
    const cell = node.closest("table")?.querySelector(
      `td[data-column="${CSS.escape(column)}"]`);
    // `UX-1190`: a sortable header's label is its sort button's text.
    const sort = node.querySelector(":scope > button.th-sort");
    out.push({ key: column, label: own(sort ?? node), numeric: numeric(cell) });
  }
  // `UX-4660`: a line of the list of every figure is a label and its value.
  for (const node of document.querySelectorAll("[data-figure]")) {
    out.push({ key: node.dataset.figure.split(".").at(-1), label: node.children[1].firstChild.textContent.trim(),
               numeric: numeric(node.children[2]) });
  }
  return out;
})()
""")

#: Every *declared* quantity in the payload, by the key it is declared
#: on - both channels, resolved through the page's own helpers, which
#: is the same walk `UX-343`'s and `UX-345`'s censuses make. A name can
#: legitimately be declared more than once (`total_duration_us` sits at
#: six paths), so this collects a set per name.
_CENSUS = r"""
globalThis._makeNode ??= (await import(process.env.BGA_DOM_SHIM)).makeNode;
globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;
_installDocument();
const v = await import(process.env.BGA_VIEWER);
const fs = await import("node:fs");
const payload = JSON.parse(fs.readFileSync(process.env.BGA_PAYLOAD, "utf8"));
const schemas = JSON.parse(fs.readFileSync(process.env.BGA_SCHEMAS, "utf8"));

const found = {};
const note = (key, quantity) => {
  if (!quantity) return;
  (found[key] ??= []).includes(quantity) || found[key].push(quantity);
};
function columnsOf(node) {
  const out = new Map();
  for (const spec of v.hintsOf(node)["bga:columns"] ?? []) {
    if (spec && typeof spec === "object" && spec.key) {
      out.set(spec.key, spec.quantity);
      note(spec.key, spec.quantity);
    }
  }
  return out;
}
function walk(value, node, path, columns) {
  note(path[path.length - 1], v.hintsOf(node)["bga:quantity"]);
  if (value && typeof value === "object" && !Array.isArray(value)) {
    const here = columnsOf(node);
    for (const [k, sub] of Object.entries(value)) {
      walk(sub, v.childNode(node, k), path.concat(k), here.size ? here : columns);
    }
  } else if (Array.isArray(value)) {
    const here = columnsOf(node);
    const items = v.childNode(node, "__item__");
    for (const sub of value) {
      walk(sub, items, path.concat("[]"), here.size ? here : columns);
    }
  } else if (typeof value === "number" && Number.isFinite(value)) {
    const key = path[path.length - 1];
    note(key, columns && columns.get(key));
  }
}
walk(payload, schemas[payload.schema], [], null);
console.log(JSON.stringify(found));
"""

#: `title()` alone, over the cases the rule is a rule about.
_TITLES = r"""
const v = await import(process.env.BGA_VIEWER);
const cases = JSON.parse(process.env.BGA_CASES);
console.log(JSON.stringify(cases.map(([key, kind]) => v.title(key, kind))));
"""


def _run(script, env):
    done = subprocess.run(
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=120,
        env={
            **os.environ,
            "BGA_DOM_SHIM": (REPO / "tests/dom_shim.mjs").as_uri(),
            "BGA_VIEWER": (REPO / "tests/viewer.mjs").as_uri(),
            **env,
        },
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


def _declared(label):
    """`{key: [quantity, ...]}` for every declaration in the payload."""
    from bga import schemas
    from tools.bga_view import payloads

    scratch = pathlib.Path(tempfile.mkdtemp())
    (scratch / "payload.json").write_text(json.dumps(payloads(str(FIXTURES[label]))["report.json"]))
    (scratch / "schemas.json").write_text(json.dumps({name: schemas.schema(name) for name in schemas.names()}))
    return _run(_CENSUS, {"BGA_PAYLOAD": str(scratch / "payload.json"), "BGA_SCHEMAS": str(scratch / "schemas.json")})


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    import tools.bga_view as view

    made = {}
    for name, fixture in FIXTURES.items():
        run = snapshot_copy(fixture, tmp_path_factory.mktemp(f"label-{name}"))
        page = tmp_path_factory.mktemp(f"label-page-{name}") / "report.html"
        view.export(str(run), str(page))
        made[name] = page.as_uri()
    return made


@needs_browser
@needs_node
@pytest.mark.medium
@pytest.mark.parametrize("label", sorted(FIXTURES))
class TestNoLabelPrintsWhatItsValueCarries:
    def test_no_rendered_label_ends_in_a_unit_its_quantity_carries(self, browser, pages, label):
        """The acceptance, on the shape a reader is handed. Every
        rendered term and column header, against what the payload
        declares that key to be."""
        declared = _declared(label)
        drawn = browser.measure(pages[label], _LABELS, 1440, 900)
        assert drawn, f"{label}: the page draws no labelled terms at all"
        bad = []
        for item in drawn:
            # The population the acceptance names: a term whose *value*
            # carries the unit. A key drawn beside a sentence -
            # `attribution_hints` is eight of them, keyed by the metric
            # each sentence explains - repeats nothing, because the
            # sentence spells no unit for the label to duplicate.
            if not item["numeric"]:
                continue
            for quantity in declared.get(item["key"], []):
                token = UNIT_TOKEN.get(quantity)
                if token and item["label"].lower().endswith(f" {token}"):
                    bad.append((item["label"], item["key"], quantity))
        assert bad == [], (
            f"{label}: {len(bad)} label(s) print a unit their declared quantity already carries: {sorted(set(bad))[:8]}"
        )

    def test_the_labels_are_still_labels(self, browser, pages, label):
        """The other direction. Trimming a token off a key must not
        leave an empty `<dt>`, and the population has to stay the size
        it was - a rule that silently dropped terms would pass the
        clause above perfectly."""
        drawn = browser.measure(pages[label], _LABELS, 1440, 900)
        empty = [item for item in drawn if not item["label"]]
        assert empty == [], f"{label}: {len(empty)} label(s) render empty"
        # `UX-390` lowered this from 200 to 190: `attribution_hints`
        # stopped being a section of its own, so its eight labels left
        # the page - and they left because the *same eight buckets* now
        # carry their advice on the attribution row beside the number,
        # which `test_one_bucket_one_row.py` asserts sentence by
        # sentence. A floor is a floor, not a claim that no section
        # ever merges; what it is here for is the rule above silently
        # dropping terms, and 190 still catches that.
        # `UX-4488`: 188 on `golden`, a pair an answer says is no longer a row under it.
        # `UX-4495`: 178, ten more pairs said by the ten new answers over them.
        assert len(drawn) >= 175, f"{label}: only {len(drawn)} labelled terms on the page"


@needs_node
class TestTheRuleIsTheDeclaration:
    """Not a list of suffixes. The distinction is the whole item: a key
    named like a duration and declared as something else keeps its
    suffix, because there it is the surprising and true half of the
    label."""

    def test_the_suffix_comes_off_the_quantity_that_accounts_for_it(self):
        cases = [["explained_untracked_us", "duration_us"], ["peak_rss_bytes", "bytes"], ["useful_share", "share"]]
        assert _run(_TITLES, {"BGA_CASES": json.dumps(cases)}) == ["Explained untracked", "Peak RSS", "Useful"]

    def test_a_key_that_only_looks_like_a_duration_keeps_its_suffix(self):
        """`_us` on a `count` is not a unit the value spells - the
        number renders as `1204`, and a label reading "Retries" where
        the key is `retries_us` would hide a real oddity."""
        cases = [["retries_us", "count"], ["window_us", "ratio"], ["depth_bytes", "count"]]
        assert _run(_TITLES, {"BGA_CASES": json.dumps(cases)}) == ["Retries us", "Window us", "Depth bytes"]

    def test_a_count_and_a_ratio_keep_their_word(self):
        """The other half of the table's rule, and the one a later
        round is most likely to undo by tidying: `count` and `ratio`
        are quantities whose *rendered value* spells no unit - `1204`
        and `1.50x` - so the word in the label is the only thing
        saying what the number is."""
        cases = [["process_count", "count"], ["retry_count", "count"], ["inefficiency_ratio", "ratio"]]
        assert _run(_TITLES, {"BGA_CASES": json.dumps(cases)}) == ["Process count", "Retry count", "Inefficiency ratio"]

    def test_a_key_with_no_quantity_is_untouched(self):
        """Which is every label the page draws beside a sentence
        rather than a number."""
        cases = [["wall_clock_us", None], ["total_bytes", None]]
        assert _run(_TITLES, {"BGA_CASES": json.dumps(cases)}) == ["Wall clock us", "Total bytes"]

    def test_a_key_the_trim_would_empty_keeps_its_label(self):
        """No key in either fixture is only its own suffix, and an
        empty `<dt>` is worse than an ugly one - so the fallback is
        asserted directly rather than left to a payload to discover."""
        drawn = _run(
            _TITLES, {"BGA_CASES": json.dumps([["_us", "duration_us"], ["_bytes", "bytes"], ["us", "duration_us"]])}
        )
        assert all(name.strip() for name in drawn), drawn
        # The one without a leading underscore is not a suffix at all,
        # and comes through untouched.
        assert drawn[2] == "Us", drawn


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
