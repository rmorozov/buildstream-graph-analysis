# UX-2059: a stale auth naming a caller's pipe passes the trust rule, and its bytes become tokens

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-1856 | **Found by:** round 213 breaker review-fix pass 2026-12-12 (break-2054 t15, pipe34) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the guard is a stale-auth cell in tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py with BGA_TOKEN set

## Motivation

The trust rule (jsgate.c `reopen()`, token.c `token_check`) accepts a named fd pair when both are one FIFO inode. A
pipe is one: a stale `--jobserver-auth=5,5` naming the write end of a caller's log pipe passes. With BGA_TOKEN set
the relay takes that pipe as its vault. Breaker t15 (six 0.2 s jobs, `make -s -j2`, `echo logged-$@ >&5`, a slow
reader) on upstream 4.3 and 4.2.1, 2 of 2 runs: the log reads `-t0 ... logged-t5 deggol` - six bytes taken as tokens
and written back reversed - and the six jobs end in 0.05 s against 0.41 s ungated: six slots minted under `-j2`.
Main 3098c5c0c is byte-for-byte the same, so it predates round 213. `bga-token check` on that fd prints
`verdict trusted` on both. This breaks J1 and lose-not-mint for a caller's own descriptors.

UX-2054's mark check added `R == W` implies `O_RDWR`, which closes the single-fd pipe case for the mark but not
`3,4` naming two write ends of one pipe (`3>&1 4>&1 | cat`): EBADF on 4.2.1/4.3 under a width, rc 0 ungated.

## Decomposition

surfaces: jsgate.c `reopen()` and the UX-2054 mark check; token.c `token_check`
input classes: R == W and R != W; FIFO opened O_RDWR, pipe write end, pipe pair, two write ends of one pipe; BGA_TOKEN set or not; make 4.2.1, 4.3, 4.4.1
guards: t15 and pipe34 as cells; `bga-token check` verdict on each class
track: judgement - one rule in three places, so the mark, the vault and the check cannot disagree

## Required Fix

One trust rule, shared: R readable and W writable by access mode; R == W only when O_RDWR. A caller's pipe is never
read as a pool.

## Out of Scope

- A stale `5,5` naming a caller's FIFO opened O_RDWR (`5<>logfifo`) cannot be told from a real vault; declined as a
  residual, named in UX-2054's Out of Scope.

## Acceptance Test

With BGA_TOKEN set, t15 leaves the log intact and the six jobs take at least two slots' time; pipe34 ends rc 0 under a
width; `bga-token check` says untrusted for a write-only pipe. Restoring the inode-only rule reddens each cell.
