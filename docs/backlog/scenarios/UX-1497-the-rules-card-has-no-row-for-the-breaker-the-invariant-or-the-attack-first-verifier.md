# UX-1497: the rules card has no row for the `breaker`, the named invariant or the verifier that attacks first

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-1491, UX-1492, UX-1493 | **Found by:** review 42 (2026-12-01) | **Serves:** a session that starts at `rules.md`, as `CLAUDE.md` tells it to | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

`rules.md` is "every rule this repository holds a session to, one line each,
with the guard". Three rules landed in round 181's window and sit in
`CLAUDE.md`, `.claude/agents/` and the guards, and on the card in no row:

```text
$ grep -n "breaker\|Invariant\|UX-1491\|UX-1492\|UX-1493" docs/contributing/rules.md docs/contributing/fixing-guide.md
fixing-guide.md:482: tools/dev_breaker_due.py ... (UX-1491)       (the §6 map row only)
(rules.md: no match)
$ grep -ln "breaker" tests/unit/*.py
test_a_row_that_shares_state_names_its_invariant.py  test_systems_code_gets_a_breaker.py  test_the_agent_configuration_holds.py
```

`UX-1491` (a `breaker` attacks systems code when `dev_breaker_due.py` says so),
`UX-1492` (a row that shares state names its `Invariant:`) and `UX-1493` (the
verifier attacks before it conforms, at the writer's model in systems code)
each have a guard and an argument in their task file, and no paragraph in
the fixing guide for the card to link.

## Required Fix

Three rows in `rules.md`, each naming its guard, and one fixing-guide
paragraph for the section that argues them (§2 or §3, wherever the verifier
row lives), carrying the 13-window and 23-defect figures the briefs cite
with their commands.

## Out of Scope

The briefs' own text; whether the three rules are right.

## Acceptance Test

A guard reads each `.claude/agents/*.md` rule that cites a `UX-` id and a
guard file, and finds the id on a `rules.md` row; deleting a row reddens it.
