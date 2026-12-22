# UX-2232: a SIGINT before bst's exec crashes the keeper without D

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py

## Motivation

Between fork and exec, bst's child still has CPython's SIGINT handler, and `_dies_with`'s empty mask delivers a
pending INT, so KeyboardInterrupt is raised inside `preexec_fn`. Popen turns it into `SubprocessError`, which the
keeper's `main` does not catch (only `OSError`): keeper rc 1, D `b''`, "SubprocessError: Exception occurred in
preexec_fn" (a keeper copy paused before `SIG_SETMASK`, then `kill -INT <child>`; the same with TERM gives rc -15 and
D). Tokens are lost, never minted (latch never, final `balanced null`), and the latch conjunction then withholds every
later bst refund of that capture. A user's `pkill -INT` reaches the window.

## Decomposition

surfaces: `tools/jobserver/keeper.py` (`_dies_with`, `main`'s spawn)
input classes: INT, TERM, QUIT to the child before exec; none
guards: a signal to bst's child before exec still ends with D written (bst never ran)

## Decision

Round 241, for UX-2232, UX-2233 and UX-2234.

```text
Route:     The keeper takes every signal that ends a process by default and passes all but INT and TERM on as SIGTERM,
           HUP included. SIGINT is set to its default before the fork, so nothing can raise in the child before exec, and
           any failed spawn writes D. The preflight starts its check run with the death signal set, and the check reads it
           back.
Rejected:  the child blocking signals until exec (the mask survives exec); reading setuid, setgid and capability bits
           (wrong for nosuid, no_new_privs, setuid to self and a `#!` script); forwarding QUIT as QUIT (bst handles
           only INT and TERM, so its cleanup would not run); ignoring them (a user's `kill` would do nothing)
Files:     tools/jobserver/keeper.py, tools/jobserver/bst_patch.py, tests/quality_reference.json,
           tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py,
           tests/unit/test_the_bst_patch_refuses_moved_code.py
Size:      30
Guard:     test_every_signal_to_the_keeper_ends_with_a_verdict.py: UX-2234, each signal in SIGNALS but CHLD and USR1 to the
           keeper of a stand-in bst: its TERM trap runs (its INT trap for INT) and D gets a byte; UX-2232, INT,
           TERM and QUIT to the child while a keeper copy is paused in its preexec: a byte on D, exit non-zero; a preexec
           that raises: D and 127; a keeper with a closed stderr forwards nothing to bst.
           test_the_bst_patch_refuses_moved_code.py: UX-2233, a pip script whose `#!` python is setgid to another group is
           refused in one line, a plain copy is not; skipped without root
Mutation:  SIGQUIT out of SIGNALS; SIGPIPE into it; SIGINT left on CPython's handler with only OSError caught; QUIT forwarded
           as itself; the check never reads the death signal; the preflight never sets it. Each red.
Class:     product (R5)
Invariant: Once `main` has blocked SIGNALS, any signal in SIGNALS to the keeper, or to bst's child before its exec, ends with
           one byte on D after the tree has gone, or none at the 45 s give-up; a token is lost at worst, never minted.
           Except a synchronous fault in the keeper itself: the kernel ends it whatever is blocked, bst goes by its death
           signal, and D closes with no byte. The walk: each signal at each step from the block to the reap. Earlier signals wait on `start_build`'s mask, which
           the owner track adds.
Proof:     "did bst run" -> the bytes on pipe C; only bst_patch writes them, after exec.
           "has the tree left" -> waitpid's ECHILD in the subreaper; only the kernel answers it.
           "did the death signal survive exec" -> PR_GET_PDEATHSIG read by the exec'd interpreter itself.
Split:     one track, opus medium (signal code). Parallel with the owner track
Question:  none
```

## Attacks

The lane's design pass (UX-1931's `## Attacks`) found no break in the keeper track. Tried: QUIT, USR2, ALRM, HUP, ABRT
and SEGV to a running keeper; INT, QUIT and TERM at its start and before bst's exec; a SIGSTOPped keeper at stage 4: a
byte on D, or D closed with nothing left. Not tried: UX-2233's setgid interpreter; a whole capture under the keeper.

## Required Fix

The child ignores or defers terminal signals until exec, or the keeper treats a failed spawn as "bst never ran" and
writes D.

## Out of Scope

Signals after exec, which bst owns.

## Acceptance Test

A keeper whose child takes SIGINT before exec writes a byte on D and exits non-zero; a spawn that raises is also named
(container). Reworded in round 241: `Popen` cannot tell a child ended by INT before its exec from one after.

## Outcome (round 241, 2026-12-22)

**Premise:** held.

### The gap, measured

Cells as `(keeper's exit, D's bytes, bst's trap)`, the child paused in its preexec, on base 16c4f0bd9's `keeper.py`:

```text
INT to the child        (1, b'', '')     subprocess.SubprocessError: Exception occurred in preexec_fn.
QUIT, TERM to it        (-3 | -15, b'N', '')
a preexec that raises   (1, b'', '')
```

### The close, measured

```text
INT, QUIT, TERM         (-2 | -3 | -15, b'N', '')
a preexec that raises   (127, b'D', '')  bga: keeper: bst did not start: SubprocessError: Exception occurred in preexec_fn.
$ pytest -q -n 2 tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py
30 passed in 2.17s
```

An INT before exec ends the child by INT, so the keeper exits -2 with `N` and prints no spawn failure: `Popen` cannot tell
that end from one after exec. A spawn that fails with an exception is the one named.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | CPython's INT handler kept, only `OSError` caught | 2 of 30: INT before exec `(1, b'', '')`, the raising preexec |
| A2 | CPython's INT handler kept | 1 of 30: INT before exec `(127, b'D', '')` |
| A3 | only `OSError` caught | 1 of 30: the raising preexec `(1, b'', '')` |

### Review: two verifiers on a14f884f0

Restores: a failed spawn ends with one byte on D, whatever has become of stderr; bst starts with the INT disposition its
launcher gave the keeper. `say` ran before the write, so a full stderr no one reads held D back: the write is first now.

| # | mutation | reddened |
|---|---|---|
| R1 | `say` before D | 1 of 33: the failed spawn over a full stderr, "no D while stderr was full" |
| R2 | INT set to its default whatever it was | 1 of 33: bst's `SigIgn` under a launcher that ignores INT |
