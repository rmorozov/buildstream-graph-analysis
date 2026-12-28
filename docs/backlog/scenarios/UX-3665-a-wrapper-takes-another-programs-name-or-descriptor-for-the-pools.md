# UX-3665: a wrapper takes another program's name or descriptor for the pool's

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25; its class first in round 258 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1844; the guard is that row's

## Motivation

Two sightings of one class, neither from a real build. Below `make -j1` whose pool is a pair, a recipe closes both descriptors, opens them again on a
FIFO of its own, then runs `make -j4`: the join finds a FIFO there and reads its bytes as tokens (`data` comes back as `atad`). A FIFO is told from
a file, but not one FIFO from another. Round 258's line: an abandoned FIFO in an earlier auth word is taken as the live pool; the make runs one job at a time · `--jobserver-auth=fifo:/tmp/GMfifo1 --jobserver-auth=3,4`.

## Decomposition

surfaces: `_common.sh` `bga_trusted`
inputs: a pair closed, reopened on a file, on another FIFO, on the pool again
gap: the pool is known by its number, not by its inode
track: judgement — whether to carry the FIFO's inode beside its name

## Required Fix

A descriptor or a name is the pool's only while it is the same object the capture made.

## Out of Scope

A program that means to write into the pool.

## Acceptance Test

The command above: the FIFO's bytes stay, and the make runs at a width of its own.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
