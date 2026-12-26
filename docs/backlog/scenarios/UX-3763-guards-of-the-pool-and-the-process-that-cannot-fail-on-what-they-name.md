# UX-3763: guards of the pool and the process that cannot fail on what they name

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** a session that trusts a green guard | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · ours, `process` · ours

**Guard:** none — open, no guard named yet

## Motivation

Thirteen rows say that a guard, a mirror or a harness reads less than its name says. No user meets any of them: the signal cases do not happen under the one signal owner a capture has (`UX-1931`), and the rest is about our tests.

The lines that wait with it: `dev_lows.py --group pool ours`, `dev_lows.py --group process ours`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1686`](UX-1686-the-capacity-hint-test-builds-its-pool-by-hand.md) the capacity-hint test builds its pool by hand, so it can drift from the cli's. *Seen again: test hand-builds the pool dict the product constructs.*
- [`UX-1760`](UX-1760-the-claims-register-does-not-see-a-two-part-version.md) the claims register does not see a two-part version, and two behaviour claims in `tools/` use one. *Still so by the text or the code: claims pattern requires a three-part version.*
- [`UX-1795`](UX-1795-codex-reviews-lists-four-of-the-merge-hooks-printing-commands-and-three-of-its-seven-executors.md) `codex-reviews.md` lists four of the merge hook's printing commands and three of its seven executors, by hand. *Still so by the text or the code: guide hand-copies the merge hook's command sets.*
- [`UX-1829`](UX-1829-a-held-signal-at-a-refunds-exit-drops-its-ledger-row.md) a held signal re-raised at a refund's exit drops its ledger row. *Seen again: signal lands between a token move and its booking.*
- [`UX-1837`](UX-1837-an-abandoned-teardown-guard-resends-a-stale-signal-from-gc.md) an abandoned teardown guard re-sends a stale signal from a collection on any thread. *Seen again: teardown guard finalizer restores and re-sends off-thread.*
- [`UX-1882`](UX-1882-the-harness-s-after-write-interrupt-and-its-open-site-requests-fault-have-no-guard-that-reds-when-removed.md) the harness's after-write interrupt and its open-site requests fault have no guard that reds when removed. *Seen again: harness placements share one landed key or none.*
- [`UX-1883`](UX-1883-the-harness-lands-a-before-write-interrupt-inside-send-home-where-production-defers-the-signal-past-the-booking.md) the harness lands a before-write interrupt inside `_send_home`, where production defers the signal past the booking. *Still so by the text or the code: harness interrupts inside a region production defers.*
- [`UX-1934`](UX-1934-the-frozen-escape-classifier-reads-a-wide-make-as-no-escape.md) the frozen escape classifier reads a seven-digit make width as no escape, and no twin fixture notices. *Seen again: frozen test mirror lacks the live reader's clamp and mod-2^32.*
- [`UX-2052`](UX-2052-five-guard-gaps-from-round-213-a-pid-guard-with-no-cell-a-silent-701-fallback-a-stall-cell-a-timing-sensitive.md) five guard gaps from round 213: a pid guard with no cell, a silent 701 fallback, a stall cell, a timing-sensitive chain walk, a wording-only check. *Seen again: guards with no reddening mutation.*
- [`UX-2082`](UX-2082-the-harnesss-zombie-oracle-is-keyed-by-pid.md) the harness's zombie oracle is keyed by pid. *Seen again: harness zombie oracle compares pids, not identities.*
- [`UX-2086`](UX-2086-an-interrupt-between-the-audits-refund-and-its-booking-refunds-twice.md) an interrupt between the audit's refund and its booking refunds twice. *Seen again: signal lands between a token move and its booking.*
- [`UX-2191`](UX-2191-the-captures-held-invocations-reach-the-report-under-a-guard.md) the capture's held invocations reach the report under a guard. *Filed after 2026-12-13, not run again.*
- [`UX-2553`](UX-2553-fourteen-readers-end-at-no-data-in-the-strangers-guard.md) fourteen readers end at "no data" in the stranger's guard. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tests/jobserver_harness.py`, the pool's guards, `tests/unit/`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

For each joined row: the guard reads what it names and a mutation reddens it, or the guard goes. The signal cases run under the capture's owner, or their code goes with them.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

Each joined row's own mutation reddens its guard, or the code that it watched is deleted.
