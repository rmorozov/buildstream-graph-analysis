# UX-2553: fourteen readers end at "no data" in the stranger's guard

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-2550 | **Found by:** round 242's guard audit | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shipped_program_keeps_to_its_own_directory.py`

## Motivation

`UX-2550` runs every shipped program, and 14 of the 37 that build nothing end at a verdict such as "no contrast" or "no
START carried jsauth=": the fixture they are handed holds nothing for them. A write placed after `check_pool_escapes.py`'s
early exit stays green (measured by the audit). They are readers, so the risk is small; the claim is wider than the read.

## Decomposition

surfaces: `tests/unit/test_a_shipped_program_keeps_to_its_own_directory.py`, `tests/fixtures/`
input classes: a jobserver pair, a gated and an ungated arm, a recc log, a leak ledger, a kept pilot bundle
guards: each of the 14 reaches the last line of its `main`
gap: a write planted after the early exit, green on main

## Required Fix

Each reader is handed a capture it can judge, made from the fixtures its own guard already uses.

## Out of Scope

The programs in `UNRUN`.

## Acceptance Test

A write to the home planted on the last line of each reader's `main`, red for all 14.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
