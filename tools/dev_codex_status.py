"""UX-1369: what Codex reviewed on a pull request, read from GitHub.

    python3 tools/dev_codex_status.py 338
    python3 tools/dev_codex_status.py 338 --ask   # post `@codex review` if due

A Codex code review counts as done on a sha when the Codex bot submitted a review on it, reacted +1 after the
request, or left a receipt naming it. The summary comment's `codex-review-state:v1` marker is printed, never
trusted: on PR 338 it still read `running` after the review was submitted. A finding is open until a reply answers
it. The reviewed sha may trail the head when nothing after it touches code (catch-ups, adopts, docs). No security
review is read or wanted (UX-1388). `--ask` posts the request when the head wants a review and none follows the head
commit: Codex never reviewed on ready by itself here (UX-1490). Dependabot and no-code PRs exit 0.

Exit 1 names each problem; 0 means the PR may go to its owner. Reads
`GITHUB_TOKEN` (or `GH_TOKEN`) and `git diff` in this checkout.

holds: rules.md#some-claims-have-no-local-instrument-open-the-pr-first-7-marked-ready-the-round-pr-gets-one-codex-review-and-each-finding-is-answered-like-a-hold-procedure-codex-reviews-md
"""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

API = "https://api.github.com/repos/rmorozov/buildstream-graph-analysis"
BOT = "chatgpt-codex-connector[bot]"
REQUEST = "@codex review"
NO_REVIEW = "no Codex code review on this PR"
MOVED = "code changed after the reviewed"
RECEIPT = re.compile(r"<!-- codex-review-receipt:v1 -->.*?\*\*Reviewed commit:\*\* `([0-9a-f]{7,40})`", re.S)
MARKER = re.compile(r"codex-review-state:v1 (\{.*?\}) -->")
NEXT = re.compile(r'<([^>]+)>;\s*rel="next"')
CODE_SUFFIXES = (".py", ".js", ".mjs", ".c", ".h", ".cc", ".sh", ".yml", ".yaml", ".toml", ".css", ".html", ".lock")


def is_code(path):
    """Source, an extensionless file such as `Makefile`, or `.claude/`, which picks the gates."""
    if path.startswith(".claude/"):
        return True
    return not path.startswith("docs/") and (path.endswith(CODE_SUFFIXES) or "." not in path.rsplit("/", 1)[-1])


def reviewed_shas(reviews, reactions, marker_sha=None, issue_comments=(), head=""):
    """Shas Codex reviewed, oldest first; a +1 counts for the marker's sha, or nothing without one."""
    dated = [(r.get("submitted_at") or "", r["commit_id"]) for r in reviews if r["user"]["login"] == BOT]
    found = [(c["created_at"], RECEIPT.search(c["body"])) for c in issue_comments if c["user"]["login"] == BOT]
    shas = [s for _, s in sorted(dated + [(t, head if head.startswith(m[1]) else m[1]) for t, m in found if m])]
    if marker_sha and any(r["user"]["login"] == BOT and r["content"] == "+1" for r in reactions):
        shas.append(marker_sha)
    return shas


def open_findings(comments):
    """Codex's inline findings with no reply in their thread."""
    answered = {c["in_reply_to_id"] for c in comments if c.get("in_reply_to_id")}
    return [
        c for c in comments if c["user"]["login"] == BOT and not c.get("in_reply_to_id") and c["id"] not in answered
    ]


def marker(issue_comments):
    for comment in reversed(issue_comments):
        found = MARKER.search(comment["body"]) if comment["user"]["login"] == BOT else None
        if found:
            return json.loads(found.group(1))
    return None


def verdict(head, shas, findings, changed_since):
    """Problems, then notes. `changed_since(sha)` lists paths from sha to head."""
    problems, notes = [], []
    if not shas:
        problems.append(NO_REVIEW + " - run `dev_codex_status.py <pr> --ask`")
    elif head not in shas:
        last = shas[-1]
        moved = [p for p in changed_since(last) if is_code(p)]
        if moved:
            problems.append(f"{MOVED} {last[:10]}: {', '.join(moved[:5])}")
        else:
            notes.append(f"reviewed {last[:10]}; nothing after it is code")
    for finding in findings:
        problems.append(f"open finding: {finding['path']}:{finding.get('line')} {finding['html_url']}")
    return problems, notes


def wants_review(problems):
    return any(p.startswith((NO_REVIEW, MOVED)) for p in problems)


def asked_since(issue_comments, since):
    """True when an `@codex review` request was posted at or after `since` (ISO 8601, UTC)."""
    return any(c["body"].lstrip().startswith(REQUEST) and c["created_at"] >= since for c in issue_comments)


def exempt(author, files):
    """Why the procedure wants no review of this PR, or None."""
    if author == "dependabot[bot]":
        return "a dependabot PR"
    if not any(is_code(f["filename"]) for f in files):
        return "no code in this PR"
    return None


def _fetch(url):
    """`(body, next page url or None)` for one GitHub REST page."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=30) as response:
        found = NEXT.search(response.headers.get("Link") or "")
        return json.load(response), found.group(1) if found else None


def pages(path, fetch=_fetch):
    """Every item of a listing: a finding past page one still counts."""
    items, url = [], API + path
    while url:
        body, url = fetch(url)
        items += body
    return items


def _get(path):
    return _fetch(API + path)[0]


def request_for(number):
    """The POST that asks Codex; GitHub refuses a body with no JSON type (415)."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    body = json.dumps({"body": REQUEST}).encode()
    request = urllib.request.Request(API + f"/issues/{number}/comments", data=body, method="POST")
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    return request


def _post_request(number):
    with urllib.request.urlopen(request_for(number), timeout=30) as response:
        return json.load(response)["html_url"]


def _paths(a, b):
    out = subprocess.run(["git", "diff", "--name-only", a, b], capture_output=True, text=True, check=True)
    return out.stdout.split()


def main(argv=None):
    parser = argparse.ArgumentParser(description="What Codex reviewed on a pull request.")
    parser.add_argument("pr", type=int)
    parser.add_argument("--ask", action="store_true", help="post `@codex review` when the head wants one")
    args = parser.parse_args(argv)
    pr = _get(f"/pulls/{args.pr}")
    head = pr["head"]["sha"]
    why = exempt(pr["user"]["login"], pages(f"/pulls/{args.pr}/files?per_page=100"))
    if why:
        print(f"#{args.pr} head {head[:10]}: {why}; no Codex review is wanted")
        return 0
    reviews = pages(f"/pulls/{args.pr}/reviews?per_page=100")
    reactions = pages(f"/issues/{args.pr}/reactions?per_page=100")
    comments = pages(f"/pulls/{args.pr}/comments?per_page=100")
    issue_comments = pages(f"/issues/{args.pr}/comments?per_page=100")
    state = marker(issue_comments) or {}
    problems, notes = verdict(
        head,
        reviewed_shas(reviews, reactions, (state.get("code_review") or {}).get("commit_sha"), issue_comments, head),
        open_findings(comments),
        lambda sha: _paths(sha, head),
    )
    print(f"#{args.pr} head {head[:10]}; marker says {json.dumps(state, sort_keys=True)}")
    for line in notes:
        print("  note:", line)
    for line in problems:
        print("  FAIL:", line)
    if args.ask and wants_review(problems):
        since = _get(f"/commits/{head}")["commit"]["committer"]["date"]
        if asked_since(issue_comments, since):
            print("  asked: a request already follows the head commit")
        else:
            print("  asked:", _post_request(args.pr))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
