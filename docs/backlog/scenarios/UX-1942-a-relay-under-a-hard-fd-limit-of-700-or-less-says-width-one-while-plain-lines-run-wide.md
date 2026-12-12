# UX-1942: a relay under a hard fd limit of 700 or less says plain lines run at width 1 while they run wide, and the doctor reads ready

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's brk402 finding 3 on PR #402 head c388a190 (`/mnt/project-files/steward-breaker-2026-12-04/brk402/REPORT.md`, `h.py`); new in round 209 | **Serves:** R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py, tests/unit/test_the_preflight_names_each_pilot_hazard_once.py

## Motivation

UX-1797 offers the sub-pool on fd 700 (`SUBPOOL_FD`). At `ulimit -n 700` the dup fails and the relay prints
`the sub-pool cannot be offered as fifo (Invalid argument): make's plain lines run at width 1`, then the plain lines
run at 8: peak 24 on pool 4 (ulimit 24, 64, 700: 3/3). The escape itself is main's (24 there too); the message is
false. `bga doctor --jobserver` exits 0 there: `jobserver-fds` compares the hard limit with elements + `SPARE_FDS`,
never with fd 700. A soft limit at or under 701 under a high hard limit (soft 512, hard 20000) is silent too.

## Decomposition

surfaces: the relay's fallback message in `tools/jobserver/client/token.c`; `host_checks` in `tools/jobserver_preflight.py`
guards: the relay's stderr under `ulimit -n 700`; the preflight with a stubbed hard and soft limit
gap: a message and a check that read the wrong bound
track: bounded

## Decision

Lane B, independent of the stop mechanism: `relay N`'s sub-pool fd, its fallback line, and the doctor's fd check.
(Revised after breaker pass 1.)

```text
Route:     (revised after pass 1)
           The sub-pool sits at fd 700 at every depth, so one bound holds.
           (1) Once its sub-pool is built, relay_main puts it on SUBPOOL_FD with dup3(fresh, SUBPOOL_FD, O_CLOEXEC),
               but only when fd 700 is free (EBADF) or is its own vault: MAKEFLAGS' auth is
               `fifo:/proc/self/fd/700`, and fstat(700) is the dev:ino token_check trusted.
               - Its vault is its own description, so it no longer needs that fd.
               - Any other holder of 700 (the gate's L placed by high() under a soft limit near 761, or a recipe's
                 own file) is left alone. The sub-pool then takes the lowest free fd >= 700, as base does.
               - Its child alone clears CLOEXEC on 700, as today.
               - A failed dup3 is the fallback. The fallback line names what goes down, by make version: "the
                 sub-pool cannot be offered as fifo (<strerror>): make gets the pair R,W; a plain line gets no pool
                 (make 4.4: -2,-2; older: the closed pair, 'jobserver unavailable')".
           (2) The doctor's `jobserver-fds` check:
               - It reads SUBPOOL_FD through fdlimit.subpool_fd(), which parses token.c's #define. An absent or
                 non-numeric define makes the check SKIP, naming the failure.
               - It judges the soft limit the capture will run under: max(soft, min(hard, the fit's target)). The
                 target comes from fdlimit's own arithmetic, split out of fit_proxies_under_fd_limit.
               - It warns when that soft limit, or the hard limit, is <= SUBPOOL_FD.
               - The remedy names `ulimit -Hn` when the hard limit binds, else `ulimit -n`.
               - The element-count check is unchanged.
Rejected:  - A depth-dependent bound (700 + d): no bst show reveals the $(MAKE) nesting depth.
           - The doctor naming the per-depth need: a number the user cannot check.
           - 701 typed in the preflight (UX-996).
           - -DSUBPOOL_FD at compile time.
           - Moving SUBPOOL_FD below 512: UX-1797's contract.
           - The plain-line escape: main's, UX-1932.
Files:     - tools/jobserver/client/token.c (856-870, 888-907)
           - tools/jobserver/fdlimit.py (1-8, 27-45: subpool_fd() and the fit's target as a function)
           - tools/jobserver_preflight.py (319-327, 362-378)
           - tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py (173-193, plus a depth-3 cell)
           - tests/unit/test_the_preflight_names_each_pilot_hazard_once.py (27 HOST, 254-261, one test)
Size:      85
Guard:     The relayed-make test:
           - three nested fifo relays under soft 701: every level's plain line sees fifo:/proc/self/fd/700, with no
             fallback;
           - at soft 512 and at 700: the line names the pair and no width;
           - soft 761 under a gated top (the gate's L at 700), top SIGKILLed: running + free <= 4, and L survives in
             the relay's child;
           - a recipe's `exec 700>log`: the log is still at 700 in the child, and the sub-pool sits at 701.
           The preflight:
           - hard 700, and soft 512 with hard 20000, both warn jobserver-fds (the hard case naming `ulimit -Hn`);
           - soft 701 with hard 20000 is silent;
           - soft 512 with enough elements to lift the fit past 700 is silent;
           - a token.c copy with no define skips with its reason;
           - a copy with 800 moves the bound.
Mutation:  Each of these turns red:
           - dup3 back to the lowest free fd >= 700 (depth 3 falls back at 701);
           - dup3 without the vault check (soft 761: 5 under 4; the recipe's log replaced);
           - the bound removed;
           - soft not read;
           - the fit's lift ignored;
           - the old "width 1" text;
           - 700 typed.
Class:     product (R1)
Invariant: none (no state shared across processes)
Proof:     - "Which fd does the sub-pool need?" SUBPOOL_FD at every depth (dup3), unless something other than the
             relay's vault already holds 700. The doctor reads SUBPOOL_FD from token.c at run time.
           - "Is fd 700 mine to replace?" Only when fstat(700) equals the vault's dev:ino that token_check trusted, by
             the auth that names fd 700. No other holder passes that check.
Split:     One track, parallel to the rest of lane B, after UX-1856: opus medium (token.c). Its relay_main hunks
           sit next to UX-1910's, so it merges before 1910.
Question:  none
```

