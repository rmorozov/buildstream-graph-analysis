# UX-2286: the scenario lab runs one small topology in CI on a host with real bst

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2275, UX-2276, UX-2277, UX-2333 | **Found by:** Ruslan, 2026-12-18 (the scenario lab thread: the overview's recommendation, then "let's go recommended") | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The lab rows UX-2271..2277 are guarded on this container, which has no bst, bwrap or built hook, so every guard drives the lab with fake capture commands. The lab's real path (the patched bst, the jobserver arms, the hook-off arm, acct(2) under bwrap's pid namespace) runs nowhere. The bst-examples job already has real bst and a built hook.

Round 230 landed the step (`tools/vcpu/smoke.py`, `bst-examples`): locally it ran in 27 s, both `off` runs passed and
both `auto` runs were refused (drift 1 run, lateness 1 run), so its notice judged no pool run. The row stays open
until a runner mutation reds it, which needs UX-2333's measured bounds so the pool arm is judged at all.

## Decomposition

surfaces: .github/workflows/ci.yml (one step in the bst job), tools/vcpu/lab.py (read only)
guards: none yet; the architect names them
gap: no run of the lab against real bst anywhere
track: an architect shapes it after UX-2275..2277 land

## Required Fix

One step in the bst job runs the lab on the smallest generated topology at two N and the off and auto arms, and prints the checker verdicts C1-C6 and the cost table's tool rows as a `::notice::` under `always()`. A checker failure reds the step; nothing in the step reads a wall time.

## Out of Scope

Speed claims (UX-2270's re-scope); bigger topologies; hosts other than the CI runner.

## Acceptance Test

The step reds when a checker's mutation from UX-2276 is applied on the runner, and its notice names the cost table's `unattributed` count, so element roots lost to bwrap's pid namespace show as a number.
