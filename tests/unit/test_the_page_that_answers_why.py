"""UX-202: "why is my build slow", answered at the top.

Two pieces, and one rule holding both together: **no viewer
arithmetic.** Every number the overview shows is read from a published
field. A gap the JSON does not carry enters `analyze/v2` first, where
the text renderer, CI and every external consumer get it too — which is
Direction 7's rule, and what makes the waterfall a *reading* of the
report rather than a second opinion about it.

Two fields entered the payload for this, both additive (`UX-190`'s
rule, so no version bump): `confidence.band` — already derived by
`findings.py` for its own headline, and a viewer computing "is 0.87
high?" would be a second copy of the thresholds — and
`run_instance.incomplete_reason`, the one `UX-185` accessor published
rather than left for a consumer to re-derive from `build_outcome`.
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess

import pytest

from bga import schemas

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"
REAL = "examples/06-macro-micro-optimization/.bga/runs/20260821T170127Z/run"
node = shutil.which("node")
needs_node = pytest.mark.skipif(node is None, reason="node is not installed")


def _report(run=GOLDEN):
    from bga.cli import main

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        main(["analyze", run, "--format", "json"])
    return json.loads(buffer.getvalue())


def _render(fn, payload):
    script = _HARNESS % (fn, json.dumps(payload))
    result = subprocess.run(
        [node, "--input-type=module", "-e", script], capture_output=True, text=True, cwd=os.getcwd(), timeout=60
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _dig(payload, path):
    """`attribution.idle_us` -> the value, or KeyError."""
    node_ = payload
    for part in path.split("."):
        node_ = node_[part]
    return node_


@needs_node
class TestTheOverviewReadsRatherThanComputes:
    """The acceptance's centrepiece: every rendered number equals a
    field in `report.json`, byte for byte."""

    @pytest.mark.parametrize(
        "run",
        [
            GOLDEN,
            pytest.param(
                REAL, marks=pytest.mark.skipif(not os.path.isdir(REAL), reason="no real capture in this tree")
            ),
        ],
    )
    def test_every_number_is_a_published_field(self, run):
        payload = _report(run)
        out = _render("lost", payload)
        assert out["bars"], "the row rendered nothing"
        for bar in out["bars"]:
            field = bar["field"]
            assert field, bar
            published = _dig(payload, field)
            assert float(bar["raw"]) == float(published), f"{field}: rendered {bar['raw']}, payload says {published}"

    def test_it_shows_the_gaps_and_the_floor_under_them(self):
        """`UX-4658`: what no element was building in, longest first, and what a better schedule could win back."""
        payload = _report()
        payload["attribution"].update(resource_wait_us=5_000_000, idle_us=9_000_000, untracked_head_us=0)
        payload["floors"]["certified_headroom"] = 4_000_000
        fields = [bar["field"] for bar in _render("lost", payload)["bars"]]
        assert fields[:2] == ["attribution.idle_us", "attribution.resource_wait_us"], fields
        assert fields[-1] == "floors.certified_headroom" and "attribution.untracked_head_us" not in fields, fields

    def test_the_chain_is_never_called_lost(self):
        payload = _report()
        assert payload["attribution"]["execution_on_chain_us"] > 0
        assert "attribution.execution_on_chain_us" not in {bar["field"] for bar in _render("lost", payload)["bars"]}

    def test_a_payload_without_attribution_renders_nothing(self):
        """Rather than a row of no waits, which claims there were none."""
        out = _render("lost", {"schema": schemas.ANALYZE, "total_duration_us": 10})
        assert out["rendered"] is False


@needs_node
class TestTheEvidenceHeader:
    def test_it_states_what_the_capture_supports(self):
        payload = _report()
        said = _render("checks", payload)["said"]
        assert f"{payload['confidence']['task_count']} recorded tasks were timed" in said, said

    def test_the_band_comes_from_the_payload_not_from_a_threshold_here(self):
        payload = _report()
        payload["confidence"]["band"] = "peculiar"
        assert _render("answer", payload)["said"].startswith("Peculiar confidence")

    @pytest.mark.parametrize("reason", ["failed", "interrupted", "suspended"])
    def test_each_incompleteness_gets_the_banner(self, reason):
        """`UX-207`: from `renderVerdict`, now the only place a refusal
        is drawn."""
        payload = _report()
        payload["run_instance"]["incomplete_reason"] = reason
        out = _render("renderVerdict", payload)
        assert out["incomplete"] == reason, out
        assert out["banner"], "the run says nothing about not being a measurement"

    @pytest.mark.parametrize("reason", ["failed", "interrupted", "suspended"])
    def test_the_refusal_is_drawn_exactly_once(self, reason):
        """`UX-207`'s named defect: the same claim rendered twice, once
        by `renderVerdict` and once by `renderEvidence`, in different
        words. Measured at two `data-incomplete` nodes on an interrupted
        fixture before this."""
        payload = _report()
        payload["run_instance"]["incomplete_reason"] = reason
        banners = _render("renderVerdict", payload)["incomplete_count"] + _render("checks", payload)["incomplete_count"]
        assert banners == 1, (
            f"{banners} refusal banners for one run - a reader meets the "
            f"same sentence twice and wonders which is the answer"
        )

    def test_plane2_coverage_is_stated_when_plane_2_was_there(self):
        payload = _report()
        payload["plane2_coverage"] = {"processes": 813, "opens_coverage": 1.0}
        payload["cpu_time"] = {"measured_processes": 800, "unmeasured_processes": 13}
        said = _render("checks", payload)["said"]
        assert "800 of 813" in said and "Nothing was read inside" not in said, said

    def test_no_plane_2_report_means_no_coverage_row(self):
        """Rather than a 0% row, which claims the hook saw nothing when
        the truth is that nobody looked."""
        said = _render("checks", _report())["said"]
        assert "Nothing was read inside the elements" in said and "CPU was read" not in said, said

    def test_a_finished_run_gets_no_banner(self):
        out = _render("renderVerdict", _report())
        assert out["incomplete"] is None
        assert not out["banner"]

    def test_every_reason_python_can_publish_has_a_sentence_here(self):
        """`incomplete_reason` is `UX-185`'s one accessor so a consumer
        cannot handle one reason and forget the others. This page is a
        consumer: a fourth reason added there without a sentence here
        would render `This run is <reason>.` and explain nothing."""
        import ast
        import inspect
        import textwrap

        from bga.ingest.models import RunContext

        tree = ast.parse(textwrap.dedent(inspect.getsource(RunContext.incomplete_reason.fget)))
        published = {
            n.value.value
            for n in ast.walk(tree)
            if isinstance(n, ast.Return) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
        }
        assert published, "could not read the reasons out of the accessor"

        source = open("bga/viewer/views.js").read()
        block = source.split("export const INCOMPLETE = {", 1)[1].split("};", 1)[0]
        described = set(re.findall(r"^\s*(\w+):", block, re.M))
        assert published <= described, f"published but never explained on the page: {published - described}"

    def test_the_three_sentences_agree_with_the_python_side(self):
        out = _render(
            "renderVerdict",
            {
                "schema": schemas.ANALYZE,
                "run_instance": {"incomplete_reason": "suspended"},
                "confidence": {"primary": 0.9},
            },
        )
        from bga import suspend

        # Not a string compare of the whole sentence - the CLI's carries
        # a measured duration this page does not have - but the claim
        # both make must be the same one.
        assert "not measurements" in out["banner"]
        assert "not measurements" in suspend.describe({"suspended_seconds": 900})


class TestTheTwoFieldsEnteredTheSchema:
    def test_confidence_band_is_published_and_declared(self):
        payload = _report()
        assert payload["confidence"]["band"] in ("high", "medium", "low")
        declared = schemas.schema(schemas.ANALYZE)["properties"]["confidence"]
        assert "band" in declared["properties"]

    def test_the_band_is_the_one_findings_uses(self):
        """A second copy of the thresholds is the defect this avoids."""
        from bga.findings import confidence_band

        payload = _report()
        assert payload["confidence"]["band"] == confidence_band(payload["confidence"]["primary"])

    def test_plane2_coverage_is_published_and_declared(self, tmp_path):
        """Through `bga view`, which finds the sibling report the store
        wrote beside the run.

        `UX-213`: this used to run only where the real capture lived, so
        the whole Plane 2 half of the evidence header was guarded on one
        machine. The store's *shape* is what matters here - a `run/`
        directory with `plane2.json` beside it - and that is cheap to
        build, so the guard now assembles one from the golden fixture
        rather than waiting for a 595 KB capture nobody committed.
        """
        from tools.bga_view import payloads

        snapshot = tmp_path / "20260101T000000Z"
        shutil.copytree(GOLDEN, snapshot / "run")
        (snapshot / "plane2.json").write_text(
            json.dumps(
                {
                    "by_element": {},
                    "stream_coverage": {
                        "processes": 7,
                        "opens_coverage": 1.0,
                        "by_coverage": {"hook-only": 7},
                        "cpu_disagreement_count": 0,
                    },
                }
            )
        )

        served = payloads(str(snapshot / "run"))["report.json"]
        coverage = served.get("plane2_coverage")
        assert coverage, "bga view served no Plane 2 coverage for a run that has one"
        assert coverage["processes"] == 7
        assert "plane2_coverage" in schemas.schema(schemas.ANALYZE)["properties"]

    @pytest.mark.skipif(not os.path.isdir(REAL), reason="no real capture here")
    def test_plane2_coverage_on_the_real_capture(self):
        """The same property against a capture with 813 real processes,
        where one exists. Extra coverage, never the only coverage."""
        from tools.bga_view import payloads

        coverage = payloads(REAL)["report.json"].get("plane2_coverage")
        assert coverage and coverage["processes"] > 0

    def test_a_run_without_plane_2_publishes_no_coverage(self):
        assert "plane2_coverage" not in _report(), (
            "absence is the claim: 'not looked at' is not 'looked at and saw nothing'"
        )

    def test_incomplete_reason_is_published_when_there_is_one(self, tmp_path):
        run = tmp_path / "run"
        shutil.copytree(GOLDEN, run)
        os.remove(run / "expected_output.json")
        context = json.loads((run / "run-context.json").read_text())
        context["build_outcome"] = {"interrupted": True}
        (run / "run-context.json").write_text(json.dumps(context))

        payload = _report(str(run))
        assert payload["run_instance"]["incomplete_reason"] == "interrupted"

    def test_a_finished_run_publishes_no_reason(self):
        assert "incomplete_reason" not in _report()["run_instance"], (
            "absence is the claim; a key saying 'None' is a different one"
        )


_HARNESS = r"""
globalThis._makeNode ??= (await import(process.env.BGA_DOM_SHIM)).makeNode;
globalThis._installDocument ??= (await import(process.env.BGA_DOM_SHIM)).installDocument;

