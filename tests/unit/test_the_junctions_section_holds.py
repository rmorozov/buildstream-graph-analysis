"""UX-2189: one section states what a junction changes for each command,
for a local and a remote junction, and the two stale sentences stay gone."""

import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GUIDE = REPO / "docs" / "guides" / "real-project.md"
HEADING = "## Working with junctions"


def _section() -> str:
    text = GUIDE.read_text(encoding="utf-8")
    start = text.index(HEADING)
    end = text.index("\n## ", start + len(HEADING))
    return text[start:end]


def _rows() -> list[list[str]]:
    lines = [line for line in _section().splitlines() if line.startswith("| ")]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in lines[2:]]


def _subcommands() -> set[str]:
    out = subprocess.run(
        [sys.executable, "-m", "bga.cli", "--help"], capture_output=True, text=True, check=True, cwd=REPO
    ).stdout
    return set(re.findall(r"^\s{2,6}([a-z][a-z-]+)\s", out, re.M))


def test_every_row_names_both_junction_kinds():
    rows = _rows()
    assert len(rows) >= 8
    for row in rows:
        assert len(row) == 4, row
        assert row[2] and row[3], row


def test_every_command_the_table_names_is_a_bga_subcommand():
    known = _subcommands()
    named = {m for row in _rows() for m in re.findall(r"`bga ([a-z-]+)", row[0])}
    assert named, "the table names no command"
    assert named <= known, named - known


def test_the_stale_sentences_are_gone():
    assert "counted as unreadable rather" not in GUIDE.read_text(encoding="utf-8")
    jobserver = (REPO / "docs" / "guides" / "jobserver.md").read_text(encoding="utf-8")
    assert "real-project.md#working-with-junctions" in jobserver
    assert "cannot pick one" in jobserver
