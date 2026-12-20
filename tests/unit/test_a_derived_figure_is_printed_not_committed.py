"""UX-996: a derived figure is computed where it is read, never committed.

19 catch-up merges since 2026-09-10 conflicted on 47 paths, 40 of them
registers or derived documents - `dev_close_task.py --check --write`
and `dev_touching.py --spread --write` re-derived only the closing
branch's own view. So neither writes any more: the counts sentence,
the topic table, `architecture.md`'s backlog count and the touch-map
spread are printed where a reader needs them, and `docs/backlog/areas/`
- the one *directory* of derived pages - is `git rm`ed rather than
regenerated. `closed.md` gets `merge=union` (`.gitattributes`): every
pair of closes collides on its last row, and union keeps both.
"""

import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))

import dev_close_task as close_task

#: The process documents a session reads, plus the three sites that
#: used to carry a committed figure - the same population
#: `test_the_process_documents_derive_their_figures.py` reads, widened
#: by the ones outside `.claude/`/`docs/contributing/` (`UX-996`).
#: The backlog itself is excluded: `closed.md` and a task file quote a
#: past measurement verbatim, as history (`UX-769`), and `docs/audits/`
#: round documents do the same.
_EXTRA = ("docs/design/architecture.md", "docs/backlog/scenarios/README.md", "CLAUDE.md")

SENTENCE_RE = re.compile(r"^\d+ scenarios: \*\*\d+ open\*\*, \d+ closed\.$", re.M)
TOPIC_TABLE_RE = re.compile(
    r"^\| Topic \| Open \| Total \|\n\|[-| ]+\|\n"
    r"(?:\|.*\n)+",
    re.M,
)
BACKLOG_COUNT_RE = re.compile(r"\d+ `docs/backlog/(?:scenarios|tasks)/` files")
SPREAD_FIGURE_RE = re.compile(r"\d+-\d+ of \d+ test files")


def _population():
    out = subprocess.run(["git", "ls-files"], cwd=REPO, check=True, capture_output=True, text=True).stdout.splitlines()
    return [
        REPO / p
        for p in out
        if (re.fullmatch(r"\.claude/.+\.md", p) or re.fullmatch(r"docs/contributing/[^/]+\.md", p) or p in _EXTRA)
    ]


def _hits(pattern):
    return [p for p in _population() if pattern.search(p.read_text(encoding="utf-8"))]


class TestNoTrackedDocumentCommitsADerivedFigure:
    def test_the_population_is_not_empty(self):
        assert len(_population()) >= 10, _population()

    def test_no_counts_sentence(self):
        assert _hits(SENTENCE_RE) == [], (
            f"the counts sentence is committed; `dev_close_task.py --counts` prints it: {_hits(SENTENCE_RE)}"
        )

    def test_no_topic_table(self):
        assert _hits(TOPIC_TABLE_RE) == [], (
            f"the topic table is committed; `dev_close_task.py --counts` prints it: {_hits(TOPIC_TABLE_RE)}"
        )

    def test_no_backlog_count(self):
        assert _hits(BACKLOG_COUNT_RE) == [], f"architecture.md's backlog count is committed: {_hits(BACKLOG_COUNT_RE)}"

    def test_no_spread_figure(self):
        assert _hits(SPREAD_FIGURE_RE) == [], (
            f"the touch-map spread is committed; `dev_touching.py --spread` prints it: {_hits(SPREAD_FIGURE_RE)}"
        )


class TestAreaPagesAreNeverCommitted:
    def test_git_ls_files_carries_no_area_page(self):
        out = subprocess.run(
            ["git", "ls-files", "docs/backlog/areas"], cwd=REPO, check=True, capture_output=True, text=True
        ).stdout
        assert out == "", f"a committed area page survives: {out}"


class TestCountsPrintsTheDerivation:
    def test_counts_prints_index_header(self):
        sentence, table = close_task.index_header()
        done = subprocess.run(
            [sys.executable, str(REPO / "tools/dev_close_task.py"), "--counts"],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        assert sentence in done.stdout, done.stdout
        assert table in done.stdout, done.stdout


if __name__ == "__main__":  # pragma: no cover
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