### Pass 1 answered

1. **Medium.** Depth d needed soft >= 700 + d. Restored: the doctor warns exactly when the sub-pool falls back. The
   mechanism makes the need depth-free: dup3 onto fd 700, replacing the inherited one.
2. **Low.** The doctor reads the soft limit the capture will run under (the fit's lift).
3. **Low.** The remedy names `ulimit -Hn` when the hard limit binds.
4. **Low.** The line's plain-line clause is worded per make version.
5. **Low.** subpool_fd() returns its failure, and the check SKIPs naming it.

### Pass 2 answered

Depth 1 and depth 3 are restored on proto2.

1. **Medium.** At soft 761, dup3 replaced the gate's L at 700 (5 under 4). Restored: J1, and no fd another holder
   placed is replaced. dup3 lands only on a free 700 or on the relay's own vault (identity checked); otherwise the
   sub-pool takes the lowest free fd >= 700. The depth rule reappears only in that narrow band, and the doctor
   keeps its single bound.
2. **Low.** A recipe's own fd 700 was clobbered. The same identity check leaves it alone, and the sub-pool goes to
   701.

## Attacks

### Pass 1, on the first Decision

1. the bound · relays nested in `--style fifo` · the doctor warns exactly when the sub-pool falls back. **Medium,
   new.** The sub-pool takes the lowest free fd >= 700, and each fifo relay above leaves its own 700+k to every
   descendant (non-CLOEXEC by design), so depth d needs soft >= 700 + d. Reproduced on base with `prlimit`:
   depth 1 works at soft 701 (the doctor's `<= SUBPOOL_FD + 1` warns: false); depth 2 falls back at 701, works at
   702; depth 3 falls back at 702 (doctor silent: missed) and works at 703. The Proof's "which fd the sub-pool
   needs -> SUBPOOL_FD" reads a proxy.
2. which process's limit · the doctor reads its own soft limit; the tracer raises its soft limit to
   elements x sets + 128 + open fds (fdlimit.fit_proxies_under_fd_limit) before any relay exists. A soft-512
   shell with >= 600 elements warns falsely. **Low**, code read, not reproduced.
3. remedy · hard <= 700: "raise the soft limit (`ulimit -n`)" cannot be done without the hard limit; name
   `ulimit -Hn` when hard binds. **Low.**
4. text · "a plain line gets no pool (4.4's -2,-2)": 4.4.1 appends `--jobserver-auth=-2,-2` to a plain line's
   MAKEFLAGS (measured); 4.3 and 4.2.1 pass the closed pair, so their plain sub-makes say "jobserver unavailable".
   **Low**, wording for a make < 4.4.
5. parse · `#define SUBPOOL_FD` as an expression, or absent from the source the doctor finds · subpool_fd() must
   name the failure, not raise. **Low**, not reproduced.

Tried: soft/hard 700/700, 701/701, 702/702, 701/20000, 512/20000 on one relay: the fallback at 700 and 512 only.

### Pass 2

Prototype `brk-relay/proto2/bga-token` (dup3 onto SUBPOOL_FD).

- Depth 1 and depth 3 of `relay --style fifo` at soft 701 and 702: every level gets `fifo:/proc/self/fd/700`.
  Base falls back at depth 3 under both 701 and 702. At soft 700: the pair, both builds. **Restored.**

New:

1. dup3 onto 700 · fd 700 already holds the gate's lifeline write end · J1 (UX-1910). **Medium, new.**
   - Under a soft limit at or below 900, high() places the gate's fds from soft - 64 up. At soft 761, L sits at
     700 in every recipe (prototype recipe listing: 760 gives 699, 761 gives 700, 762 gives 701, 1024 gives 903).
   - A `relay N --style fifo` in a recipe dup3s its sub-pool over it, so neither relay_main nor its sub-make's
     tree holds L1.
   - Wrapped shape, 4.4.1, top SIGKILL at 1.6 s: max(running + free) 5 at soft 761, 4 at soft 1024.
   - The band is narrow: L at soft 761, and with UX-1856 step 5's fd one more value. Either keep high() off
     SUBPOOL_FD, or dup3 only when the inherited 700 is the relay above's sub-pool (BGA_TOKEN_RELAY's dev:ino
     against fstat(700)).
2. dup3 onto 700 · a recipe's own fd 700 (`exec 700>log`) · it is replaced in relay_main's child. **Low, new.**
   Base leaves the recipe's file at 700 and puts the sub-pool at 701. The prototype's child sees `pipe:[...]` at
   700, so a write meant for the log becomes a token in the sub-pool.

### Pass 3 (fd-700 re-check)

proto3 uses dup3 only onto a free 700, or onto a 700 that is the relay's own vault (dev and ino); otherwise the
lowest free fd >= 700.

- Soft 761, the gate's L at 700, wrapped `--style fifo`, top SIGKILL: J1 4 (pass 2: 5). **Restored.**
- A recipe's `exec 700>log`: the child still sees the log at 700, and the sub-pool goes to 701. **Restored.**
- Depth 3 at soft 701 and 702: `fifo:/proc/self/fd/700` at every level. Still restored.

## Required Fix

In `tools/jobserver/client/token.c`, the fallback message states what plain lines get (the pair's `-2,-2`, or the width they run at); in `tools/jobserver_preflight.py`, `jobserver-fds` warns when the soft or hard limit is at or under 701.

## Out of Scope

the plain-line escape itself (main's, UX-1932's neighbourhood).

## Acceptance Test

`ulimit -n 700`: the relay's line names no width it does not enforce; the preflight at hard 700 and at soft 512 / hard 20000 names `jobserver-fds`. Mutation: the 701 bound removed (red).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. A relay under a hard fd limit of 700 or less said plain lines run at width 1 while they ran wide, and the doctor read ready.

### The gap, measured

Recorded in the task file: at `ulimit -n 700` the relay's line named a width it did not enforce; the preflight at hard 700
and at soft 512 / hard 20000 named `jobserver-fds`. Not re-run by the closer on the pre-fix head.

### After

```text
$ python3 -m pytest tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py -q -p no:cacheprovider
19 passed in 21.59s
$ python3 -m pytest tests/unit/test_the_preflight_names_each_pilot_hazard_once.py -q -p no:cacheprovider
66 passed, 1 skipped in 0.92s
```

The sub-pool sits on fd 700 at every depth; the doctor reads its bound; the preflight cell reads a fresh process's fd count,
so its order no longer matters (`e119ed800`). Both files pass.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| `dup3` back to the lowest free fd `>= 700` | depth 3 falls back at 701 |
| `dup3` without the vault check | soft 761: 5 under 4; the recipe's log replaced |
| the 701 bound removed | recorded red |
| `soft` not read | recorded red |
| the fit's lift ignored | recorded red |
| the old "width 1" text | recorded red |
| `700` typed | recorded red |

### Deviation from the Required Fix

None recorded. The doctor's silent 701 fallback with another process on fd 700 is UX-2052's, not this row's.
