"""`UX-2413`: two lanes closing different rounds touch no line in common.

(a) two scratch branches each run the closer's machine-written steps for their own
round and merge in either order with no conflict; (b) the registers that
used to take every round's row are untracked or frozen at round 236.

Extend the walk by appending a step to `RECIPE`: it gets the scratch repo and the round.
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

from tools import dev_process_bands

FROZEN_AT = 236
GIT = shutil.which("git") or "git"
AUDITS = "docs/audits"
#: Files the scratch repo carries from the real tree; the stand-ins below are what the recipe must leave alone.
COPIED = ("tools/dev_track_cost.py",)
FROZEN_STAND_INS = {
    f"{AUDITS}/agent-runs.md": "# Agent runs\n\nFrozen at round 236.\n",
    f"{AUDITS}/directions-history.md": "# History\n\n| round | found |\n|---|---|\n| [236](round-236.md) | x |\n",
    f"{AUDITS}/README.md": "# Audits\n\n[2](round-2.md)\n",
    ".gitignore": f"{AUDITS}/round-register.md\n",
}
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


def _round_document(repo, round_):
    _write(repo, f"{AUDITS}/round-{round_}.md", f"# Round {round_} - a lane\n\nBody.\n")


#: The closer's machine-written steps; each takes `(repo, round_)` and touches only that round's own files.
RECIPE = [_runs_fragment, _round_document]


def _scratch(tmp_path):
    repo = tmp_path / "scratch"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    for rel in COPIED:
        _write(repo, rel, (REPO / rel).read_text(encoding="utf-8"))
    for rel, text in FROZEN_STAND_INS.items():
        _write(repo, rel, text)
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


def _merge_both_ways(repo, first, second):
    """`[(order, returncode, conflicted paths)]` merging each lane into the other."""
    found = []
    for ours, theirs in ((first, second), (second, first)):
        _git(repo, "checkout", "-q", "-B", "try", f"lane-{ours}")
        done = _git(repo, "merge", "--no-edit", f"lane-{theirs}", check=False)
        conflicts = _git(repo, "diff", "--name-only", "--diff-filter=U").stdout.split()
        found.append((f"{ours}+{theirs}", done.returncode, conflicts))
        _git(repo, "merge", "--abort", check=False)
        _git(repo, "checkout", "-q", "main")
    return found


class TestTwoClosesMergeCleanly:
    def test_two_lanes_merge_in_either_order(self, tmp_path):
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        _lane(repo, 238)
        walked = _merge_both_ways(repo, 237, 238)
        assert [(order, code, conflicts) for order, code, conflicts in walked if code or conflicts] == [], (
            "two rounds' closes share a line; the recipe edits a file both write"
        )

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
        assert all(code and conflicts == [shared] for _order, code, conflicts in walked), walked

    def test_each_lane_wrote_only_its_own_files(self, tmp_path):
        repo = _scratch(tmp_path)
        _lane(repo, 237)
        changed = _git(repo, "diff", "--name-only", "main", "lane-237").stdout.split()
        assert sorted(changed) == [f"{AUDITS}/round-237.md", f"{AUDITS}/runs/round-237.md"]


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