function make(tag) {
  const node = _makeNode(tag);
  return node;
}
// `app.js` boots itself when `#report` exists; it must not here.
_installDocument();

const views = await import("./tests/viewer.mjs");
const app = await import("./tests/viewer.mjs");
// `UX-207` moved the refusal banner out of the evidence header and into
// `renderVerdict`, which returns a *list* of banners - so the harness
// drives either module, and the banner *count* is what one of these
// tests is now about.
const name = "%s";
const payload = %s;
const context = { payload, run: {}, schemas: {}, served: false, ask: () => null };
const rowOf = (part, id) => {
  const row = part.draw(context).find((node) => node?.id === id) ?? null, fold = row?.querySelector("details");
  if (fold) { fold.open = true; fold.dispatchEvent({ type: "toggle" }); }
  return row;
};
const produced = name === "renderVerdict" ? app.renderVerdict(payload)
  : name === "answer" ? [Object.assign(_makeNode("p"), { textContent: views.partTrust.answer(context) })]
  : [name === "lost" ? rowOf(views.partTime, "attribution") : views.trustChecks(payload)];
const node = produced.length === 1
  ? produced[0] : { children: produced.filter(Boolean) };

const bars = [];
let incomplete = null, banner = "", incompleteCount = 0;
(function walk(n) {
  if (!n) return;
  if (n.attrs?.["data-field"] && n.attrs["data-raw"]) bars.push({ field: n.attrs["data-field"], raw: n.attrs["data-raw"] });
  if (n.attrs && n.attrs["data-incomplete"]) {
    incomplete = n.attrs["data-incomplete"];
    // The sentence lives in a child `<p>` now, not on the banner node
    // itself, so the text is gathered from the subtree. Reading only
    // `n.textContent` reported an empty banner for a banner that was
    // rendering perfectly well.
    banner = (function text(x) {
      return (x.textContent ?? "")
        + (x.children ?? []).map(text).join(" ");
    })(n).trim();
    incompleteCount += 1;
  }
  (n.children ?? []).forEach(walk);
})(node);

console.log(JSON.stringify({
  rendered: Boolean(node), bars, said: node?.textContent ?? "", incomplete, banner,
  incomplete_count: incompleteCount,
}));
"""


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
