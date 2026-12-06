# UX-1857: the minted pool's books hold under every fault (the seeded walk)

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — (black box; falsified on `proto/` first) | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

The gate (`UX-1853`, `UX-1854`) adds a holder, a seed swallow and a stop handshake to every make that mints. Its
invariants (design §4: J1 pool, J2 conservation, J3 meaning, J4 liveness) hold only if they hold under the faults the
jobserver's walk already injects, and the prototype's swallow rule ("until the feeder has started") is wrong under a
stall.

## Decomposition

surfaces: `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py` (the walk)
guards: a make that mints (4.3 pipe, 4.4.1 fifo); SIGKILL or a 1.5 s SIGSTOP of make between seed bytes, after the
spawn, mid-feed and inside the stop handshake; SIGKILL of the relay between a parent read and its row, and
mid-refill; `EFBIG` on each ledger append; a remade makefile (make re-execs); a nested mint
gap: no walk exercises a minted pool
track: judgement (opus)

## Required Fix

The walk in `test_the_pool_never_holds_more_than_its_ceiling.py` gains a make that mints, under the faults above, with
the claims below.

## Out of Scope

The gate's code (`UX-1853`, `UX-1854`); this row is its black-box guard.

## Acceptance Test

Per seed: peak <= pool at every step; at quiescence vault + open rows = seed, less one per SIGKILL inside a
one-syscall window; no `INTERNAL` line; no make waits longer than one tick plus its own stall. Mutations: the relay
keeps its tokens on ctl EOF (vault short); swallow only until the relay's first feed (the prototype's rule: red under
SIGSTOP); write the refill into the vault (a mint).
