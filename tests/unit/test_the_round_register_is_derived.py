"""`UX-744`/`UX-782`: `dev_round_register.py`'s pure functions, over
fixtures - not the live repository, so a guard here does not depend on
which commits happen to exist when the suite runs, and mutation
testing does not need a real commit to land first.
"""

import os
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from tools import dev_round_register as reg


class TestDocumentedRoundsReadsFilenames:
    """`UX-782`: one half of the committed union - a numeric
    `round-N.md`, never `round-register.md` itself."""

    def test_a_numeric_document_is_named(self, tmp_path):
        (tmp_path / "docs" / "audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-9.md").write_text("x", encoding="utf-8")
        assert reg.documented_rounds(tmp_path) == {"9"}

    def test_the_register_itself_is_not_a_round(self, tmp_path):
        (tmp_path / "docs" / "audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-register.md").write_text("x", encoding="utf-8")
        assert reg.documented_rounds(tmp_path) == set()


class TestRoundsJoinsTwoSources:
    """A document and the ledger each contribute a round the other
    does not know about, so removing either's contribution is visible
    here. Never `git log` (`UX-782`): reachability is a property of
    the clone, and the union is fixture-driven so a fixture never
    touches disk or git either."""

    def test_a_ledger_only_round_has_no_dateline_to_read(self):
        result = reg.rounds(documented=set(), ledger_runs=[{"round": "5"}], named=set(), dates=lambda n: None)
        assert result == {"5": {"date": ""}}

    def test_a_document_only_round_reads_its_own_dateline(self):
        result = reg.rounds(
            documented={"7"}, ledger_runs=[], named=set(), dates=lambda n: "2026-01-01" if n == "7" else None
        )
        assert result == {"7": {"date": "2026-01-01"}}

    def test_a_round_in_both_is_named_once(self):
        result = reg.rounds(documented={"7"}, ledger_runs=[{"round": "7"}], named=set(), dates=lambda n: "2026-01-01")
        assert set(result) == {"7"}

    def test_a_task_file_only_round_is_named(self):
        """`UX-926`: the third source - a round no document and no
        ledger row records, claimed only by a task file."""
        result = reg.rounds(documented=set(), ledger_runs=[], named={"200"}, dates=lambda n: None)
        assert result == {"200": {"date": ""}}


def _task(root, name, body):
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(body, encoding="utf-8")


HEADER = (
    "# UX-9: x\n\n**Priority:** Low | **Status:** 🟢 Done | "
    "**Found by:** round {found} — a note | **Topic:** guards\n\n"
    "## Motivation\n\n**Round 7, 2026-01-01** is a mention here.\n\n"
)


class TestTaskFileRoundsReadsTheThreeMarkers:
    """`UX-926`: an Outcome heading's `(round N`, an Outcome's bold
    `**Round N`, and the header's `Found by: round N` - and nothing
    above the Outcome, where a bold round is prose."""

    def test_each_marker_is_read(self, tmp_path):
        _task(
            tmp_path,
            "UX-0009-a.md",
            HEADER.format(found=11) + "## Outcome (round 12, 2026-01-02) — 🟢 Done\n\nx\n\n"
            "**Round 13, 2026-01-03.** more\n",
        )
        assert reg.task_file_rounds(tmp_path) == {"11", "12", "13"}

    def test_a_bold_round_above_the_outcome_is_a_mention(self, tmp_path):
        _task(tmp_path, "UX-0009-a.md", HEADER.format(found=11))
        assert reg.task_file_rounds(tmp_path) == {"11"}


class TestDocumentDate:
    """The round's own document, read directly - the source the ids
    column should have used, and now the date-comparison test does."""

    def test_the_first_stated_date_wins(self, tmp_path):
        (tmp_path / "docs" / "audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-9.md").write_text(
            "Opens at `abc123` (2026-01-05 10:00), closes 2026-01-06.\n", encoding="utf-8"
        )
        assert reg.document_date("9", repo=tmp_path) == "2026-01-05"

    def test_a_document_with_no_stated_date_is_none_here(self, tmp_path):
        (tmp_path / "docs" / "audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-9.md").write_text("No date in this text at all.\n", encoding="utf-8")
        assert reg._first_date_in_text((tmp_path / "docs/audits/round-9.md").read_text()) is None

    def test_a_missing_document_is_none(self, tmp_path):
        assert reg.document_date("404", repo=tmp_path) is None


