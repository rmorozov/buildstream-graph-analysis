#!/usr/bin/env python3
"""UX-1125: which test files went red, on a merged pull request and on main.

    python tools/dev_red_ledger.py --from-pr SHA [--repo OWNER/NAME]
    python tools/dev_red_ledger.py --from-main   # UX-4181
    python tools/dev_red_ledger.py --unstable

`--from-pr` reads the `junit-*` artifacts of the red `ci.yml` runs of
every head the pull request that merged `SHA` had (UX-4101), through the
REST API (`GITHUB_TOKEN`; no `gh`), and appends `{file, sha, round}` to
`tests/red_ledger.json` per failing file. `dev_guard_prices` reads that
ledger as each file's last catch.

`--from-main` reads main's last runs that were red or run again. A test
red there and green on the same code in the same job - run again, or on
the pull request, in a report that names main's tree - is appended with `run` and
`unstable`, which says where it was green, and is no catch. `--unstable` lists them.
Publishing is `dev_records.py publish`. Every refusal exits 0.
"""

import argparse
import collections
import io
import json
import os
import pathlib
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

import defusedxml.ElementTree as ET

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import dev_junit_tail
import dev_shard
import dev_tier_drift

LEDGER_PATH = "tests/red_ledger.json"
LEDGER = REPO / LEDGER_PATH
API = "https://api.github.com"
SUSPECTS = 12  # runs of main read each time, about 3 MB each: two days of pushes at the busiest
NO_EVIDENCE = {52416766118: "its 3.14 job had no records to read (UX-4185)"}  # runs whose reds say nothing of a test


def outcomes(junit):
    """`{(classname, name): red}` of a junit (a path or file object), without what was skipped."""
    found = {}
    for case in ET.parse(junit).iter("testcase"):
        if case.find("skipped") is None:
            test = case.get("classname") or "", case.get("name")
            red = case.find("failure") is not None or case.find("error") is not None
            found[test] = found.get(test, False) or red
    return found


def tested(junit, tree):
    """Whether every part of a junit says that it ran on the git tree `tree`."""
    parts = ET.parse(junit).iter("testsuite")
    said = [{(p.get("name"), p.get("value")) for p in part.iter("property")} for part in parts]
    return bool(said) and all((dev_shard.TREE, tree) in each for each in said)


def files_of(tests, file_of=dev_tier_drift.file_of):
    """The sorted test files of `tests`, those that have one."""
    return sorted({name for classname, _name in tests if (name := file_of(classname))})


def failing_files(junit, file_of=dev_tier_drift.file_of):
    """The sorted test files with a failed or errored testcase in `junit`."""
    return files_of([test for test, red in outcomes(junit).items() if red], file_of)


def sort_reds(run, green=None):
    """`(catches, {test: where it was green})` over a run's `[(job, outcomes)]`, the oldest first. `green`: the same of a
    pull request on the same tree, or None. Only the same job compares: another Python or image is another test."""
    seen = collections.defaultdict(list)
    for job, found in run:
        for test, red in found.items():
            seen[job, test].append(red)
    theirs = {(job, test): red for job, found in green or () for test, red in found.items()}
    catches, unstable = set(), {}
    for (job, test), reds in seen.items():
        if not any(reds):
            continue
        if not reds[-1]:
            unstable[test] = f"{job}, run again"
        elif theirs.get((job, test)) is False:
            unstable[test] = f"{job}, on the pull request"
        else:
            catches.add(test)
    return catches, unstable


def append(ledger, files, sha, round_):
    """`ledger` plus one `{file, sha, round}` per file not already recorded for `sha`."""
    seen = {(entry["file"], entry["sha"]) for entry in ledger if "unstable" not in entry}
    return list(ledger) + [
        {"file": name, "sha": sha, "round": round_} for name in sorted(set(files)) if (name, sha) not in seen
    ]


def append_unstable(ledger, found, sha, round_, run):
    """`ledger` plus one entry per file of `found`, `{file: where it was green}`, not already recorded for `run`."""
    seen = {(entry["file"], entry.get("run")) for entry in ledger}
    return list(ledger) + [
        {"file": name, "sha": sha, "round": round_, "run": run, "unstable": where}
        for name, where in sorted(found.items())
        if (name, run) not in seen
    ]


