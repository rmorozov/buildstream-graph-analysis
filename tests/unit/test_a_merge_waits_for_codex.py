"""`UX-1490`: a session's merge call waits for Codex, and the tool asks for it."""

import json
import pathlib
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / ".claude" / "hooks"))
sys.path.insert(0, str(REPO))

import codex_before_merge as hook

from tools import dev_codex_status as codex

MERGES = (
    "gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge -f merge_method=merge",
    "gh api --method PUT /repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "git status && gh api -X PUT repos/{owner}/{repo}/pulls/362/ccr/auto_merge -f merge_method=squash",
    # Codex on #363: the method eight words from the endpoint went unread.
    "gh api -X PUT \\\n  -H A:a -H B:b -H C:c -H D:d \\\n  repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "gh api --method=PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
)
OTHERS = (
    "gh api repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/ccr/ready_for_review",
    "gh api -X PUT repos/bst-perf-tools/bga-bench/pulls/362/merge",
    "git commit -m 'gh api -X PUT nothing here'",
    "gh api -X PUT repos/x/y/pulls/1/ccr/ready_for_review; gh api repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
)


def _payload(command):
    return {"tool_input": {"command": command}}


def _red(_pr):
    return 1, "  FAIL: no Codex code review on this PR"


@pytest.mark.parametrize("command", MERGES)
def test_a_merge_with_no_review_is_refused(command):
    code, message = hook.decide(_payload(command), status=_red)
    assert code == 2 and "#362" in message and "--ask" in message


@pytest.mark.parametrize("command", MERGES)
def test_a_merge_after_the_review_passes(command):
    assert hook.decide(_payload(command), status=lambda _pr: (0, ""))[0] == 0


@pytest.mark.parametrize("command", OTHERS)
def test_everything_else_is_not_read(command):
    def never(_pr):
        raise AssertionError("the status tool ran for a command that merges nothing")

    assert hook.decide(_payload(command), status=never) == (0, "")


def test_a_review_recorded_as_blocked_passes_loudly():
    code, message = hook.decide(_payload("BGA_CODEX_BLOCKED=docs/audits/round-182.md " + MERGES[0]), status=_red)
    assert code == 0 and "BYPASSED" in message


def test_an_empty_escape_is_no_escape(monkeypatch):
    monkeypatch.delenv(hook.ESCAPE, raising=False)
    assert hook.decide(_payload("BGA_CODEX_BLOCKED= " + MERGES[0]), status=_red)[0] == 2


def test_the_hook_is_declared_on_bash():
    assert "codex-before-merge.sh" in (REPO / ".claude/settings.json").read_text(encoding="utf-8")


def test_a_missing_or_stale_review_asks_and_an_open_finding_does_not():
    assert codex.wants_review([codex.NO_REVIEW + " - x"])
    assert codex.wants_review([codex.MOVED + " 1234: bga/x.py"])
    assert not codex.wants_review(["open finding: bga/x.py:3 https://example.invalid/1"])


def test_a_request_after_the_head_commit_is_not_repeated():
    comments = [{"body": "@codex review\n\nplease", "created_at": "2026-12-01T10:00:00Z"}]
    assert codex.asked_since(comments, "2026-12-01T09:00:00Z")
    assert not codex.asked_since(comments, "2026-12-01T11:00:00Z")
    assert not codex.asked_since([{"body": "see @codex review later", "created_at": "2026-12-01T10:00:00Z"}], "")


def test_dependabot_and_no_code_prs_want_no_review():
    code, docs = [{"filename": "tools/jobserver/pool.py"}], [{"filename": "docs/audits/round-180.md"}]
    assert codex.exempt("dependabot[bot]", code)
    assert codex.exempt("rmorozov", docs)
    assert codex.exempt("rmorozov", code) is None


def test_the_request_is_a_json_post_of_the_ask():
    """#363 at ready: the first live `--ask` got HTTP 415 with no Content-Type."""
    request = codex.request_for(363)
    assert request.get_method() == "POST" and request.full_url.endswith("/issues/363/comments")
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {"body": codex.REQUEST}
