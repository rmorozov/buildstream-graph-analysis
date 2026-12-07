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
    # UX-1498: the ordinary merge command goes through GraphQL and no REST path.
    "gh pr merge 362 --squash",
    "gh pr merge --auto 362",
    "gh pr merge '362' -s -b 'body 999'",
    'cd x && gh pr merge -t "subject 1" "#362" --delete-branch',
    "gh pr merge https://github.com/rmorozov/buildstream-graph-analysis/pull/362",
    "gh pr merge -R rmorozov/buildstream-graph-analysis 362 --admin",
    # The round 199 breaker: a path, a case, a command string, a lowercase method.
    "/usr/bin/gh pr merge 362",
    "gh pr merge -R RMorozov/buildstream-graph-analysis 362",
    # Codex on #388: gh documents `--repo [HOST/]OWNER/REPO`.
    "gh pr merge 362 --squash -R github.com/rmorozov/buildstream-graph-analysis",
    "gh -R rmorozov/buildstream-graph-analysis pr merge 362 --squash",
    "gh pr --repo rmorozov/buildstream-graph-analysis merge 362",
    "GH_PROMPT_DISABLED=1 timeout 60 gh pr merge 362",
    "sudo -E nohup gh pr merge 362",
    # Codex on #388, third pass: wrapper options, and a body that reads like a flag.
    "env -u GH_DEBUG gh pr merge 362 --squash",
    "timeout --signal=TERM 60 gh pr merge 362",
    "timeout -s TERM -k 5 60 gh pr merge 362",
    "env GH_DEBUG=1 gh pr merge 362",
    "gh pr merge 362 --squash --body --disable-auto",
    "bash -lc 'gh pr merge 362 --squash'",
    "sh -e -c 'gh pr merge 362'",
    # Codex on #388, sixth pass: the gate fails closed rather than parse the shell.
    "if true; then gh pr merge 362 --squash; fi",
    "bash -o pipefail -c 'gh pr merge 362 --squash'",
    "for n in 1; do gh pr merge 362; done",
    "printf '%s ' gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge | bash",
    "echo 'gh pr merge 362' | sh",
    "printf '%s\\n' -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge | xargs gh api",
    "git bisect run gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "bash -c 'gh pr merge 362 --squash'",
    "eval 'gh pr merge 362'",
    "gh api --method=put repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
)
UNNAMED = (
    "gh pr merge --squash",
    "gh pr merge claude/project-thread-x --auto",
    "xargs gh pr merge < prs.txt",
    "echo 362 | xargs -n1 gh pr merge",
)
OTHERS = (
    "gh api repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/ccr/ready_for_review",
    "gh api -X PUT repos/bst-perf-tools/bga-bench/pulls/362/merge",
    "git commit -m 'gh api -X PUT nothing here'",
    "gh api -X PUT repos/x/y/pulls/1/ccr/ready_for_review; gh api repos/rmorozov/buildstream-graph-analysis/pulls/362/merge",
    "gh pr merge --disable-auto 362",
    "gh pr merge -R bst-perf-tools/bga-bench 362",
    "gh pr merge -R github.com/bst-perf-tools/bga-bench 362",
    "gh pr merge https://github.com/bst-perf-tools/bga-bench/pull/362",
    "gh pr view 362 && git log --grep 'gh pr merge 362'",
    "bash -c 'gh pr view 362'",
    "git commit -m 'the gate reads `gh pr merge 362` now'",
    # Codex on #388: words that only mention the command.
    "printf '%s\\n' gh pr merge 362",
    "echo gh pr merge 362",
    "printf '%s\\n' bash -c 'gh pr merge 362'",
    "echo eval gh pr merge 362",
    "gh api -X POST repos/x/y/issues/1/comments -f body='now gh pr merge 362 exits 2'",
    "gh pr merge --help",
    "gh pr merge 362 -h",
)


def _payload(command):
    return {"tool_input": {"command": command}}


def _red(_pr):
    return 1, "  FAIL: no Codex code review on this PR"


@pytest.mark.parametrize("command", MERGES)
def test_a_merge_with_no_review_is_refused(command):
    code, message = hook.decide(_payload(command), status=_red)
    assert code == 2 and "#362" in message and "--ask" in message


@pytest.mark.parametrize("command", UNNAMED)
def test_a_pr_merge_naming_no_number_is_refused(command):
    def never(_pr):
        raise AssertionError("the status tool ran with no PR number")

    code, message = hook.decide(_payload(command), status=never)
    assert code == 2 and "gh pr merge <n>" in message


@pytest.mark.parametrize("command", MERGES)
def test_a_merge_after_the_review_passes(command):
    assert hook.decide(_payload(command), status=lambda _pr: (0, ""))[0] == 0


@pytest.mark.parametrize("command", OTHERS)
def test_everything_else_is_not_read(command):
    def never(_pr):
        raise AssertionError("the status tool ran for a command that merges nothing")

    assert hook.decide(_payload(command), status=never) == (0, "")


def test_every_merge_in_a_compound_command_is_checked():
    """Codex on #388: the first target's clean review let a second, unreviewed one through."""
    command = "gh pr merge 361 --squash && gh api -X PUT repos/rmorozov/buildstream-graph-analysis/pulls/362/merge"
    seen = []

    def only_361(pr):
        seen.append(pr)
        return (0, "") if pr == 361 else _red(pr)

    code, message = hook.decide(_payload(command), status=only_361)
    assert code == 2 and "#362" in message and seen == [361, 362]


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
