# UX-1492: a row whose code shares state across processes names no invariant, so its guards test one window each

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-993`, `UX-1491` | **Found by:** the workflow review of 2026-12-01 (Ruslan's thread "Review agentic workflow review escapes") | **Serves:** every round that touches the jobserver, the wrappers, the hook or the tracer | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_row_that_shares_state_names_its_invariant.py`

## Motivation

Rounds 179-180 cut the jobserver's corner cases one defect per row, and
each row's guard reproduces its own window. The owner's review then found
13 more windows of the same three kinds (5 races, 4 injected I/O faults, 4
colliding identities), several in the code that closed the first ones.
One invariant - vault + proxies + held = pool - stood behind all of them,
and one seeded walk already checks it
(`test_the_pool_never_holds_more_than_its_ceiling.py`, 400 steps) with no
fault in it. The architect's Decision has no line for an invariant.

## Required Fix

1. The architect's return carries `Invariant:` - what is conserved or owned
   once, and the seeded walk that injects faults against it, or none.
2. A rule: a row that shares state names it, and its Guard extends a seeded
   walk with a signal at each step, ENOSPC on each append, a colliding pid.
3. A task file in the diff whose Decision names an invariant makes
   `dev_breaker_due.py` say due.

## Out of Scope

Writing the fault-injecting walk itself: the next jobserver row's Guard.

## Acceptance Test

`python3 -m pytest -q -p no:xdist tests/unit/test_a_row_that_shares_state_names_its_invariant.py`
in this checkout: green, and each mutation in the Outcome reddens it.

## Outcome

Gap: `grep -c "^Invariant:" .claude/agents/architect.md` on `52e2c13b` printed 0.

Close: the line is in the template (10 lines, under the brief's 15), and
`names_invariant` reads it from the Decision only.

Acceptance Test: 4 passed.

| mutation | reddened | count |
|---|---|---|
| template line renamed `Invariants:` | `test_the_return_template_has_an_invariant_line_and_stays_in_its_cap` | 1 failed |
| "ENOSPC on each append" dropped from the rule | `test_the_rule_asks_for_a_seeded_walk_with_injected_faults` | 1 failed |
| `none` counts as an invariant | `test_none_or_no_decision_is_not` | 1 failed |
| the Decision read to the end of the file | same | 1 failed |
| the whole file read, no Decision needed | same, and the named case | 2 failed |
| reverted | — | 4 passed |
