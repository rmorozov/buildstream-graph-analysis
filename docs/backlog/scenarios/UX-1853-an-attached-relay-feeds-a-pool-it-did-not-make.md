# UX-1853: an attached relay feeds a pool it did not make

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

A make that mints its own pool (a forced `-jN` from argv, an expanded `MAKEFLAGS`, `--eval`, a Makefile `+=` or
`$(J)`) seeds it with N-1 `+` bytes and runs past the pool's ceiling: 8 at once under a pool of 4 on 4.2.1, 4.3 and
4.4.1 (design §1, `proto/run.sh`). The gate (`UX-1854`) drops the seed and needs a relay that feeds make's pool from
ours: `relay_step` today runs only on a pool it created.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`relay`), `docs/design/jobserver-protocol.md`
guards: a FIFO pool of 4, a test-made pipe, a reader taking tokens; stop, ctl EOF, SIGKILL of the ctl writer
gap: `relay_step` feeds only a pipe it made
track: judgement (opus, systems) - the design's CLI and stop protocol

## Required Fix

`bga-token relay --attach (R,W|fifo:PATH) --ctl FD [--done FD]` runs `relay_step` on a pool it was given. Its width
is 1 + the ctl bytes read. A stop byte reads the pool back, returns the parent tokens with rows, writes width-1 bytes
into the pool and closes. ctl EOF returns the tokens without the refill. Protocol: an `attach` relay in the actor
table, Version 6.

## Out of Scope

The gate itself (`UX-1854`); which rows a copy pool writes (`UX-1855`).

## Acceptance Test

`tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py`, under a FIFO pool of 4, a test-made pipe and a
reader taking tokens: the reader never holds more than 3 copies; after stop the pipe holds exactly width-1 bytes and
the vault equals the seed; after SIGKILL of the ctl writer the vault equals the seed. Mutations: skip the refill (the
pipe is short: red); give tokens back without `release` rows (books open: red).