def evidence(ledger):
    """`ledger` without what a run of `NO_EVIDENCE` left in it."""
    return [entry for entry in ledger if entry.get("run") not in NO_EVIDENCE]


def last_catch(ledger):
    """`{file: latest round}` over a ledger; an unstable red caught nothing."""
    found = {}
    for entry in ledger:
        if "unstable" not in entry:
            found[entry["file"]] = max(found.get(entry["file"], entry["round"]), entry["round"])
    return found


def said_unstable(ledger):
    """One line per file with an unstable red, the most often seen first: the runs, and the rows that name it."""
    seen = collections.defaultdict(list)
    for entry in ledger:
        if "unstable" in entry:
            seen[entry["file"]].append(entry)
    rows = dev_junit_tail.rows_naming({pathlib.PurePath(name).name for name in seen})
    for name, entries in sorted(seen.items(), key=lambda item: (-len(item[1]), item[0])):
        still_open, closed = rows[pathlib.PurePath(name).name]
        row = f"open: {', '.join(still_open)}" if still_open else "NO OPEN ROW"
        row += f"; closed: {', '.join(closed)}" if closed else ""
        yield f"{name} - {len(entries)} time(s), {row}"
        for entry in entries:
            yield f"    run {entry['run']} at {entry['sha'][:9]}: green in {entry['unstable']}"


def _get(url, token):
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return response.read()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _download(url, token):
    """An artifact zip: the API answers 302 to a pre-signed URL that must not see the token."""
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        return urllib.request.build_opener(_NoRedirect).open(request, timeout=60).read()
    except urllib.error.HTTPError as err:
        if err.code not in (301, 302, 303, 307, 308):
            raise
        return urllib.request.urlopen(err.headers["Location"], timeout=120).read()


