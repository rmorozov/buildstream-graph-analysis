# UX-3778: four shipped answers and switches are in no guide

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R1, R4 | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `guides` · message

**Guard:** none — open, no guard named yet

## Motivation

The wrapper contract, the closed stdio lift, the sentence about a replayed failure and `bga jobserver doctor` shipped without a line in a guide, so a reader who meets one of them has nowhere to look. `bga jobserver doctor` also calls a pipe pair a FIFO.

The lines that wait with it: `dev_lows.py --group guides message`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-1595`](UX-1595-the-wrapper-contract-has-no-entry-for-the-make-wrapper-its-relay-or-the-as-mode.md) the wrapper contract names one entry point, and the shipped `make` wrapper, its relay and `bga-token as` are in it nowhere. *Still so by the text or the code: shipped wrapper entry points absent from the wrapper contract.*
- [`UX-2001`](UX-2001-jobserver-doctor-calls-a-pipe-pair-a-fifo-and-the-jobserver-guide-does-not-name-it.md) `bga jobserver doctor` calls a pipe pair a FIFO, and the jobserver guide does not name it. *Seen again: doctor labels any trusted auth a FIFO.*
- [`UX-2490`](UX-2490-no-guide-or-design-page-names-the-closed-stdio-lift-or-bga-token-as-hold.md) no guide or design page names the closed-stdio lift or `bga-token as --hold`. *Filed after 2026-12-13, not run again.*
- [`UX-2491`](UX-2491-no-guide-names-a-replayed-failures-lead-sentence-or-build-outcome-replayed-failures.md) no guide names a replayed failure's lead sentence or `build_outcome.replayed_failures`. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `docs/guides/wrapper-contract.md`, `docs/guides/jobserver.md`, `docs/guides/cli.md`, the doctor's verdict
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

Each has its line in the guide of the command that prints it, and the doctor names the pool's real kind.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

A guard reads the wrapper's entry points, the doctor and the replayed sentence against the guides. Mutation: one entry point taken out of the page.
