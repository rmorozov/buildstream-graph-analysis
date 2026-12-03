# UX-1557: the relay prints st_ino as unsigned long, so a 64-bit inode is cut on 32-bit targets

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1543` | **Found by:** the round-184 `UX-1517` breaker fix's `long` sweep of `token.c` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`tools/native_trace/token.c` prints the relay pipe's `st_ino` as `(unsigned long)` (lines 641 and 734 at the
`UX-1517` merge). On i686 and armv7l, prebuilt targets, `unsigned long` is 32 bits, so a 64-bit inode is cut and
the relay's `subpool` `dev:ino` can disagree with the hook's, reading the relay as a pool escape. Read from the
code, not reproduced.

## Decomposition

surfaces: the two `st_ino` prints in `token.c`; the hook's `dev:ino` print
guards: the LONG32 model guard in `tests/unit/test_a_held_off_client_reads_back_its_wait.py`
gap: inode width on 32-bit targets
track: judgement

## Required Fix

Print `dev` and `ino` as 64-bit everywhere they are compared, in `token.c` and `hook.c` alike.

## Out of Scope

Other 32-bit `long` uses outside identity and time.

## Acceptance Test

Under the LONG32 model an inode above 2^32 prints whole and matches the hook's. Mutation: the `unsigned long` cast
(red).

## Outcome
