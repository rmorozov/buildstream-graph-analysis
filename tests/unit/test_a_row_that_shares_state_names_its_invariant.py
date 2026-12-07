"""`UX-1492`: the architect names a shared-state row's invariant, and naming one makes the breaker due.

holds: rules.md#a-row-that-shares-state-names-its-invariant-and-its-guard-extends-a-seeded-walk-with-injected-faults-ux-1492
"""

import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools import dev_breaker_due as breaker

ARCHITECT = REPO / ".claude/agents/architect.md"


def _template():
    text = ARCHITECT.read_text(encoding="utf-8")
    return re.search(r"```text\n(.*?)```", text, re.S).group(1)


def test_the_return_template_has_an_invariant_line_and_stays_in_its_cap():
    template = _template()
    assert re.search(r"^Invariant:", template, re.M), "architect.md returns no Invariant: line"
    assert len(template.splitlines()) <= 15, "the template outgrew the fifteen lines the brief allows"


def test_the_rule_asks_for_a_seeded_walk_with_injected_faults():
    body = " ".join(ARCHITECT.read_text(encoding="utf-8").split())
    assert "A row that shares state names its invariant" in body
    assert "test_the_pool_never_holds_more_than_its_ceiling.py" in body
    assert (REPO / "tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py").is_file()
    for fault in ("a signal", "ENOSPC", "a colliding pid"):
        assert fault in body, fault


def _task(invariant):
    return f"# UX-1\n\n## Decision\n\n```text\nRoute: x\n{invariant}\n```\n\n## Outcome\n\nInvariant: in prose\n"


def test_a_named_invariant_is_read_from_the_decision():
    assert breaker.names_invariant(_task("Invariant: vault + proxies + held = pool"))


def test_none_or_no_decision_is_not():
    assert not breaker.names_invariant(_task("Invariant: none"))
    assert not breaker.names_invariant(_task("Class: product"))
    assert not breaker.names_invariant("# UX-1\n\nInvariant: vault + proxies + held = pool\n")
