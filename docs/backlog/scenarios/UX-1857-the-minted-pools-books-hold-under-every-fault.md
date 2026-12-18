# UX-1857: the minted pool's books hold under every fault (the seeded walk)

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — (black box; falsified on `proto/` first) | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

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

## Outcome (round 206, 2026-12-06) — 🟢 Done

**Premise:** held — the prototype's swallow rule ("until the relay's first feed") passes every existing guard and
reddens the walk's stalls.

### The gap, measured

```text
$ grep -c jsgate tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py
0
$ python3 -m pytest -n 4 -q tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py \
    tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py \
    tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py      # jsgate.c: swallow until the first feed
============================= 228 passed in 33.32s =============================
```

No walk ran a make that mints: the prototype's rule (B2 below) was green on all 228, and no guard put a fault on
make or the attached relay at a gate step.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_minted_pools_books_hold_under_every_fault.py
============================= 58 passed in 40.07s ==============================
```

58 seeds, each 4.3 (pipe pool, vault an fd pair) and 4.4.1 (fifo pool, vault `fifo:`), `ceiling` and `adaptive`
mixed: make SIGKILLed or held 1.5 s at ctl `+` 0 (after the spawn), 1, 4 and 6 (between seed bytes), at its pool
read 0 and 2 (mid-feed), at done read 0 (inside the stop); the relay SIGKILLed at acquire row 0 and 2 (read, no
row: one token lost, counted) and mid-refill (the write cut to half, then SIGKILL); EFBIG (RLIMIT_FSIZE) at ledger
append 0..5; remade (clean, held at the second seed, SIGKILLed inside the first stop); nested (clean, the relay
SIGKILLed at acquire 1). Every cell: peak <= 4, vault + open rows = 3 less the counted loss, no open row unless the relay was
SIGKILLed or a release refused, no `INTERNAL`, rc 0 and every job run unless make was killed, each stop handshake
within 10 ms of make running free (max 1.8 ms at `-n 4`; 5.9 ms with four CPU burners on 4 cores).

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| B1 | `token.c`: the relay keeps its tokens on ctl EOF | 10 (make SIGKILLed between seed bytes and mid-feed: J2, rows open) |
| B2 | `jsgate.c`: swallow only until the pool first holds a byte (the prototype's rule) | 24 (16 stall cells, 12 by J1 peak 5..8; the ptrace-slowed clean, remade, nested seeds) |
| B3 | `token.c`: the stop's refill into the vault | 42 (J2 vault 7..10; remade J1 peak 8) |
| B4 | `minted_fault.py`: QUIET_S 0.3 s, the watchdog biting a live make | 2 of 2 clean seeds (`never quiesced`) |

B2 also reddens unstalled seeds: tracing make slows its seed loop enough for the relay to feed inside it.

### Deviation from the Required Fix

A sibling file, not the walk in `test_the_pool_never_holds_more_than_its_ceiling.py` (1619 lines, 7.91 s on CI, an
in-process harness): these cells run real makes under ptrace (`tests/minted_fault.py`, new; §6 map row). A stall
is make held in a ptrace stop, not SIGSTOP. J4 is asserted on the stop handshake; the spawn (a fork and the relay's
exec) reached 12.5 ms under 2x CPU overload, so it is bounded at 0.5 s, not a tick. Open, not a cell here: a relay
that never answers holds make at close (J4); adaptive `-j2` peaking at 4 against plain 2 is UX-1858's.

```text
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base be71d9b32 --list)   # 98 files
4065 passed, 4 skipped, 5 warnings in 162.05s
$ make lint; python3 tools/dev_sizes.py --check; python3 tools/dev_close_task.py --check   # clean, ok, 0 problems
```
