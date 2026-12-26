# UX-1941: `UX-1662` is closed in no round document, and round 207's history row says the priced ledger starts at round 209 where the rule and its guard say 208

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 48, 2026-12-07 | **Serves:** a reader of the round history looking for where a row closed, or from which round a ledger row is priced | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

```text
$ grep -ln "UX-1662" docs/audits/round-*.md docs/audits/directions-history.md docs/audits/README.md
$                                                                  # empty; the row is in closed/0013.md only (PR #379)
$ grep -o "from round 20[0-9] every ledger row is priced" docs/audits/directions-history.md
from round 209 every ledger row is priced                          # the [207] row, :396
$ grep -n "^FIRST" tests/unit/test_a_run_row_carries_its_model_and_cost.py; grep -o "from round 208 every [a-z]*" docs/contributing/rules.md .claude/agents/closer.md
17:FIRST = 208
docs/contributing/rules.md:from round 208 every run
.claude/agents/closer.md:from round 208 every row
```

Round 208 was renumbered to 209 (`round-209.md`'s note) and no round 208 document exists, so the first priced rows are round 209's
(17 rows); the rule, the closer and the guard still say 208 and the history's rows say 209. Of the 26 closes since review 47,
`UX-1662` is the one that no round document's `closed` block carries (`round-197.md`, `206`, `207` and `209` carry the other 25).

## Decomposition

surfaces: `docs/audits/round-209.md` (or the round whose lane closed #379), `docs/audits/directions-history.md` (that round's row and row 207), `docs/contributing/rules.md`, `.claude/agents/closer.md`
guards: none
gap: a renumbered round and a close that no round document names
track: judgement

## Required Fix

`UX-1662` on a `closed` line and in a history row, found with `git log -S "UX-1662" -- docs/backlog/scenarios/closed`; one reading of
"from round N" in the four places, which is a choice between moving `FIRST` to 209 with its guard's rows or saying 208 had no rows.

## Out of Scope

`UX-1756`'s round-197 history row, which now also omits `UX-1740` and `UX-1780`..`UX-1788` (the `closed` line of `round-197.md`
names twelve, the history row two).

## Acceptance Test

`grep -l "UX-1662" docs/audits/round-*.md` names a file, and `grep -rn "from round 20[0-9] every" docs/audits/directions-history.md docs/contributing/rules.md .claude/agents/closer.md` names one number.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): the row's two greps.

```text
grep -l UX-1662 docs/audits/round-*.md directions-history.md README.md -> empty
directions-history.md:401 'from round 208', :403 'from round 209'; rules.md:27 and closer.md:25 'from round 208'; FIRST = 208
```
