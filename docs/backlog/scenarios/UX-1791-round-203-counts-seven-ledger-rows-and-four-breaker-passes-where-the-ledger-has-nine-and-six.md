# UX-1791: `round-203.md` counts seven ledger rows and four breaker passes, and the ledger and its own tables hold nine and six

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's review pass, 2026-12-05 | **Serves:** a reader who takes a round document's count for the ledger's | **Topic:** docs | **Area:** unassigned | **Shape:** bounded | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

```text
$ grep -n "seven rows for round 203\|ran four passes" docs/audits/round-203.md | cut -c1-110
37:The breaker ran four passes on this lane's diff. Each pass's findings were answered in a commit of the lane, or filed
74:`docs/audits/agent-runs.md`: seven rows for round 203. Cells the brief did not give are `unknown`, not estimated.
$ grep -c "^| 203 |" docs/audits/agent-runs.md; grep -c "^| 203 | breaker" docs/audits/agent-runs.md
9
6
$ awk '/^## Agents/{f=1} f&&/^\| (session|breaker|triager|closer)/{n++} END{print n}' docs/audits/round-203.md
9
```

The first count is taken before review 47's own ledger row (a researcher, round 203), which makes it 10; the document's
own "Breaker" section lists passes 1 to 6 (`:39-55`) and its Agents table nine rows. Round 198's sentence
("six rows for round 198") matches its ledger (6); the others (199, 201, 204, 205) carry no count.

## Decomposition

surfaces: `docs/audits/round-203.md:37` and `:74`
guards: none; `test_a_counted_figure_is_derived.py` derives `agent-runs.md`'s own sentence, not the round documents'
gap: a round document's ledger count is typed by the closer
track: bounded

## Required Fix

`docs/audits/round-203.md` line 37 says six passes and line 74 the ledger's row count for round 203 (nine before review 47's
own row, ten with it), the figures above.

## Out of Scope

A guard over every round document's count; the other rounds' sentences, which match or are absent.

## Acceptance Test

The three commands above print `10`, `6`, `9` (the Agents table has no row for review 47), and `round-203.md` says `ten rows
for round 203` and `six passes`.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): ran the row's greps.

```text
round-203.md:50  The breaker ran four passes
round-203.md:95  seven rows for round 203
agent-runs.md: 10 rows for round 203, 6 breaker
```
