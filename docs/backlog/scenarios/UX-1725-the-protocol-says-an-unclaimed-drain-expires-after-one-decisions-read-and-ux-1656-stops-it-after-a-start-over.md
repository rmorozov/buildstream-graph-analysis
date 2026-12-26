# UX-1725: `jobserver-protocol.md`'s `claimed` row says unclaimed tokens become a gone holder's `leaked` after one more decisions read with none live, and `UX-1656` expires nothing once the decisions file started over

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 45, 2026-12-05 | **Serves:** a reader of a build whose decisions file was truncated, wondering why a drain never refunds | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

A later row's change that the sentence under an earlier row does not restate. `UX-1656` made the expiry
conditional on the decisions cursor never having started over, so a live sandbox's lost row cannot be mistaken for a
gone holder; the row still states the unconditional rule, and `UX-1661` (open) covers the shim-files paragraph's
reset rule, not this clause.

```text
$ sed -n 150p docs/design/jobserver-protocol.md | grep -o "unclaimed after one more[^|]*"
unclaimed after one more decisions read with none live, they are a gone holder's `leaked`
$ sed -n 495,500p tools/jobserver/broker.py
    def _expire_unclaimed(self) -> None:
        """Unclaimed `_CLAIM_READS` reads after their drain, with no sandbox of the element live: a holder's, gone.
        UX-1656: once the decisions file started over, a live sandbox's row may be lost - nothing expires before stop."""
        if self._decisions_at.restarts:
            return
$ grep -n "1656\|expire" docs/design/jobserver-protocol.md docs/backlog/scenarios/UX-1661-*.md | wc -l
0
```

After a start-over the drained tokens stay `claimed`-pending until stop; the page promises a refund one read later.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:150`
guards: none
gap: none — `_expire_unclaimed` answers it in the code; the page is the gap
track: judgement

## Required Fix

The `claimed` row's expiry clause says it holds only while the decisions file has not started over
(`_decisions_at.restarts` is 0) and that after a start-over nothing expires before stop, derived from `_expire_unclaimed`.

## Out of Scope

`UX-1661`'s shim-files reset paragraph; the broker's behaviour at stop, which `UX-1656`'s task file measured.

## Acceptance Test

A guard reads `_expire_unclaimed`'s early return and requires the `claimed` row to name the start-over condition.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): read the claimed row and Broker._expire_unclaimed.

```text
protocol:205 ... unclaimed after one more decisions read with none live, they are a gone holder's `leaked`, less ... (UX-2083)
broker.py:778  if self._decisions_at.restarts:
broker.py:779      return
```
