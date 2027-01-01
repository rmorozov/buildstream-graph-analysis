"""`UX-4661`: what changed since an earlier build is rows, each saying its answer while it is shut, in the comparison's own order."""

import json
import os
import subprocess

import pytest

from tests.viewer_source import VIEWER

REPO = VIEWER.parents[1]
_ROWS = """
const shim = await import(process.env.BGA_DOM_SHIM);
globalThis._makeNode ??= shim.makeNode;
shim.installDocument();
const { partCompare, fillRows } = await import("./tests/viewer.mjs");
const all = (n, p, f = []) => { if (p(n)) f.push(n); (n.children ?? []).forEach((c) => all(c, p, f)); return f; };
const rows = partCompare.draw(JSON.parse(process.env.CTX)).filter(Boolean);
const lines = (n) => all(n, (c) => c.attrs.class === "bar-line").map((c) => c.children.map((one) => one.textContent));
console.log(JSON.stringify(rows.map((row) => {
  const shut = row.querySelector("details").hasAttribute("data-unread");
  fillRows(row);
  return { id: row.attrs.id, shut, question: row.querySelector("h3").textContent, tones: all(row, (n) => n.attrs["data-tone"] && n.tagName === "span").map((n) => n.attrs["data-tone"]),
    from: all(row, (n) => n.style.getPropertyValue("--from") !== "").map((n) => Number(n.style.getPropertyValue("--from"))),
    answer: row.querySelector("[data-role=section-answer]").textContent, absent: row.querySelector("[data-role=section-answer]").attrs.class.includes("empty-population"), lines: lines(row), links: all(row, (n) => n.tagName === "a").map((n) => n.attrs.href) };
})));
"""


def _drawn(**ctx):
    given = {"run": {}, "comparison": None, "store": None, "aggregate": None, "served": False, **ctx}
    env = {**os.environ, "BGA_DOM_SHIM": (REPO / "tests/dom_shim.mjs").as_uri(), "CTX": json.dumps(given)}
    done = subprocess.run(
        ["node", "--input-type=module", "-e", _ROWS], capture_output=True, text=True, cwd=REPO, env=env, timeout=60
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return {row["id"]: row for row in json.loads(done.stdout)}


def _element(uid, before, now, presence="both", residual=None):
    delta = now - before if presence == "both" else None
    given = {"element_uid": uid, "baseline_us": before, "candidate_us": now, "delta_us": delta}
    return given | {"presence": presence, "residual_us": residual}


#: Ranked by the comparison in an order no figure of a row gives, so that a sort on the page shows.
_DELTAS = {
    "rows": [
        _element("b.bst", 1_000_000, 2_000_000),
        _element("a.bst", 1_000_000, 5_000_000, residual=3_000_000),
        _element("c.bst", 3_000_000, 1_000_000),
        _element("n.bst", None, 4_000_000, "not_built_in_baseline"),
    ],
    "counts": {"grew": 2, "shrank": 1, "unchanged": 0, "not_built_in_baseline": 1},
    "banded": False,
}


def _pair(candidate_us, **band):
    held = {
        "low_us": 90_000_000,
        "high_us": 110_000_000,
        "observed_low_us": 80_000_000,
        "observed_high_us": 130_000_000,
    }
    return {"element_deltas": _DELTAS, "baseline_band": held | band, "candidate": {"total_duration_us": candidate_us}}


def test_the_elements_keep_the_order_and_the_counts_of_the_comparison():
    row = _drawn(comparison=_pair(100_000_000))["culprits"]
    assert row["shut"] and row["answer"] == "Of 4 elements, 2 took longer, 1 shorter, 1 not built last time."
    assert [line[0] for line in row["lines"]] == [
        "b.bst",
        "a.bst 3.0 s beyond what every element moved",
    ]


@pytest.mark.parametrize(
    ("took_us", "said"),
    [
        (100_000_000, "Yes, it is 1.7 min; the usual range is 1.5 min to 1.8 min."),
        (
            120_000_000,
            "It cannot be said: it is outside the usual range, but earlier builds went as far. It is 2.0 min;",
        ),
        (200_000_000, "No, it is outside the usual range: 3.3 min;"),
    ],
)
def test_the_length_is_judged_in_one_sentence(took_us, said):
    assert _drawn(comparison=_pair(took_us))["band"]["answer"].startswith(said)


def test_a_range_that_reaches_under_nothing_starts_at_nothing():
    row = _drawn(comparison=_pair(100_000_000, low_us=-50_000_000))["band"]
    assert "-" not in row["answer"] and "up to 1.8 min" in row["answer"], row["answer"]
    assert min(row["from"]) == 0, "the bar starts left of its own line"


def test_a_refusal_stands_where_the_answer_would():
    row = _drawn(run={"comparison_unavailable": "No earlier run is one to judge by."})["band"]
    assert row["answer"] == "It was not judged. No earlier run is one to judge by."
    assert row["absent"], "an empty section's own sentence carries the mark the journey reads it by"


def test_the_builds_are_newest_first_and_open_their_own_report():
    stamps = [f"2026010{n}T000000Z" for n in (1, 2, 3)]
    snapshots = [
        {"stamp": stamp, "total_duration_us": n * 10_000_000, "incomplete_reason": "failed" if n == 2 else None}
        for n, stamp in enumerate(stamps, 1)
    ]
    store, run = {"snapshots": snapshots, "count": 5}, {"run": f"/p/.bga/runs/{stamps[2]}/run", "payloads": ["many"]}
    row = _drawn(store=store, run=run, served=True)["store-trend"]
    assert row["answer"] == "The last 3 of 5: 10.0 s to 30.0 s.", "a build that did not finish is no length"
    assert [line[0] for line in row["lines"]] == [
        "2026-01-03 00:00 this build",
        "2026-01-02 00:00 failed",
        "2026-01-01 00:00",
    ]
    assert row["links"] == [f"?run={stamps[1]}", f"?run={stamps[0]}", "many.html"]
    assert _drawn(store=store, run=run)["store-trend"]["links"] == [], "a saved page has no other build to open"
