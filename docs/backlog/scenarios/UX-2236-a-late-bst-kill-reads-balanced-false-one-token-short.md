# UX-2236: a late bst kill reads balanced false, one token short

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** bst-examples killed-bst step on PR #429 (483482024), round 224 follow-up, 2026-12-19; lane L's positive control (round 230), 8 of 8 landed mid-build kills of the patched bst on the lab's mixed topology | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The UX-2220 kill step (13-mixed-graph, `--builders 4`, kill -9 of the patched bst) read `balanced:false` once, when
the kill landed late, and read true in both green runs beside it. Red, job 155695623550, 3 buildbox-run at the kill:

    {"ceiling":4,"pool":2,"vault":1,"lent":0,"debt":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":1,"drain_back":0},"surplus":0,"balanced":false,"vault_empty_s":20.252,"sampled_s":20.878}

Green, jobs 155687071080 (#428) and 155676579741 (main e8c07b4ed), 4 and 5 buildbox-run at the kill:

    {"ceiling":4,"pool":3,"vault":3,"lent":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":3,"drain_back":0},"balanced":true,"vault_empty_s":5.213,"sampled_s":6.128}
    {"ceiling":4,"pool":3,"vault":3,"lent":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":3,"drain_back":0},"balanced":true,"vault_empty_s":6.31,"sampled_s":7.712}

In the red run the books are one byte off: a token the controller counted back that never reached the vault, with no
holder and nothing outstanding. #428 carries the same hook.c and reads true, and #429's token.c delta acts only when
`child_flags` fails with a live sub-pool. That leaves a keeper/audit race at the late phase. Whatever the cause, the
UX-2220 design says an unresolved loss reads `balanced null`, never `false`.

Round 230's positive control re-planted the kill in the scenario lab (`tools.vcpu.lab --kill 4,8,14 --arms patched`,
mixed topology 8baf86f4d8d2, N 13 and 32, seeds 1 and 2). Every kill that landed mid-build read false with the whole
pool gone, 8 of 8; the ninth kill was refused at mark (host not quiet) and two at k14 landed after the build ended:

    {"ceiling":13,"pool":12,"vault":0,"lent":0,"debt":0,"holders":0,"outstanding":0,"refills":{"sandbox_exit":0,
     "wrapper_audit":0,"drain_back":0},"surplus":0,"balanced":false,"unknown":null}

N 13 read vault 0 of pool 12 (6 of 6), N 32 vault 0 or 1 of pool 30-31 (2 of 2). The generated recipes are plain make
reading `MAKEFLAGS` (UX-2334): make takes tokens straight off the pool's fifo and writes no ledger row, so when its
sandbox dies the controller holds no holder and no refill for them, and asserts false on a loss it never saw.

## Decomposition

surfaces: `tools/jobserver/keeper.py` D timing, `tools/jobserver/controller.py` latch and final row, the wrapper audit
input classes: a kill while a plain make holds pool tokens (no ledger rows), a kill after a long vault-empty phase, a sandbox exiting while the audit refunds its wrapper
guards: a stand-in bst killed while a wrapper's refund races the D read; the final row is true or null, never false

## Required Fix

Find which refund the audit counted without the token reaching the vault, and either close the race or make the
final row read `null` when the count and the vault disagree after D.

## Out of Scope

The make relay's intermittent books test (UX-2235, UX-2310).

## Acceptance Test

The killed-bst step at a late kill (sampled past 20 s) 20 times in CI: no `balanced:false`. A container cell that forces
the race reads true or null (container). The lab's mixed-topology kill (`--arms patched --kill 4,8` at N 13) reads true or
null on every landed kill.
