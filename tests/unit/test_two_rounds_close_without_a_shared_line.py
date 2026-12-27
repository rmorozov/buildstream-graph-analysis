"""`UX-2413`: two lanes closing different rounds touch no line in common.

(a) two scratch branches each run the closer's machine-written steps for their own
round - close two adjacent open rows through the real `--move`, file one row, write the
round document and a runs fragment, grow a tool file of its own (`UX-2470`) - and merge in either order with no conflict and a
clean `--check`; (b) the registers that
used to take every round's row are untracked or frozen at round 236.

Extend the walk by appending a step to `RECIPE`: it gets the scratch repo and the round.

holds: rules.md#one-status-line-the-open-table-is-derived-and-a-lane-writes-only-its-own-rounds-files-ux-2413
"""

import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_area_pages, dev_close_task, dev_process_bands, dev_records

FROZEN_AT = 236
GIT = shutil.which("git") or "git"
AUDITS = "docs/audits"
SCENARIOS = "docs/backlog/scenarios"
CLOSE_TOOL = REPO / "tools/dev_close_task.py"
#: Open task files the scratch backlog starts with; lane N closes the pair at its own offset.
OPEN_IDS = tuple(range(9801, 9807))
#: Files the scratch repo carries from the real tree; the stand-ins below are what the recipe must leave alone. No
#: `.gitattributes`: GitHub's merge does not run its union driver (`UX-2471`).
COPIED = ("tools/dev_track_cost.py",)
SIZES_TOOL = REPO / "tools/dev_sizes.py"
FROZEN_STAND_INS = {
    f"{AUDITS}/agent-runs.md": "# Agent runs\n\nFrozen at round 236.\n",
    f"{AUDITS}/directions-history.md": "# History\n\n| round | found |\n|---|---|\n| [236](round-236.md) | x |\n",
    f"{AUDITS}/README.md": "# Audits\n\n[2](round-2.md)\n",
    ".gitignore": f"{AUDITS}/round-register.md\n",
}
_TASK = (
    "# UX-{n}: a fixture row\n\n"
    "**Priority:** Low | **Status:** \U0001f534 Not Started | **Depends on:** — | "
    "**Serves:** nobody | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container\n\n"
    "**Lows:** `process` · ours\n\n**Guard:** none — a fixture row\n\n## Motivation\n\nx\n\n## Outcome\n\nmeasured.\n"
)


def _open_row(n):
    """The row the README carried for `n` until `UX-2413` - a lane must leave this line alone."""
    return f"| UX-{n} | [a fixture row](UX-{n}-a-row.md) | guards | Low | nobody | \U0001f534 Not Started |"


CLOSED_HEADER = "| ID | Scenario | Priority | Depends on | Status | Task File |\n|---|---|---|---|---|---|\n"
TRANSCRIPT = '{"message": {"model": "claude-sonnet-5-5", "id": "m1", "usage": {"input_tokens": 1000}}}\n'


