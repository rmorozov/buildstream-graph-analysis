"""`UX-1908`: from round 208 every ledger row is priced, and a lane's own session is a row.

holds: rules.md#a-systems-lane-is-designed-before-it-is-built-a-decision-with-proof-then-the-breakers-attacks-ux-1904-two-passes-with-a-new-high-in-the-lanes-code-send-it-back-to-the-architect-ux-1905-the-implementers-model-is-read-from-the-decision-ux-1906-a-review-fix-names-the-invariant-it-restores-ux-1907-from-round-208-every-run-the-lanes-session-included-is-a-priced-ledger-row-ux-1908
"""

import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_track_cost as cost

LEDGER = REPO / "docs/audits/agent-runs.md"
#: The first round run under the rule; rounds 179-206 priced about one row in ten.
FIRST = 208
MODEL = re.compile(r"^(opus|sonnet|haiku|fable)-\d+(-\d+)*$")
#: Named, not patterned (`UX-757`): rounds whose runs left no transcript here, so a model or cost cell may hold `—`,
#: the ledger's unknown (`UX-1351`), and nothing else; a guessed price is worse than a missing one.
NO_TRANSCRIPT_WAIVER = {"226": ("2026-12-19", "the lab lane's runs: no transcripts in the container, 28 rows")}


def problems(text):
    """Each priced round's unpriced rows, and each such round with no `session` row."""
    rounds, bad = {}, []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        number = re.match(r"(\d+)", cells[0]) if line.startswith("| ") and len(cells) >= 9 else None
        if not number or int(number.group(1)) < FIRST:
            continue
        rounds.setdefault(cells[0], set()).add(cells[1])
        unknown = "—" if cells[0] in NO_TRANSCRIPT_WAIVER else None
        if not MODEL.match(cells[2]) and cells[2] != unknown:
            bad.append(f"round {cells[0]} {cells[1]}: model {cells[2]!r} has no version")
        if not re.match(r"^\$\d", cells[7]) and cells[7] != unknown:
            bad.append(f"round {cells[0]} {cells[1]}: cost {cells[7]!r} is not a price")
    bad += [f"round {name} has no session row" for name, agents in rounds.items() if "session" not in agents]
    return bad


def _row(round_, agent="implementer", model="sonnet-5-5", price="$1.20"):
    return f"| {round_} | {agent} | {model} | UX-1 | 120k | 40 | 12 m | {price} | complete | — |"


def test_the_ledger_holds():
    assert problems(LEDGER.read_text(encoding="utf-8")) == []


def test_a_priced_round_passes():
    assert problems("\n".join([_row(208), _row(208, "session", "opus-5-5", "$7.80")])) == []


def test_an_unpriced_or_unversioned_row_is_named():
    found = problems("\n".join([_row(208, price="—"), _row(208, model="sonnet"), _row(208, "session")]))
    assert len(found) == 2 and "cost '—'" in found[0] and "model 'sonnet'" in found[1]


def test_a_round_with_no_session_row_is_named():
    assert problems(_row(209)) == ["round 209 has no session row"]


def test_only_a_waived_round_may_say_unknown_and_only_with_the_dash():
    waived, other = sorted(NO_TRANSCRIPT_WAIVER)[0], str(max(map(int, NO_TRANSCRIPT_WAIVER)) + 1)
    assert problems("\n".join([_row(waived, model="—", price="—"), _row(waived, "session", "opus-5-5")])) == []
    rows = [_row(waived, model="n/a", price="n/a"), _row(other, price="—")]
    found = problems("\n".join([*rows, _row(waived, "session", "opus-5-5"), _row(other, "session")]))
    assert len(found) == 3 and "'n/a'" in found[0] and "'n/a'" in found[1] and f"round {other}" in found[2]


def test_older_rounds_are_left_alone():
    assert problems(_row(206, model="unknown", price="unknown")) == []


def test_the_cost_tool_names_a_session_row(tmp_path, capsys):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text('{"message": {"model": "claude-opus-5-5", "id": "m1", "usage": {}}}\n', encoding="utf-8")
    assert cost.main(["--ledger", str(transcript), "--round", "208", "--agent", "session"]) == 0
    assert capsys.readouterr().out.startswith("| 208 | session | opus-5-5 |")


def test_the_session_cell_replaces_an_attributed_agent(tmp_path, capsys):
    transcript = tmp_path / "t.jsonl"
    record = '{"attributionAgent": "implementer", "message": {"model": "claude-opus-5-5", "id": "m1", "usage": {}}}'
    transcript.write_text(record + "\n", encoding="utf-8")
    assert cost.main(["--ledger", str(transcript), "--round", "208", "--agent", "session"]) == 0
    row = capsys.readouterr().out.strip()
    assert row.startswith("| 208 | session | opus-5-5 |") and row.count("|") == 11
