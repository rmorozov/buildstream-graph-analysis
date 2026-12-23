# UX-2654: an interrupted unpatched pool can say it is unbalanced

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 241's breaker, seen beside round 245's on the same file and class (`UX-2414`), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Low:** `tools/jobserver/controller.py` · signal

**Guard:** `tests/unit/test_an_interrupted_pool_accuses_nobody.py`

## Motivation

A capture under `--jobserver` without the patch, ended by a signal, can write `balanced: false` where the pool could not
be counted. Null is the value for a count nobody took; `false` accuses the build of losing tokens. Round 241's breaker
reproduced it (`make.py TREE 7`), on the base as well.

Round 245's line under the same path and class (one stopped waiter vetoes the refund) is a different defect, in the
admission design that `UX-2211` retires.

## Decomposition

surfaces: the closing count in `tools/jobserver/controller.py`
inputs: a build that ends by itself, one a signal ends with tokens held, one a signal ends with none held
gap: an interrupt's outstanding tokens read as an imbalance

## Decision

```text
Route:     The tracer tells the pool's stop that a signal ended the build: bga was interrupted, or bst itself ended on a
           signal. A final row short of tokens then, with no surplus, no debt and nothing lent, reads `balanced: null`, a
           reason, and `unseen`, the count. Without the patch only: a patched run's latches already say it (`UX-2236`).
           A plan's broker writes the verdict there, so it reads the same flag.
Rejected:  asking the signal owner at the final row: a signal that comes after the build ended would excuse it. A null on
           every interrupted run: one whose tokens all came home is balanced, and says so.
Files:     tools/jobserver/_io.py tools/jobserver/controller.py tools/jobserver/broker.py tools/jobserver/lifecycle.py
           tools/bst_native_build_tracer.py docs/guides/jobserver.md docs/design/jobserver-protocol.md
           tests/unit/test_an_interrupted_pool_accuses_nobody.py
Guard:     that file
Mutation:  the interrupt not passed; one after the build ended passed; a surplus excused; a build that ended by itself excused; the patched rule replaced
Class:     product (R1, R4)
Invariant: `balanced: false` only where every client could have given back what it held; the excuse names its count.
           Walk: none, the flag is one read at stop.
Proof:     1. "Did a signal end the build?" the tracer's own state at the wait: it raised out of it, or bst's status is a
           signal's. 2. "Are tokens short?" the final row's own counts.
Residual:  `bst` killed under a wrapper, whose own status (247) says no signal; a `bst` that catches TERM and exits by itself.
Modes:     auto and n without the patch, with a plan or not. Patched, fixed: untouched.
Question:  none
Model:     sonnet high
```

## Attacks

Round 261. Medium: SIGINT after `bst` exited 0 with a token out, while bga waited for `bst show`, read null
(`tr.py lateint`): the interrupt counts only while the build has no status. Medium, on main too: the residual above.

## Required Fix

An interrupted run whose tokens could not all come back reads `balanced: null` with the reason beside it. A run that
ends by itself short of tokens still reads `false`.

## Out of Scope

Counting the tokens a killed client held; the patched pool, whose books already carry the withdrawal.

## Acceptance Test

In the container: an unpatched pool with a token held when the signal lands reads null, the same pool ending by itself
reads false, and a mutation that drops the interrupt's case reddens the first.

## Outcome (round 261, 2026-12-23) — 🟢 Done

**Premise:** held, on a stand-in build; no real `bst` in this container.

### The gap and the close, measured

```text
one token out, no plan and under one              main      here
bga interrupted; bst killed                       false     null, unseen 1
bst ends by itself, 0 or 1                        false     false
bst ends, then SIGINT in bga's last wait          false     false
bga stops bst itself, its log's disk full         false     null, unseen 1
interrupted, nothing out                          true      true
interrupted, three too many came back             false     false
```

### Mutations verified red and reverted (7)

The interrupt not passed; one after the build ended passed; a killed `bst` not passed; a build's own end excused; a surplus
excused; the patched run's rule replaced; the plan's row left out.

### Deviation from the Required Fix

`docs/guides/jobserver.md` never states the verdict, so only the protocol page changed. Not covered, as on main: a `bst` killed under a wrapper, and one that catches the signal and exits by itself.
