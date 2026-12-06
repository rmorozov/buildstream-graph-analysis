# UX-1812: recc beside the jobserver has no reading, so the claim that freed cores are lent elsewhere is unmeasured

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1808`, `UX-1970` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a quiet multi-core host with recc and buildbox-casd

**Guard:** none — a reading row; its numbers are recorded with host and repeats

## Motivation

recc removes compile work and `--jobserver auto` redistributes what is left, so a warm recc should free cores that other elements borrow. recc runs as a child of make and compiles under make's token on a miss; a hit holds the token for a `-M` preprocess. The claim is an argument until three arms are read on one quiet host: recc off, recc cache-only cold, recc cache-only warm, each under `auto`.

## Decomposition

Surfaces: `examples/11-serial-giant/check_jobserver_width.py`'s arms; an example project with a compile-bound element and a parallel neighbour; `UX-1808`'s per-element table. Input classes: off, cold, warm.

## Required Fix

A three-arm reading on one host with the cores busy, the per-element peak width, the token ledger's idle and starved shares, and `UX-1808`'s hit rate per arm.

## Out of Scope

Remote execution, and `RECC_USE_JOBSERVER`, which reads only `fifo:` auth while `auto` relays an fd pair.

## Acceptance Test

The reader refuses a cold arm with hits, a warm arm without, a recc arm with no block, a `js` arm with one, and a
mislabelled mode. The claim - `both-warm`'s neighbour peak above `js`'s by more than the repeat spread, or a lower
tokens-idle share, with `recc-warm` as the no-lending control - is the CodSpeed x86 thread's Outcome (Run A, 8
cores); this lane delivers the arms, the reader and a container rehearsal. The peak and the core count are the
signal, never the wall.


## Decision

A `recc` leg in `examples/11-serial-giant/graviton_arms.sh` that switches `PROJ` to examples/19, like the existing
legs, five builds per repeat: `js` (recc off, `--jobserver auto`), `recc-cold`/`recc-warm` (recc on, jobserver
off), `both-cold`/`both-warm` (recc on, auto). Each recc arm starts from an empty cache; its warm pass sets
`KEEP=1`, which skips `build()`'s `rm -rf ~/.cache/buildstream`, and runs `bst artifact delete giant.bst
neighbour.bst` first. `codspeed-probe.yml` gains `recc` as an arms choice (crosses #377's `runner` input; the
steward sequences). Reader `tools/recc_arms.py`: per arm the per-element peak width and work count, the hit rate and
the ledger's idle and starved shares (`plane2.jobserver_reductions`). Rejected: extending `jobserver_arms.py` (its
claim is an off/auto pair).
Files: examples/11-serial-giant/graviton_arms.sh
    .github/workflows/codspeed-probe.yml
    tools/recc_arms.py
    tests/unit/test_the_recc_arms_are_one_reading.py
Proof: container rehearsal `graviton_arms.sh recc` at `giant_lines 1800`, 1 repeat, the reader's table pasted.
Mutations: drop the cold-hits refusal (contaminated-cold test reds); ignore `KEEP` (the rehearsal's warm arm is
refused); swap the `js` and `recc-*` labels (mode check reds).
Size: 300
Invariant: none
Inputs: js; recc cold and warm; both cold and warm; a contaminated cold; a mislabelled mode.
Class: product.
