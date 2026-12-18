# UX-1497: the rules card has no row for the `breaker`, the named invariant or the verifier that attacks first

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1491, UX-1492, UX-1493 | **Found by:** review 42 (2026-12-01) | **Serves:** a session that starts at `rules.md`, as `CLAUDE.md` tells it to | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_agent_rule_has_a_card_row.py`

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

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ grep -c "breaker\|Invariant\|UX-1491\|UX-1492\|UX-1493" docs/contributing/rules.md     # main 3ca511e7
0
```

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_an_agent_rule_has_a_card_row.py
2 passed in 0.17s
```

Three §3 rows on the card, each with its guard, beside the verifier row; one fixing-guide §3 paragraph, "A row is
not the unit a defect lives in", carrying the 23 defects (7+4, 7+5) by class and the 13 windows of one invariant,
both sourced to `UX-1491`'s and `UX-1492`'s Motivations.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | the `UX-1492` row deleted | 1 of 2 |
| M2 | the `UX-1491` row's guard cell blanked | 1 of 2 |
| M3 | `breaker.md` cites `UX-1645`, whose task names a guard, with no card row | 1 of 2 |
| M4 | `UX-1493` dropped from the guide paragraph | 1 of 2 |

### Deviation from the Required Fix

The guard reads brief citations from `UX-1491` on, joined to each task file's `**Guard:**`, not a brief line that
names its guard file: none of the three briefs names one, and twelve older cited ids with guards (`UX-420`..`UX-1327`)
are not on the card. Those are the card's history, not this row's gap; the 23 and 13 have no command, only the
owner's review counts the task files carry.
