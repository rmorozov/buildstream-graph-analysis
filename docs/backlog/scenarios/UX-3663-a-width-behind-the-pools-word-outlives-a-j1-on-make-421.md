# UX-3663: on make 4.2.1 a width behind the pool's word outlives `make MAKEFLAGS=-j1`

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25; its class first in round 302 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

Two sightings of one class. make 4.2.1 ignores a `MAKEFLAGS=-j1` on argv and takes the last width of its environment. The wrapper reads the argv as
`-j1` and drops the pool's word, so with a width behind that word the make runs it past the pool: `MAKEFLAGS="--jobserver-auth=fifo:V -j8"
make MAKEFLAGS=-j1`, 12 jobs: 8 at once, as with no capture; before `UX-1849` it stopped with rc 2. make itself writes the width first, so this needs a
MAKEFLAGS set by hand. In round 302, a ninja element in a sandbox with no `grep` lost its "never read" candidates under `--trace-opens`.

## Decomposition

surfaces: `_common.sh` `bga_drop_auth`; the ninja wrapper's probe of `ninja --help`
inputs: the auth first and last, a pair and a FIFO, make 4.2.1; a sandbox with no `grep`
gap: a mode nobody runs is read as the common one
track: mechanical

## Required Fix

A make read as `-j1` runs one job wherever the width stands, and the ninja probe asks for no `grep`.

## Out of Scope

A make with no wrapper in front of it.

## Acceptance Test

The command above on 4.2.1: peak 1. The probe with an empty PATH but for ninja: the same candidates.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
