"""The parts of GitHub's REST API that `tools/dev_red_ledger.py` reads, in memory (`UX-4101`, `UX-4181`)."""

import io
import json
import urllib.parse
import zipfile


def junit(outcomes: dict, tree="") -> bytes:
    """A report of `{classname: None, "failure", "error" or "skipped"}`, one test each, run on `tree`."""
    cases = "".join(
        f'<testcase classname="{name}" name="test_one">{f"<{kind}/>" if kind else ""}</testcase>'
        for name, kind in outcomes.items()
    )
    said = f'<properties><property name="bga-tree" value="{tree}"/></properties>' if tree else ""
    return f"<testsuites><testsuite>{said}{cases}</testsuite></testsuites>".encode()


class Api:
    """`get` and `download` over the runs that `run` adds; `trees` is `{commit: tree}`."""

    def __init__(self, pull=None, commits=(), trees=None):
        self.pull, self.trees, self.runs, self.arts = pull, trees or {}, [], {}
        self.commits = [
            {"sha": sha, "commit": {"committer": {"date": at or "2026-01-02T00:00:00Z"}}} for sha, at in commits
        ]

    def run(self, number, head, conclusion, artifacts, **more):
        """`artifacts`: `(name, outcomes[, expired])`, the oldest first; a list of outcomes is a report each. `more`: `branch`, `at`, `attempt`, `fork`, `tree`."""
        self.runs.append(
            {
                "id": number,
                "head_sha": head,
                "head_branch": more.get("branch", "lane"),
                "head_repository": {"id": more.get("fork", 1)},
                "conclusion": conclusion,
                "created_at": more.get("at", "2026-01-03T00:00:00Z"),
                "run_attempt": more.get("attempt", 1),
            }
        )
        rows = []
        for turn, (name, outcomes, *expired) in enumerate(artifacts):
            url = f"zip/{number}/{turn}"
            each = outcomes if isinstance(outcomes, list) else [outcomes]
            self.arts[url] = [junit(one, more.get("tree", "")) for one in each]
            rows.append(
                {
                    "name": name,
                    "created_at": f"2026-01-03T{turn:02}:00:00Z",
                    "expired": bool(expired),
                    "archive_download_url": url,
                }
            )
        self.arts[number] = rows[::-1]  # GitHub lists the newest first

    def get(self, url, _token):
        parts = urllib.parse.urlsplit(url)
        path, query = parts.path.split("/repos/o/r/")[1], dict(urllib.parse.parse_qsl(parts.query))
        first = (int(query.get("page", 1)) - 1) * int(query.get("per_page", 30))
        page = slice(first, first + int(query.get("per_page", 30)))
        if path.endswith("/artifacts"):
            return json.dumps({"artifacts": self.arts[int(path.split("/")[2])][page]}).encode()
        if path == "actions/workflows/ci.yml/runs":
            rows = [run for run in self.runs if run["conclusion"] == query.get("status", run["conclusion"])]
            rows = [run for run in rows if run["head_branch"] == query.get("branch", run["head_branch"])]
            rows = [run for run in rows if run["head_sha"] == query.get("head_sha", run["head_sha"])]
            rows = [run for run in rows if run["created_at"] >= query.get("created", ">=").removeprefix(">=")]
            return json.dumps({"workflow_runs": rows[page]}).encode()
        if path.startswith("git/commits/"):
            return json.dumps({"tree": {"sha": self.trees[path.rpartition("/")[2]]}}).encode()
        if path.endswith("/commits"):
            return json.dumps(self.commits[page]).encode()
        assert path.startswith("commits/") and path.endswith("/pulls"), path
        return json.dumps([self.pull] if self.pull else []).encode()

    def download(self, url, _token):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            for turn, text in enumerate(self.arts[url]):
                archive.writestr(f"junit-{turn}.xml", text)
        return out.getvalue()
