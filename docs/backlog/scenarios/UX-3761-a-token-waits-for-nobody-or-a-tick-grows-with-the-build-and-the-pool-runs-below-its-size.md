# UX-3761: a token waits for nobody, or a tick grows with the build, and the pool runs below its size

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 325, joining Lows of one cause by the owner's rule of 2026-12-26 (`UX-3751`) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `pool` · slow, `make-client` · slow

**Guard:** none — open, no guard named yet

## Motivation

Slots stay idle after a holder died, a build was refused its token, a make was interrupted or a relay's clock was restarted; and two readers do more work each tick as the build gets longer. No row says how much of a real build this costs.

The lines that wait with it: `dev_lows.py --group pool slow`, `dev_lows.py --group make-client slow`.

## Joined

Closed into this row in round 325; each file keeps its case and its reading.

- [`UX-2061`](UX-2061-a-sandbox-under-a-ceiling-keeps-every-slot-change-until-it-is-emitted.md) a sandbox under a ceiling keeps every slot change until it is emitted. *Seen again: per-sandbox op log grows with every job.*
- [`UX-2353`](UX-2353-joined-load-re-reads-the-whole-decisions-file-every-tick.md) joined_load re-reads the whole decisions file every tick. *Filed after 2026-12-13, not run again.*
- [`UX-2980`](UX-2980-a-token-left-for-a-build-is-withdrawn-while-bst-is-busy.md) a token left for a build is withdrawn while bst is busy. *Filed after 2026-12-13, not run again.*
- [`UX-2981`](UX-2981-the-waiting-byte-stays-up-after-bst-terminates.md) the waiting byte stays up after bst terminates. *Filed after 2026-12-13, not run again.*
- [`UX-2982`](UX-2982-a-relay-competes-late-when-make-returns-a-copy.md) a relay competes late when make returns a copy in between. *Filed after 2026-12-13, not run again.*
- [`UX-3066`](UX-3066-a-plain-make-a-recipe-interrupts-keeps-its-pool-tokens.md) a plain `make` that a recipe interrupts keeps the pool tokens it held. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `tools/jobserver/controller.py`, `broker.py`, `bst_scheduler.py`, `memory.py`, `tools/native_trace/pool_escapes.py`; the relay in `client/token.c`
inputs: each joined row's case and each line of the group
track: judgement: one cause, so one design first; a case that turns out to have another cause leaves the row

## Required Fix

First the reading: the idle slot seconds of one real capture by cause. Then a bound on how long a token may rest while a client waits, and a tick whose cost does not grow with the rows already read.

## Out of Scope

A case that only a contrived program meets: it ends as dropped with that reason (`dev_lows.py --end`).

## Acceptance Test

The reading is pasted by cause. A token freed by each joined case is taken within the bound; a tick at 100,000 decision rows costs what one at 100 does. A mutation that restores the whole-file read reddens it.
