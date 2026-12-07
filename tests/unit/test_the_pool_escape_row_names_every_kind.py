"""`UX-1659`: `cli.md`'s `pool-escape` row names every escape kind the finding has, and its longest-process bound."""

import pathlib

from bga import findings
from tools.native_trace import pool_escapes

REPO = pathlib.Path(__file__).resolve().parents[2]
CLI = REPO / "docs" / "guides" / "cli.md"
BOUND = "longest single process"


def _row():
    rows = [line for line in CLI.read_text().splitlines() if line.startswith("| `pool-escape` |")]
    assert len(rows) == 1, f"cli.md has {len(rows)} `pool-escape` rows"
    return rows[0]


def test_every_kind_is_named_in_the_finding_s_own_words():
    row = _row()
    missing = [kind for kind, words in findings._ESCAPE_WHOLE.items() if f"**{words}**" not in row]
    assert not missing, f"cli.md's pool-escape row does not name the kind(s) {missing} in the finding's words"


def test_the_bound_is_the_longest_process():
    assert BOUND in " ".join(pool_escapes.gain_bound.__doc__.split()), "gain_bound no longer bounds by the longest"
    assert f"**{BOUND}**" in _row()
