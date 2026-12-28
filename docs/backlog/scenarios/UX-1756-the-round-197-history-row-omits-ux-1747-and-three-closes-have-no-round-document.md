# UX-1756: `directions-history.md`'s round-197 row closes two rows where `round-197.md` closes three, and `UX-1667`, `UX-1689`, `UX-1746` are in no round document

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader of the round history looking for where a row closed | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

```text
$ grep -n "^closed" docs/audits/round-197.md
8:closed        UX-1613 UX-1620 UX-1747 (three rows)
$ grep -c "UX-1747" docs/audits/directions-history.md
0
$ grep -l "UX-1667\|UX-1689\|UX-1746" docs/audits/round-*.md
$
```

Review 45 left the same shape for `UX-1651`, `UX-1652`, `UX-1654`, `UX-1664` and `UX-1670`.

## Decomposition

surfaces: `docs/audits/directions-history.md`, the round documents
guards: none
gap: no guard reads a round's `closed` line against the history row
track: bounded

## Required Fix

`UX-1747` named in the round-197 history row; the three rows given a `closed` line in the round that merged them, found
with `git log -S`.

## Out of Scope

Review 45's five rows with no round record.

## Acceptance Test

For 1667, 1689, 1746 and 1747, `grep -l` over `docs/audits/round-*.md` and `directions-history.md` names a file for each.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): grep of round documents and directions-history.md.

```text
round-197.md closed line: ... UX-1747 ... (twelve rows)
grep -c UX-1747 directions-history.md -> 0
UX-1667, UX-1689, UX-1746: no file in docs/audits/round-*.md or the history
```
