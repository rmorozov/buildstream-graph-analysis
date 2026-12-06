# UX-1812: recc beside the jobserver has no reading, so the claim that freed cores are lent elsewhere is unmeasured

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1808` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a quiet multi-core host with recc and buildbox-casd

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

The warm arm reads a higher hit rate than the cold one, and the neighbour's peak width above the off arm's by more than the repeat spread, or the ledger's tokens-idle share lower; the arms are recorded with their host and repeats. The peak and the core count are the signal, never the wall.