def _git(repo, *args, check=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cfg = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    return subprocess.run([GIT, *cfg, *args], cwd=repo, check=check, capture_output=True, text=True, env=env)


def _write(repo, rel, text):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _runs_fragment(repo, round_):
    """The closer's ledger step, through the real CLI in the scratch tree."""
    transcript = repo / f"t{round_}.jsonl"
    transcript.write_text(TRANSCRIPT, encoding="utf-8")
    argv = [sys.executable, "tools/dev_track_cost.py", "--ledger", str(transcript), "--round", str(round_)]
    argv += ["--agent", "implementer", "--task", f"UX-{round_} a task", "--outcome", "merged", "--friction", "none"]
    done = subprocess.run([*argv, "--append"], cwd=repo, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr
    transcript.unlink()


def _closing(round_):
    """The two adjacent open rows lane `round_` closes: 237 takes 9801 and 9802, 238 the next pair."""
    first = OPEN_IDS[2 * (round_ - 237)]
    return first, first + 1


def _close_two_adjacent_rows(repo, round_):
    """The closer's row moves, through the real `--move` batch."""
    pairs = [part for n in _closing(round_) for part in (f"UX-{n}", "--note", f"closed in round {round_}")]
    argv = [sys.executable, str(CLOSE_TOOL), "--move", *pairs, "--scenarios", str(repo / SCENARIOS)]
    done = subprocess.run(argv, cwd=repo, capture_output=True, text=True, check=False, timeout=120)
    assert done.returncode == 0, done.stdout + done.stderr


def _file_one_row(repo, round_):
    """A filing is one new task file; the index is derived from it."""
    n = 9000 + round_
    _write(
        repo,
        f"{SCENARIOS}/UX-{n}-a-row-filed-in-round-{round_}.md",
        _TASK.format(n=n).replace("\n## Outcome\n\nmeasured.\n", ""),
    )


def _round_document(repo, round_):
    _write(repo, f"{AUDITS}/round-{round_}.md", f"# Round {round_} - a lane\n\nBody.\n")


def _grow_a_tool_file(repo, round_):
    """A longer tool file, and the line that says so in the lane's own row (`UX-2470`)."""
    _write(repo, f"tools/lane_{round_}.py", "x = 1\ny = 2\n")
    row = repo / f"{SCENARIOS}/UX-{9000 + round_}-a-row-filed-in-round-{round_}.md"
    named = f"**Raises:** `tools/lane_{round_}.py`\n\n**Guard:**"
    row.write_text(row.read_text(encoding="utf-8").replace("**Guard:**", named), encoding="utf-8")


#: The closer's machine-written steps; each takes `(repo, round_)` and touches only that round's own files.
RECIPE = [_close_two_adjacent_rows, _file_one_row, _runs_fragment, _round_document, _grow_a_tool_file]


def _scratch(tmp_path):
    repo = tmp_path / "scratch"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for rel in COPIED:
        _write(repo, rel, (REPO / rel).read_text(encoding="utf-8"))
    for rel, text in FROZEN_STAND_INS.items():
        _write(repo, rel, text)
    for round_ in (237, 238):
        _write(repo, f"tools/lane_{round_}.py", "x = 1\n")
    for n in OPEN_IDS:
        _write(repo, f"{SCENARIOS}/UX-{n}-a-row.md", _TASK.format(n=n))
    _write(repo, f"{SCENARIOS}/README.md", "# Index\n\n" + "\n".join(_open_row(n) for n in OPEN_IDS) + "\n")
    _write(repo, f"{SCENARIOS}/closed/0001.md", "# Closed scenarios 0001\n\n" + CLOSED_HEADER)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def _lane(repo, round_):
    _git(repo, "checkout", "-q", "-b", f"lane-{round_}", "main")
    for step in RECIPE:
        step(repo, round_)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"round {round_}")
    _git(repo, "checkout", "-q", "main")


def _check(repo):
    done = subprocess.run(
        [sys.executable, str(CLOSE_TOOL), "--check", "--scenarios", str(repo / SCENARIOS)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return done.returncode, done.stdout + done.stderr


def _sizes(repo):
    argv = [sys.executable, str(SIZES_TOOL), "--check", "--root", str(repo), "--base", "main", "--paths", "tools"]
    done = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=120)
    return done.returncode, done.stdout + done.stderr


def _merge_both_ways(repo, first, second):
    """`[(order, returncode, conflicted paths, --check result)]` merging each lane into the other."""
    found = []
    for ours, theirs in ((first, second), (second, first)):
        _git(repo, "checkout", "-q", "-B", "try", f"lane-{ours}")
        done = _git(repo, "merge", "--no-edit", f"lane-{theirs}", check=False)
        conflicts = sorted({line.split("\t")[1] for line in _git(repo, "ls-files", "--unmerged").stdout.splitlines()})
        checked = _check(repo) if done.returncode == 0 else (None, "")
        found.append((f"{ours}+{theirs}", done.returncode, conflicts, checked))
        _git(repo, "merge", "--abort", check=False)
        _git(repo, "checkout", "-q", "main")
    return found


def test_the_check_reads_the_scratch_trees_own_audits(tmp_path):
    """`UX-2652`: a Low seen twice in the scratch tree is its finding, and one in this repository is not."""
    repo = _scratch(tmp_path)
    low = "- low \u00b7 `tools/a_scratch_file.py` \u00b7 capacity \u00b7 slow \u00b7 what \u00b7 `input`"
    for n in (237, 238):
        _write(repo, f"{AUDITS}/round-{n}.md", f"# Round {n}\n\n## Breaker Lows\n\n{low}\n")
    code, out = _check(repo)
    assert code == 1 and "`process` \u00b7 slow was seen 2 times" in out, out
    assert "`tracer`" not in out, out


class TestTwoClosesMergeCleanly:
    def test_two_lanes_that_each_grow_a_tool_file_pass_the_size_check_merged(self, tmp_path):
        """`UX-2470`: each growth is measured and is said in its own lane's row, so no ledger is shared."""
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        _lane(repo, 238)
        for ours, theirs in ((237, 238), (238, 237)):
            _git(repo, "checkout", "-q", "-B", "try", f"lane-{ours}")
            _git(repo, "merge", "--no-edit", f"lane-{theirs}")
            code, said = _sizes(repo)
            assert code == 0, said
            assert [f"raised: tools/lane_{n}.py file_lines 1 -> 2" in said for n in (237, 238)] == [True, True], said

    def test_two_lanes_merge_in_either_order(self, tmp_path):
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        _lane(repo, 238)
        walked = _merge_both_ways(repo, 237, 238)
        assert [(order, code, conflicts) for order, code, conflicts, _ in walked if code or conflicts] == [], (
            "two rounds' closes share a line; the recipe edits a file both write"
        )
        assert [(order, checked) for order, _, _, checked in walked if checked[0] != 0] == [], "--check is not clean"

    def test_the_merged_index_is_both_lanes_work(self, tmp_path):
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        _lane(repo, 238)
        _git(repo, "checkout", "-q", "-B", "try", "lane-237")
        _git(repo, "merge", "--no-edit", "lane-238")
        done = subprocess.run(
            [sys.executable, str(CLOSE_TOOL), "--index", "--scenarios", str(repo / SCENARIOS)],
            capture_output=True,
            text=True,
            check=True,
        )
        ids = re.findall(r"^\| (UX-\d+) ", done.stdout, re.MULTILINE)
        assert ids == ["UX-9237", "UX-9238", "UX-9805", "UX-9806"], done.stdout

    def test_the_walk_sees_a_shared_file(self, tmp_path):
        """The discriminator: a recipe step appending to one shared file conflicts, so a clean walk means something."""
        repo = _scratch(tmp_path)
        shared = f"{AUDITS}/agent-runs.md"

        def append_to_the_shared_ledger(repo, round_):
            with (repo / shared).open("a", encoding="utf-8") as fh:
                fh.write(f"| {round_} | row |\n")

        RECIPE.append(append_to_the_shared_ledger)
        try:
            _lane(repo, 237)
            _lane(repo, 238)
        finally:
            RECIPE.remove(append_to_the_shared_ledger)
        walked = _merge_both_ways(repo, 237, 238)
        assert all(code and conflicts == [shared] for _order, code, conflicts, _ in walked), walked

    def test_the_walk_sees_an_index_row_deleted(self, tmp_path):
        """The old `--move` took its row out of the README; adjacent rows in two lanes conflict."""
        repo = _scratch(tmp_path)
        readme = f"{SCENARIOS}/README.md"

        def delete_the_readme_row(repo, round_):
            text = (repo / readme).read_text(encoding="utf-8")
            for n in _closing(round_):
                text = text.replace(_open_row(n) + "\n", "")
            (repo / readme).write_text(text, encoding="utf-8")

        RECIPE.append(delete_the_readme_row)
        try:
            _lane(repo, 237)
            _lane(repo, 238)
        finally:
            RECIPE.remove(delete_the_readme_row)
        walked = _merge_both_ways(repo, 237, 238)
        assert all(code and conflicts == [readme] for _order, code, conflicts, _ in walked), walked

    def test_each_lane_wrote_only_its_own_files(self, tmp_path):
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        changed = _git(repo, "diff", "--name-only", "main", "lane-237").stdout.split()
        closed, filed = _closing(237), 9000 + 237
        assert sorted(changed) == sorted(
            [
                f"{AUDITS}/round-237.md",
                f"{AUDITS}/runs/round-237.md",
                *(f"{SCENARIOS}/closed/UX-{n}.md" for n in closed),
                f"{SCENARIOS}/UX-{filed}-a-row-filed-in-round-237.md",
                "tools/lane_237.py",
                *(f"{SCENARIOS}/UX-{n}-a-row.md" for n in closed),
            ]
        ), changed


class TestTheRegistersHoldNoLaneRow:
    def test_the_round_register_is_untracked_and_ignored(self):
        tracked = _git(REPO, "ls-files", "--", f"{AUDITS}/round-register.md").stdout.split()
        assert tracked == [], "round-register.md is derived and published to records, never committed"
        ignored = _git(REPO, "check-ignore", "-q", f"{AUDITS}/round-register.md", check=False)
        assert ignored.returncode == 0, "round-register.md must be gitignored"

    def test_agent_runs_holds_no_row_above_the_freeze(self):
        rounds = [int(run["round"]) for run in dev_process_bands.ledger_runs(REPO / AUDITS / "agent-runs.md")]
        assert rounds and max(rounds) <= FROZEN_AT, f"agent-runs.md has a round {max(rounds)} row; fragments take it"

    def test_directions_history_holds_no_history_row_above_the_freeze(self):
        text = (REPO / AUDITS / "directions-history.md").read_text(encoding="utf-8")
        rows = [int(n) for n in re.findall(r"^\| \[(\d+)\]\(round-\d+\.md\)", text, re.MULTILINE)]
        assert rows and max(rows) <= FROZEN_AT, f"directions-history.md has a history row for round {max(rows)}"

    def test_the_audits_readme_lists_no_round_above_the_freeze(self):
        text = (REPO / AUDITS / "README.md").read_text(encoding="utf-8")
        listed = [int(n) for n in re.findall(r"\]\(round-(\d+)\.md\)", text)]
        assert listed and max(listed) <= FROZEN_AT, f"audits/README.md lists round {max(listed)}"

    @pytest.mark.parametrize("name", ["agent-runs.md", "directions-history.md", "README.md"])
    def test_a_frozen_file_names_its_freeze(self, name):
        text = (REPO / AUDITS / name).read_text(encoding="utf-8")
        assert re.search(rf"frozen at round {FROZEN_AT}", text, re.IGNORECASE), f"{name} carries no freeze pointer"


ROW = re.compile(
    r"^\| UX-\d+ \| \[.+\]\(UX-\d{4}-[^)]+\.md\) \| [a-z-]+ \| (High|Medium|Low) \| .+ \| [^ ]+( [A-Za-z/& ]+)? \|$"
)


def _index(scenarios):
    done = subprocess.run(
        [sys.executable, str(CLOSE_TOOL), "--index", "--scenarios", str(scenarios)],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    return done.stdout.splitlines()


class TestTheOpenIndexIsDerived:
    def test_the_readme_holds_no_row(self):
        text = (REPO / SCENARIOS / "README.md").read_text(encoding="utf-8")
        assert not re.search(r"^\| UX-", text, re.MULTILINE), "the open table is derived; a README row is a shared line"

    def test_the_real_index_is_every_task_file_no_closed_row_names(self):
        lines = _index(REPO / SCENARIOS)
        assert lines[0].startswith("| ID | Scenario | Topic | Priority | Serves | Status |"), lines[0]
        rows = lines[2:]
        assert rows and all(ROW.match(row) for row in rows), [row for row in rows if not ROW.match(row)][:3]
        ids = [int(re.match(r"\| UX-(\d+) ", row).group(1)) for row in rows]
        closed = {int(re.sub(r"\D", "", uid)) for uid in dev_close_task.closed_ids()}
        files = {int(m.group(1)) for p in (REPO / SCENARIOS).glob("UX-*.md") if (m := re.match(r"UX-(\d{4})-", p.name))}
        assert ids == sorted(files - closed)

    def test_a_row_is_its_headers_and_nothing_else(self, tmp_path):
        (tmp_path / "closed").mkdir()
        header = "**Priority:** High | **Status:** \U0001f7e1 In Progress \u2014 an arm done | **Depends on:** UX-1"
        (tmp_path / "UX-0007-x.md").write_text(
            f"# UX-7: a | b title\n\n{header} | **Topic:** cli | **Area:** tools\n", encoding="utf-8"
        )
        (tmp_path / "UX-0003-y.md").write_text(
            f"# UX-3: plain\n\n{header} | **Serves:** R4, R5 | **Topic:** docs\n", encoding="utf-8"
        )
        rows = _index(tmp_path)[2:]
        assert rows == [
            "| UX-3 | [plain](UX-0003-y.md) | docs | High | R4, R5 | \U0001f7e1 In Progress |",
            "| UX-7 | [a \\| b title](UX-0007-x.md) | cli | High | \u2014 | \U0001f7e1 In Progress |",
        ]

    def test_the_index_is_published_to_records_beside_the_area_pages(self, tmp_path):
        assert dev_records.PAGE_HOMES["open-index.md"] == "docs/backlog/open-index.md"
        dev_area_pages.write_pages(tmp_path, "https://example.test/blob/abc/scenarios")
        page = (tmp_path / "open-index.md").read_text(encoding="utf-8")
        assert "](https://example.test/blob/abc/scenarios/UX-" in page and "](UX-" not in page
        assert page.count("\n| UX-") == len(_index(REPO / SCENARIOS)) - 2