class Runs:
    """A repository's `ci.yml` runs and their reports, through `get` and `download`."""

    def __init__(self, repo, token, get=_get, download=_download):
        self.api, self.token, self._get, self._download = f"{API}/repos/{repo}", token, get, download

    def get(self, path):
        return json.loads(self._get(f"{self.api}/{path}", self.token))

    def listed(self, path, key=None):
        """Every page of a listing."""
        out, page = [], 1
        while True:
            got = self.get(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
            rows = got[key] if key else got
            out += rows
            if len(rows) < 100:
                return out
            page += 1

    def of_pulls(self, conclusion, more):
        query = f"event=pull_request&status={conclusion}&{more}"
        return self.listed(f"actions/workflows/ci.yml/runs?{query}", "workflow_runs")

    def junits(self, run, tree=None):
        """`[(job, outcomes)]` of a run's `junit-*` artifacts, those of `tree` if given, the oldest first: a job run again
        leaves one more of its name."""
        out = []
        for art in sorted(self.listed(f"actions/runs/{run}/artifacts", "artifacts"), key=lambda art: art["created_at"]):
            if art["name"].startswith("junit-") and not art.get("expired"):
                with zipfile.ZipFile(io.BytesIO(self._download(art["archive_download_url"], self.token))) as archive:
                    for name in sorted(archive.namelist()):
                        text = archive.read(name) if name.endswith(".xml") else b""
                        if text and (tree is None or tested(io.BytesIO(text), tree)):
                            out.append((art["name"].removeprefix("junit-"), outcomes(io.BytesIO(text))))
        return out

    def merged_pull(self, sha):
        """The pull request that merged `sha`, or None."""
        return next(iter(self.get(f"commits/{sha}/pulls")), None)

    def red(self, pull):
        """The ids of the red runs of each head `pull` had: its commits, those of a pull request it was stacked on too, and
        what its branch held before a forced push. A cancelled run may have a red job."""
        commits = self.listed(f"pulls/{pull['number']}/commits")
        heads = {commit["sha"] for commit in commits} | {pull["head"]["sha"]}
        since = min([commit["commit"]["committer"]["date"] for commit in commits] + [pull["created_at"]])
        out, home = [], (pull["head"]["repo"] or {}).get("id")
        until = pull["merged_at"] or "9"  # the branch may be another pull request's after the merge
        for conclusion in ("failure", "cancelled"):
            for run in self.of_pulls(conclusion, f"created={urllib.parse.quote('>=' + since)}"):
                of = (run["head_repository"] or {}).get("id"), run["head_branch"]  # two forks may share a branch's name
                own = home and of == (home, pull["head"]["ref"]) and pull["created_at"] <= run["created_at"] <= until
                if own or run["head_sha"] in heads:
                    out.append(run["id"])
        return out

    def catches(self, sha):
        """The tests red on the pull request that merged `sha`."""
        pull = self.merged_pull(sha)
        return {test for run in (self.red(pull) if pull else ()) for test in sort_reds(self.junits(run))[0]}

    def green_on(self, pull, sha):
        """`junits` of `pull`'s green runs on `sha`'s own tree: a run tests its head merged with the base of that moment."""
        tree = self.get(f"git/commits/{sha}")["tree"]["sha"]
        runs = self.of_pulls("success", f"head_sha={pull['head']['sha']}")
        return [each for run in runs for each in self.junits(run["id"], tree)]

    def suspects(self):
        """`(sha, run)` of main's last hundred pushes that were red, cut short or run again; the reader's own among them."""
        runs = self.get("actions/workflows/ci.yml/runs?event=push&branch=main&per_page=100")["workflow_runs"]
        red = [run for run in runs if run["conclusion"] in ("failure", "cancelled") or run["run_attempt"] > 1]
        red = [run for run in red if run["id"] not in NO_EVIDENCE]
        return [(run["head_sha"], run["id"]) for run in red[:SUSPECTS]]

    def of_main(self, sha, run):
        """`(catches, unstable)` of main's own run of `sha`."""
        ours = self.junits(run)
        if not any(red for _job, found in ours for red in found.values()):
            return set(), {}
        pull = self.merged_pull(sha)
        return sort_reds(ours, self.green_on(pull, sha) if pull else None)


def _by_file(tests):
    """`{file: where}` of `{test: where}`."""
    return {name: where for test, where in sorted(tests.items()) for name in files_of([test])}


def main(argv=None):
    import dev_guard_prices  # it imports this module

    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--from-pr", metavar="SHA", help="the merge commit on main")
    parser.add_argument("--from-main", action="store_true", help="main's last reds that the same code did not have")
    parser.add_argument("--unstable", action="store_true", help="list the unstable reds recorded")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    args = parser.parse_args(argv)
    ledger = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else []
    if args.unstable:
        print("\n".join(said_unstable(ledger)) or "no unstable red is recorded")
        return 0
    if bool(args.from_pr) == args.from_main:
        parser.error("one of --from-pr SHA, --from-main and --unstable")
    token = os.environ.get("GITHUB_TOKEN")
    if not token or not args.repo:
        print("no GITHUB_TOKEN or repository - nothing recorded")
        return 0
    round_, runs = dev_guard_prices.current_round(), Runs(args.repo, token)
    try:
        if args.from_main:
            grown = held = evidence(ledger)
            for sha, run in runs.suspects():
                left, unstable = runs.of_main(sha, run)
                for name in files_of(left):
                    print(f"{name}: red in run {run}, and nothing shows it green on that code in that job")
                grown = append_unstable(grown, _by_file(unstable), sha, round_, run)
            for entry in grown[len(held) :]:
                print(f"::warning::{entry['file']} is unstable: the same code was green in {entry['unstable']}")
        else:
            grown = append(ledger, files_of(runs.catches(args.from_pr)), args.from_pr, round_)
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, ET.ParseError) as err:
        print(f"::warning::the runs were unreachable - nothing recorded ({err})")
        return 0
    if grown != ledger:
        LEDGER.write_text(json.dumps(grown, indent=1) + "\n", encoding="utf-8")
    dropped = len(ledger) - len(evidence(ledger)) if args.from_main else 0
    print(
        f"{len(grown) - len(ledger) + dropped} red file(s) recorded for {(args.from_pr or 'main')[:8]}, {dropped} dropped"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
