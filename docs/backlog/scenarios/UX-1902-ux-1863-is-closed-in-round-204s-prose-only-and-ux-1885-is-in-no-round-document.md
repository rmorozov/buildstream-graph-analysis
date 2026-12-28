# UX-1902: `UX-1863` is closed in `round-204.md`'s prose and not its `closed` line or the history row, and `UX-1885`, closed by the steward on #395, is in no round document

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 47, 2026-12-06; review 49, 2026-12-11 (`UX-1954`, `UX-1977`..`UX-1979`, `UX-1983`..`UX-1986` named in a round body and on no `closed` line; `UX-1989`..`UX-1992`, `UX-2005` in no round document); review 50, 2026-12-12 (`UX-2053` named in `round-213.md`'s prose and on no `closed` line); review 51, 2026-12-15 (`UX-2054` named in `round-219.md`'s prose and on no `closed` line); review 53, 2026-12-19 (`UX-2225`, closed in its Outcome as round 224, and `UX-2235`, closed as superseded by `UX-2310`, each on no round's `closed` line; both added, with their history rows); review 55, 2026-12-22 (`UX-2435`, `UX-2651`, `UX-2652` and `UX-2653`, closed by the steward, in no round document) | **Serves:** a reader of the round history looking for where a row closed | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

```text
$ grep -n "^closed" docs/audits/round-204.md
8:closed        UX-1658
$ grep -n "UX-1863" docs/audits/round-204.md | cut -c1-120
43:The steward's breaker on the stacked head (`fb13c96b`) reproduced 3: `UX-1863` (a reaper's status made a hook-only
$ grep -c "UX-1863" docs/audits/directions-history.md
0
$ grep -l "UX-1885" docs/audits/round-*.md; grep -c "UX-1885" docs/audits/directions-history.md
0
```

Line 43 goes on to say `UX-1863` is "closed here"; its row is in `closed/0012.md` (`7cbca04a`). `UX-1885` was filed and closed
on #395 (`5de35adc`, `f78c70b5`, `5ece3b1a`; its Outcome says "round 205 follow-up") and no round document or history row
names it. Of the 31 closes since review 46 these are the two that no round document's `closed` block (the first 14
lines of `round-192.md`..`round-205.md`) carries; the other 29 are on one.

## Decomposition

surfaces: `docs/audits/round-204.md`, `docs/audits/directions-history.md` (rows 204 and 205), `docs/audits/round-205.md`
guards: none
gap: no guard reads a round's `closed` line against the rows whose Outcome names that round
track: bounded

## Required Fix

`UX-1863` on round 204's `closed` line and in its history row; `UX-1885` on the `closed` line of the round whose
document the steward's follow-up belongs to (found with `git log -S`), and in that round's history row.

## Out of Scope

`UX-1756`'s rows (round 197) and review 45's five rows with no round record.

## Acceptance Test

`grep -l "UX-1863\|UX-1885" docs/audits/round-*.md docs/audits/directions-history.md` names a file for each, and
`grep -n "^closed" docs/audits/round-204.md` carries `UX-1863`.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): checked every listed id against round `closed` blocks and the history.

```text
UX-1863: only round-204.md prose (closed block 0, history 0)
UX-1885: no file at all
closed-block 0: 1978 1984 1985 1989-1992 2005 2053 2054 2435
now fixed: 1954 1977 1979 1983 1986 2225 2235 2651-2653 (closed line)
```
