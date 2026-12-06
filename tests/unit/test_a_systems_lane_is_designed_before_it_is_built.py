"""`UX-1904`..`UX-1907`: a systems lane is designed and attacked before it is built, and patched at most twice.

holds: rules.md#a-systems-lane-is-designed-before-it-is-built-a-decision-with-proof-then-the-breakers-attacks-ux-1904-two-passes-with-a-new-high-in-the-lanes-code-send-it-back-to-the-architect-ux-1905-the-implementers-model-is-read-from-the-decision-ux-1906-a-review-fix-names-the-invariant-it-restores-ux-1907-from-round-208-every-run-the-lanes-session-included-is-a-priced-ledger-row-ux-1908
"""

import pathlib
import re
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_breaker_due as breaker
from tools import dev_track_model as track

AGENTS = REPO / ".claude/agents"


def _task(
    files,
    proof="Proof: the vault, written only by the broker",
    attacks="- a signal between take and give back",
    size="",
):
    lines = ["Route: x", f"Files:     {files}", size, proof]
    decision = "\n".join(line for line in lines if line)
    tail = f"\n## Attacks\n\n{attacks}\n" if attacks is not None else ""
    return f"# UX-1\n\n## Decision\n\n```text\n{decision}\n```\n{tail}\n## Outcome\n\nProof: in prose\n"


def _flat(path):
    return " ".join(path.read_text(encoding="utf-8").split()).replace("**", "")


class TestTheDesignGate:
    """`UX-1904`: `dev_breaker_due.py --design` refuses a systems row with no Proof: or no Attacks."""

    def test_a_designed_systems_row_passes(self):
        assert breaker.design_problems(_task("tools/jobserver/broker.py, tests/unit/test_x.py")) == []

    def test_a_systems_row_with_no_proof_is_refused(self):
        assert breaker.design_problems(_task("tools/native_trace/hook.c", proof="")) == [
            "no Proof: line in its Decision"
        ]

    def test_a_blank_proof_does_not_borrow_the_next_line(self):
        assert breaker.design_problems(_task("tools/jobserver/broker.py", proof="Proof:\nSplit: two")) == [
            "no Proof: line in its Decision"
        ]

    def test_a_proof_outside_the_decision_does_not_count(self):
        assert breaker.design_problems(_task("tools/jobserver/audit.py", proof="Route: y"))

    def test_a_systems_row_with_no_attacks_is_refused(self):
        problems = breaker.design_problems(_task("tools/jobserver/client/wrappers/_common.sh", attacks=None))
        assert problems == ["no ## Attacks section from the breaker's design pass"]
        assert breaker.design_problems(_task("tools/jobserver/ledger.py", attacks=""))

    def test_a_continued_files_line_is_read(self):
        text = _task("tests/unit/test_x.py,\n           tools/bst_native_build_tracer.py", proof="")
        assert breaker.design_problems(text)

    def test_a_row_with_no_decision_is_refused(self):
        assert breaker.design_problems("# UX-1\n\n## Motivation\n\ntools/jobserver/broker.py\n") == [
            "no ## Decision: nothing says it stays out of systems code"
        ]

    def test_a_row_outside_systems_code_needs_neither(self):
        assert breaker.design_problems(_task("bga/viewer/page.py", proof="", attacks=None)) == []

    def test_the_command_exits_one_on_a_refusal(self, tmp_path, capsys):
        good, bad = tmp_path / "good.md", tmp_path / "bad.md"
        good.write_text(_task("tools/jobserver/broker.py"), encoding="utf-8")
        bad.write_text(_task("tools/jobserver/broker.py", proof=""), encoding="utf-8")
        assert breaker.main(["--design", str(good)]) == 0
        assert breaker.main(["--design", str(good), str(bad)]) == 1
        assert "bad.md: no Proof:" in capsys.readouterr().out


class TestTheImplementerModel:
    """`UX-1906`: the model follows the design: sonnet high, opus medium on concurrent code, haiku when small."""

    @pytest.mark.parametrize(
        ("text", "want"),
        (
            ("# UX-1\n\n## Motivation\n\nx\n", ("session", "-")),
            (_task("tools/native_trace/hook.c", size="Size:      12 lines"), ("haiku", "medium")),
            (_task("tools/native_trace/hook.c"), ("opus", "medium")),
            (_task("tools/jobserver/shutdown.py, tests/unit/test_x.py"), ("opus", "medium")),
            (_task("tools/jobserver/audit.py", size="Size:      ~220 lines"), ("sonnet", "high")),
            (_task("bga/viewer/page.py"), ("sonnet", "high")),
        ),
    )
    def test_the_decision_picks_the_model(self, text, want):
        assert track.choose(text)[:2] == want

    def test_no_route_reaches_opus_at_low(self):
        source = (REPO / "tools/dev_track_model.py").read_text(encoding="utf-8")
        assert '"low"' not in source

    def test_the_implementer_brief_defaults_to_sonnet_at_high(self):
        head = re.match(r"^---\n(.*?)\n---\n", (AGENTS / "implementer.md").read_text(encoding="utf-8"), re.S).group(1)
        assert re.search(r"^model:\s*sonnet\s*$", head, re.M)
        assert re.search(r"^effort:\s*high\s*$", head, re.M)


class TestTheBriefsCarryTheRules:
    """`UX-1904`, `UX-1905`, `UX-1907` as the agents read them."""

    def test_the_architect_returns_proof_and_size(self):
        template = re.search(r"```text\n(.*?)```", (AGENTS / "architect.md").read_text(encoding="utf-8"), re.S).group(1)
        assert re.search(r"^Proof:", template, re.M) and re.search(r"^Size:", template, re.M)

    def test_the_architect_designs_the_lane_and_is_its_fork(self):
        body = _flat(AGENTS / "architect.md")
        assert "A systems lane is designed before it is built" in body
        assert "After two breaker passes that find a new High in code the lane wrote" in body

    def test_the_breaker_attacks_the_design_and_counts_new_highs(self):
        body = _flat(AGENTS / "breaker.md")
        assert "## The design pass" in (AGENTS / "breaker.md").read_text(encoding="utf-8")
        assert "pasted as ## Attacks" in body.replace("`", "")
        assert "Open with `new Highs: N`" in body

    def test_a_review_fix_names_what_it_restores(self):
        assert "`Restores:" in _flat(AGENTS / "breaker.md")
        assert "`Restores:" in _flat(REPO / "docs/contributing/codex-reviews.md")

    def test_the_pipeline_names_both_tools(self):
        text = _flat(REPO / "CLAUDE.md")
        assert "dev_breaker_due.py --design" in text and "dev_track_model.py" in text
