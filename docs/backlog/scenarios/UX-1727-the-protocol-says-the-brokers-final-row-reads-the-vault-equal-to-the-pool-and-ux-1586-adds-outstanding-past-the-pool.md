# UX-1727: `jobserver-protocol.md` says the broker's `final` row reads `vault == pool` with nothing lent, owed or minted, and `UX-1586` adds that `vault + outstanding` past the pool is never balanced

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 45, 2026-12-05 | **Serves:** a reader checking a broker's `balanced: true` against the page's check | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

A later row's change that the sentence under an earlier row does not restate. `UX-1586` (review fix) made a
paid hold that the audit books outstanding unbalance the broker's row; the page's check names four conditions, the code five.

```text
$ sed -n 277,279p docs/design/jobserver-protocol.md
The `final` row is the check. The controller's reads
`vault + outstanding == pool` and no `surplus`; the broker's, written last,
reads `vault == pool` with nothing `lent`, no `debt` and no `surplus`. A
$ sed -n 642p tools/jobserver/broker.py
        over = isinstance(pool, int) and not isinstance(pool, bool) and (vault or 0) + outstanding > pool
$ sed -n 653,655p tools/jobserver/broker.py
            "balanced": None
            if pool is None or cut or erased
            else vault == pool and not lent and not debt and not surplus and not over,
```

With `vault == pool` the fifth term is `outstanding == 0`: a broker row with every token home and a hold the exit refund
paid, still open in the books, reads `false` where the page's four conditions read `true`.

## Decomposition

surfaces: `docs/design/jobserver-protocol.md:277-279`
guards: none
gap: none — `broker.py:642-655` answers it; the page is the gap
track: judgement

## Required Fix

The broker's check reads `vault == pool` with nothing `lent`, no `debt`, no `surplus` and `vault + outstanding` not
past `pool` (`UX-1586`), derived from `broker.py`'s `balanced` expression.

## Out of Scope

The `UX-1721` hold close, which is open and changes what `outstanding` counts, not this sentence.

## Acceptance Test

A guard reads the conjuncts of `broker.py`'s `balanced` expression and requires the sentence to name each.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): read the check sentence and broker.py's balanced expression.

```text
protocol:356-358  ... the broker's, written last, reads `vault == pool` with nothing `lent`, no `debt` and no `surplus`.
broker.py:968  over = ... (vault or 0) + outstanding > pool
broker.py:981  else vault == pool and not lent and not debt and not surplus and not over,
```
