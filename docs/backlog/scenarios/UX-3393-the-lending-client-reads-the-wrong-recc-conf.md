# UX-3393: the lending client reads a recc.conf that recc does not

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** `UX-3180`'s second attack, 2026-12-25 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`recc_has` in `tools/jobserver/client/token.c` looks for `<prefix>/etc/recc/recc.conf`. recc reads `<prefix>/../etc/recc/recc.conf`, which is `/etc/recc` for
a recc under `/usr`. So a `cache_only`, `runner_command` or `verify` set there is missed, and a compile that runs here lends its token: one job
past the pool's width for as long as it compiles. Traced in recc's source and seen with another setting in `UX-3180`'s attack 8.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`recc_has`)
inputs: each place recc reads, in its order; a recc in `/usr/bin`, in a prefix of its own, behind a symlink; no file
gap: the place was guessed, not read from recc's own `--help` or source
track: bounded

## Required Fix

The client reads the places the pinned recc reads, in that order.

## Out of Scope

A prefix compiled into another build of recc, which cannot be seen from outside: said in the guide.

## Acceptance Test

With `cache_only=1` in `/etc/recc/recc.conf` and recc in `/usr/bin` a compile lends nothing. The old path reddens it.
