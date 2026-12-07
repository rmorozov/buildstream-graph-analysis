"""`UX-1497`: an agent-brief rule from `UX-1491` on whose task names a guard file is a `rules.md` row with that guard."""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
AGENTS = REPO / ".claude" / "agents"
SCENARIOS = REPO / "docs" / "backlog" / "scenarios"
RULES = REPO / "docs" / "contributing" / "rules.md"
#: The first rule the card missed; earlier brief citations predate the breaker and are the card's own history.
FIRST = 1491


def _guarded_rules():
    """`{id: guard file}` for each id from FIRST cited in a brief whose task file's Guard names a test file."""
    cited = {int(n) for path in AGENTS.glob("*.md") for n in re.findall(r"UX-(\d+)", path.read_text())}
    rules = {}
    for number in sorted(n for n in cited if n >= FIRST):
        [task] = list(SCENARIOS.glob(f"UX-{number}-*.md")) + list(SCENARIOS.glob(f"closed/UX-{number}-*.md")) or [None]
        assert task is not None, f"UX-{number} is cited by an agent brief and has no task file"
        guard = re.search(r"^\*\*Guard:\*\*(.*)$", task.read_text(), re.M)
        files = re.findall(r"(test_\w+\.py)", guard.group(1) if guard else "")
        if files:
            rules[number] = files[0]
    return rules


def test_each_guarded_agent_rule_is_a_card_row():
    rules = _guarded_rules()
    assert {1491, 1492, 1493} <= rules.keys(), rules
    rows = [line for line in RULES.read_text().splitlines() if line.startswith("| ")]
    missing = [
        f"UX-{number} ({guard})"
        for number, guard in rules.items()
        if not any(f"UX-{number}" in row and guard in row for row in rows)
    ]
    assert not missing, f"rules.md has no row naming {missing}"


def test_the_fixing_guide_argues_them():
    guide = (REPO / "docs" / "contributing" / "fixing-guide.md").read_text()
    paragraph = next(block for block in guide.split("\n\n") if "A row is not the unit a defect lives in" in block)
    for number in (1491, 1492, 1493):
        assert f"UX-{number}" in paragraph
    assert "23 behaviour defects" in paragraph and "Thirteen" in paragraph
