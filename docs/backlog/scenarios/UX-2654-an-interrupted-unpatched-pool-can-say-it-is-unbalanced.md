# UX-2654: an interrupted unpatched pool can say it is unbalanced

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 241's breaker, seen beside round 245's on the same file and class (`UX-2414`), 2026-12-22 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Low:** `tools/jobserver/controller.py` · signal

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Required Fix

An interrupted run whose tokens could not all come back reads `balanced: null` with the reason beside it. A run that
ends by itself short of tokens still reads `false`.

## Out of Scope

Counting the tokens a killed client held; the patched pool, whose books already carry the withdrawal.

## Acceptance Test

In the container: an unpatched pool with a token held when the signal lands reads null, the same pool ending by itself
reads false, and a mutation that drops the interrupt's case reddens the first.
