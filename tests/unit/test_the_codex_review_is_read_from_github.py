"""`UX-1369`: a Codex review is read from what the bot submitted, not from its marker.

holds: rules.md#some-claims-have-no-local-instrument-open-the-pr-first-7-marked-ready-the-round-pr-gets-one-codex-review-and-each-finding-is-answered-like-a-hold-procedure-codex-reviews-md
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools import dev_codex_status as codex

BOT = codex.BOT
HEAD = "d9dc9706fe860efdc22bcdc1d2800d7cd502b4fb"
OLD = "1111111111111111111111111111111111111111"
# #338's summary comment as GitHub served it after the review was submitted.
STALE = (
    "<!-- codex-review-state:v1 "
    '{"code_review":{"commit_sha":"' + HEAD + '","has_any_findings":null,'
    '"has_unresolved_findings":null,"status":"running"},"security_review":'
    '{"commit_sha":null,"has_any_findings":null,"has_unresolved_findings":null,"status":null}} -->'
)


def _user(login):
    return {"login": login}


def _finding(id_, reply_to=None, login=BOT):
    return {
        "id": id_,
        "in_reply_to_id": reply_to,
        "user": _user(login),
        "path": "docs/contributing/codex-reviews.md",
        "line": 13,
        "html_url": f"https://example.invalid/{id_}",
    }


def _verdict(shas, findings=(), changed=()):
    return codex.verdict(HEAD, list(shas), list(findings), lambda _sha: list(changed))


def test_a_submitted_review_is_done_though_the_marker_says_running():
    reviews = [{"user": _user(BOT), "commit_id": HEAD}]
    assert codex.marker([{"user": _user(BOT), "body": STALE}])["code_review"]["status"] == "running"
    assert _verdict(codex.reviewed_shas(reviews, [])) == ([], [])


def test_a_plus_one_reaction_is_a_review_with_no_findings():
    reactions = [{"user": _user(BOT), "content": "+1"}, {"user": _user("someone"), "content": "+1"}]
    assert codex.reviewed_shas([], reactions, HEAD) == [HEAD]
    assert codex.reviewed_shas([], reactions[1:], HEAD) == []
    assert codex.reviewed_shas([], reactions) == []


def test_an_old_plus_one_does_not_cover_code_pushed_after_it():
    shas = codex.reviewed_shas([], [{"user": _user(BOT), "content": "+1"}], OLD)
    problems, _ = _verdict(shas, changed=["bga/report/json.py"])
    assert problems and "bga/report/json.py" in problems[0]


def _receipt(sha, login=BOT, at="2026-12-05T03:21:51Z"):
    # #384's receipt as GitHub served it: a clean review posts no review and no reaction.
    body = (
        "<!-- codex-review-receipt:v1 -->\n\nCodex Review: Didn't find any major issues. Swish!\n\n"
        f"**Reviewed commit:** `{sha[:10]}`\n\n<details> <summary>About Codex in GitHub</summary>"
    )
    return {"user": _user(login), "body": body, "created_at": at}


def test_a_receipt_on_the_head_is_a_review():
    shas = codex.reviewed_shas([], [], None, [_receipt(HEAD)], HEAD)
    assert shas == [HEAD]
    assert _verdict(shas) == ([], [])
    assert codex.reviewed_shas([], [], None, [_receipt(HEAD, login="someone")], HEAD) == []


def test_an_old_receipt_does_not_cover_code_pushed_after_it():
    shas = codex.reviewed_shas([], [], None, [_receipt(OLD)], HEAD)
    problems, _ = _verdict(shas, changed=["bga/report/json.py"])
    assert problems and OLD[:10] in problems[0]


def test_the_latest_of_a_review_and_a_receipt_is_the_last_reviewed():
    old_review = [{"user": _user(BOT), "commit_id": OLD, "submitted_at": "2026-12-05T01:00:00Z"}]
    assert codex.reviewed_shas(old_review, [], None, [_receipt(HEAD)], HEAD)[-1] == HEAD
    new_review = [{"user": _user(BOT), "commit_id": HEAD, "submitted_at": "2026-12-05T04:00:00Z"}]
    assert codex.reviewed_shas(new_review, [], None, [_receipt(OLD)], HEAD)[-1] == HEAD


def test_no_review_fails():
    problems, _ = _verdict([])
    assert len(problems) == 1


def test_only_code_after_the_reviewed_sha_asks_for_another_review():
    assert _verdict([OLD], changed=["docs/audits/round-176.md", "tests/quality_baseline.json"])[0] == []
    for path in ("bga/report/json.py", "Makefile", ".claude/settings.json"):
        problems, _ = _verdict([OLD], changed=[path])
        assert problems and path in problems[0]


def test_every_page_of_a_listing_is_read():
    served = {codex.API + "/x": ([_finding(1)], "p2"), "p2": ([_finding(2)], None)}
    assert [f["id"] for f in codex.open_findings(codex.pages("/x", served.__getitem__))] == [1, 2]


def test_a_finding_is_open_until_a_reply_answers_it():
    answered = [_finding(1), _finding(2, reply_to=1, login="rmorozov")]
    assert codex.open_findings(answered) == []
    assert [f["id"] for f in codex.open_findings([_finding(3)])] == [3]


REVIEW_RULES = ("AGENTS.md", "REVIEW.md", "docs/contributing/codex-reviews.md", "docs/contributing/rules.md")


def test_no_rule_requests_a_security_review():
    """`UX-1388`: the owner's Codex security review never started; the code review is the one review."""
    root = pathlib.Path(__file__).resolve().parents[2]
    texts = {name: (root / name).read_text() for name in REVIEW_RULES + ("tools/dev_codex_status.py",)}
    assert [name for name, text in texts.items() if "@codex security review" in text] == []
    assert "security_review" not in texts["tools/dev_codex_status.py"]
    assert "**No security review.**" in texts["docs/contributing/codex-reviews.md"]