class TestTheRegisterNamesEachRoundItsTitleAndLink:
    """`UX-2413`: the register is derived and published, never compared to a committed copy - what
    it still owes is a row per round, with the document's H1 and a link, none held back."""

    @staticmethod
    def _rows(reg_in, have, link_base=""):
        text = reg.render(reg_in, link_base, titles=lambda n: f"Round {n} - title", linked=lambda: have)
        return [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| round")]

    def test_a_documented_round_carries_its_h1_and_a_link(self):
        rows = self._rows({"5": {"date": "2026-01-01"}}, {"5"})
        assert rows == ["| 5 | 2026-01-01 | Round 5 - title | [round-5.md](round-5.md) |"]

    def test_an_undocumented_round_has_no_title_and_no_link(self):
        assert self._rows({"6": {"date": ""}}, set()) == ["| 6 |  |  |  |"]

    def test_the_link_base_pins_the_link(self):
        rows = self._rows({"5": {"date": ""}}, {"5"}, link_base="https://x/blob/abc/docs/audits/")
        assert rows[0].endswith("[round-5.md](https://x/blob/abc/docs/audits/round-5.md) |")

    def test_the_newest_undocumented_round_is_not_held_back(self):
        assert [r.split(" | ")[0] for r in self._rows({str(n): {"date": ""} for n in (1, 2, 3)}, {"1"})] == [
            "| 1",
            "| 2",
            "| 3",
        ]

    def test_the_h1_is_read_from_the_document(self, tmp_path):
        (tmp_path / "docs/audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-9.md").write_text("# Round 9 - a | b\n\nbody\n", encoding="utf-8")
        assert reg.document_title("9", repo=tmp_path) == "Round 9 - a \\| b"
        assert reg.document_title("8", repo=tmp_path) == ""

    def test_out_writes_the_register_into_the_directory(self, tmp_path, monkeypatch):
        monkeypatch.setattr(reg, "rounds", lambda: {"3": {"date": "d"}})
        monkeypatch.setattr(reg, "is_shallow", lambda: False)
        monkeypatch.setattr(sys, "argv", ["dev_round_register.py", "--out", str(tmp_path / "out")])
        assert reg.main() == 0
        assert "| 3 | d |" in (tmp_path / "out/round-register.md").read_text(encoding="utf-8")


class TestCheckDoesNotCompareACommittedCopy:
    """`UX-2413`: the file is gitignored; `--check` reds a git-only conflict and nothing about the file."""

    def test_check_is_clean_with_no_register_on_disk(self, tmp_path, monkeypatch):
        monkeypatch.setattr(reg, "REGISTER", tmp_path / "round-register.md")
        monkeypatch.setattr(reg, "is_shallow", lambda: False)
        monkeypatch.setattr(reg, "git_only_conflicts", lambda: [])
        assert reg.check() == []

    def test_check_does_not_read_a_stale_register(self, tmp_path, monkeypatch):
        path = tmp_path / "round-register.md"
        path.write_text("stale\n", encoding="utf-8")
        monkeypatch.setattr(reg, "REGISTER", path)
        monkeypatch.setattr(reg, "is_shallow", lambda: False)
        monkeypatch.setattr(reg, "git_only_conflicts", lambda: [])
        assert reg.check() == []


class TestGitOnlyRoundsAreCheckedAgainstTheTree:
    """The verifier's HOLD on `UX-782`: a `GIT_ONLY_ROUNDS` entry that
    gains a document or a ledger row must be a named problem, not a
    silent header drift - a synthetic `round-26.md` left `--check`
    green while the header still said 26 was git-only."""

    def test_a_conflict_names_the_round_and_where(self):
        found = dict(reg.git_only_conflicts(documented={"55"}, ledger_runs=[{"round": "31"}], named={"60"}))
        assert found == {55: "docs/audits/round-55.md", 31: "the ledger's round column", 60: "a task file"}

    def test_a_round_with_neither_is_not_a_conflict(self):
        assert reg.git_only_conflicts(documented=set(), ledger_runs=[], named=set()) == []

    def test_the_header_note_drops_a_conflicted_round(self):
        effective = reg._effective_git_only(documented={"31"}, ledger_runs=[], named=set())
        assert 31 not in effective
        assert set(effective) == set(reg.GIT_ONLY_ROUNDS) - {31}

    def test_check_reds_naming_the_round_and_where(self, tmp_path, monkeypatch):
        (tmp_path / "docs" / "audits").mkdir(parents=True)
        (tmp_path / "docs/audits/round-31.md").write_text("x\n", encoding="utf-8")
        monkeypatch.setattr(reg, "REPO", tmp_path)
        monkeypatch.setattr(reg, "REGISTER", tmp_path / "round-register.md")
        problems = reg.check()
        assert any("round 31" in p and "round-31.md" in p for p in problems), (
            f"a synthetic round-31.md must red naming 31 and where: {problems}"
        )


class TestFirstCommitDateReadsTheFilesOwnHistory:
    """`UX-782`'s replacement for the tautological register-vs-document
    comparison: an independent source, over the file's own path -
    never a subject match, so a commit mentioning the round in prose
    elsewhere cannot move it (the defect `commit_signal()` had)."""

    @staticmethod
    def _repo_with_a_document(root):
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        (root / "docs" / "audits").mkdir(parents=True)
        (root / "docs/audits/round-9.md").write_text("Run on 2026-02-01.\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(root), *env, "add", "-A"], check=True)
        commit_env = dict(os.environ, GIT_AUTHOR_DATE="2026-02-01T00:00:00", GIT_COMMITTER_DATE="2026-02-01T00:00:00")
        subprocess.run(
            ["git", "-C", str(root), *env, "commit", "-q", "-m", "round 9: opens"], check=True, env=commit_env
        )
        return root

    def test_the_add_commits_date_is_returned(self, tmp_path):
        root = self._repo_with_a_document(tmp_path / "r")
        assert reg.first_commit_date("9", repo=root) == "2026-02-01"

    def test_a_later_prose_mention_does_not_move_it(self, tmp_path):
        """`commit_signal()`'s defect, gone: a later commit naming the
        round in its subject touches a different file and must not
        change what `first_commit_date()` reads for round 9."""
        root = self._repo_with_a_document(tmp_path / "r")
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        (root / "other.txt").write_text("x", encoding="utf-8")
        subprocess.run(["git", "-C", str(root), *env, "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(root), *env, "commit", "-q", "-m", "round 9: mentioned again, elsewhere"], check=True
        )
        assert reg.first_commit_date("9", repo=root) == "2026-02-01"

    def test_an_unadded_round_is_none(self, tmp_path):
        root = self._repo_with_a_document(tmp_path / "r")
        assert reg.first_commit_date("404", repo=root) is None

    def test_the_default_branchs_squash_wins_over_the_branchs_own_add(self, tmp_path):
        """UX-1441: a branch carrying its pre-squash history reads the date `main` will hold."""
        root = self._repo_with_a_document(tmp_path / "r")
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        squash_env = dict(os.environ, GIT_AUTHOR_DATE="2026-02-03T00:00:00", GIT_COMMITTER_DATE="2026-02-03T00:00:00")
        tree = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD^{tree}"], capture_output=True, text=True, check=True
        ).stdout.strip()
        squash = subprocess.run(
            ["git", "-C", str(root), *env, "commit-tree", tree, "-m", "round 9 (#1)"],
            capture_output=True,
            text=True,
            check=True,
            env=squash_env,
        ).stdout.strip()
        subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/main", squash], check=True)
        assert reg.first_commit_date("9", repo=root) == "2026-02-03"

    def test_a_round_not_yet_on_the_default_branch_reads_head(self, tmp_path):
        root = self._repo_with_a_document(tmp_path / "r")
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        (root / "other.txt").write_text("x", encoding="utf-8")
        subprocess.run(["git", "-C", str(root), *env, "add", "other.txt"], check=True)
        subprocess.run(["git", "-C", str(root), *env, "commit", "-q", "-m", "main without round 9"], check=True)
        tree = subprocess.run(
            ["git", "-C", str(root), "mktree"], input="", capture_output=True, text=True, check=True
        ).stdout.strip()
        empty = subprocess.run(
            ["git", "-C", str(root), *env, "commit-tree", tree, "-m", "main"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        subprocess.run(["git", "-C", str(root), "update-ref", "refs/remotes/origin/main", empty], check=True)
        assert reg.first_commit_date("9", repo=root) == "2026-02-01"


class TestShallowDepthReadsTheMarker:
    """`UX-782`: the number a shallow-clone skip names, read from the
    same marker `is_shallow()` reads - no second `git` call."""

    def test_no_marker_is_zero(self, tmp_path):
        (tmp_path / ".git").mkdir()
        assert reg.shallow_depth(tmp_path) == 0

    def test_the_markers_own_entries_are_counted(self, tmp_path):
        (tmp_path / ".git").mkdir()
        (tmp_path / ".git/shallow").write_text("a\nb\n", encoding="utf-8")
        assert reg.shallow_depth(tmp_path) == 2


class TestAShallowCloneIsRefused:
    """`UX-776`: `git log` stops at the shallow boundary, so the
    derivation is a property of the checkout. This container's 610
    commits derived 32 rounds; CI's 1,538 derived 71, and `--check`
    reddened on the register `--write` had produced here."""

    @staticmethod
    def _repo(root, commits, shallow=False):
        """A repository with a real history. A cut one is made by
        cloning this at `--depth 1`, not by writing a marker."""
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        for n in range(commits):
            subprocess.run(["git", "-C", str(root), *env, "commit", "-q", "--allow-empty", "-m", f"c{n}"], check=True)
        return root

    def test_check_refuses_rather_than_deriving_from_half_a_history(self, tmp_path, monkeypatch):
        origin = self._repo(tmp_path / "o", commits=3)
        root = tmp_path / "r"
        subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{origin}", str(root)], check=True)
        monkeypatch.setattr(reg, "REPO", root)
        monkeypatch.setattr(reg, "rounds", lambda: {"3": {"date": "d"}})
        problems = reg.check()
        assert problems and "shallow" in problems[0], problems

    def test_a_left_behind_marker_is_not_a_shallow_history(self, tmp_path):
        """The one CI taught: the file's presence is a proxy. `UX-781`:
        the marker names a real commit that HEAD cannot reach, so an
        empty file is not what makes this pass - a boundary off this
        history cuts nothing this derivation walks."""
        root = self._repo(tmp_path / "r", commits=2)
        env = ["-c", "user.email=t@t", "-c", "user.name=t"]
        subprocess.run(["git", "-C", str(root), *env, "commit", "-q", "--allow-empty", "-m", "off-history"], check=True)
        off = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        subprocess.run(["git", "-C", str(root), "reset", "-q", "--hard", "HEAD~1"], check=True)
        (root / ".git" / "shallow").write_text(off + "\n", encoding="utf-8")
        assert not reg.is_shallow(root)

    def test_a_complete_clone_is_not_refused(self, tmp_path, monkeypatch):
        """The discriminator: the same tree without the boundary
        passes, so the refusal reads history and not a directory."""
        root = self._repo(tmp_path / "r", commits=2)
        monkeypatch.setattr(reg, "REPO", root)
        assert reg.check() == []

    def test_a_depth_fetch_onto_a_complete_clone_is_shallow(self, tmp_path):
        """`UX-781`, and the case that falsified the first two
        readings. The clone is complete, so every object is on disk and
        no parent is missing - but a `--depth` fetch grafts a boundary
        and `git log` stops at it. CI did this to itself at
        `ci.yml`'s base-diff step, on the 3.11 job only."""
        origin = self._repo(tmp_path / "o", commits=6)
        root = tmp_path / "r"
        subprocess.run(["git", "clone", "-q", f"file://{origin}", str(root)], check=True)
        assert not reg.is_shallow(root), "a full clone, before the fetch"
        walked = len(
            subprocess.run(
                ["git", "-C", str(root), "rev-list", "--count", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.split()
        )
        subprocess.run(
            ["git", "-C", str(root), "fetch", "--no-tags", "--depth=2", "origin", "HEAD"],
            check=True,
            capture_output=True,
        )
        boundary = (root / ".git" / "shallow").read_text(encoding="utf-8").split()
        assert boundary, "the depth fetch wrote no boundary"
        # The reading UX-776 shipped: the parent objects are all still
        # here, so object-presence reads this repository as complete.
        present = all(
            subprocess.run(
                ["git", "-C", str(root), "cat-file", "-e", line.split()[1]], capture_output=True, check=False
            ).returncode
            == 0
            for sha in boundary
            for line in subprocess.run(
                ["git", "-C", str(root), "cat-file", "-p", sha], capture_output=True, text=True, check=True
            ).stdout.splitlines()
            if line.startswith("parent ")
        )
        assert present, "no parent object is missing - the falsifying half"
        assert reg.is_shallow(root), (
            f"{walked} commits were reachable and the fetch grafted {boundary}; the derivation must refuse"
        )

    def test_the_real_checkout_is_complete(self):
        """The one that would have caught this round: a shallow clone
        writes a truncated register and CI reds on it."""
        assert not reg.is_shallow(), (
            "this checkout is shallow - run `git fetch --unshallow` before deriving anything from git history"
        )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
