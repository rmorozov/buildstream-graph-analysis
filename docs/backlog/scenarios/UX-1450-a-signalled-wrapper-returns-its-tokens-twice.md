# UX-1450: a wrapper hit by SIGTERM, SIGINT or SIGHUP returns its tokens twice and exits 0

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-846 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread), probing the signals no guard named | **Serves:** every jobserver capture with a token-holding wrapper | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_signalled_wrapper_returns_its_tokens_once.py`

## Motivation

`_common.sh` armed `trap bga_release EXIT INT TERM HUP`. A signal runs
the release, the script carries on, and the EXIT trap releases again.
Three tokens held, pool of 3, SIGTERM to the wrapper under dash:

```text
held while running: pool 0
signal 15 rc 0 pool after 6 (started 3)
{"event":"release","tool":"ninja","pid":1394,"tokens":3,...}
{"event":"release","tool":"ninja","pid":1394,"tokens":3,...}
```

SIGINT and SIGHUP read the same. The pool doubles for the rest of the
run, and the wrapper reports success for a run it did not finish.

## Decomposition

Input classes: SIGTERM, SIGINT, SIGHUP; to the wrapper alone or to its process group; `/bin/sh` as dash or as bash; a SIGSTOP/SIGCONT pause. Journey: `bga capture run --jobserver auto` on an element whose link step runs through a token-holding wrapper, cancelled mid-link.

## Required Fix

Signals get their own trap: release, clear EXIT and that signal's trap,
re-raise. EXIT keeps the plain release.

## Out of Scope

A SIGKILLed wrapper (UX-852's audit), and its pid read across a PID
namespace (UX-1451).

## Acceptance Test

Under dash and bash, SIGTERM, SIGINT and SIGHUP - to the wrapper alone
or to its process group - leave the FIFO at its starting count with one
`release` row and a return code of minus the signal; a SIGSTOP/SIGCONT
pause holds its tokens and releases once.

## Outcome

## Outcome (round 179, 2026-11-30) — 🟢 Done

**Premise:** held — every signal doubled the pool, under both shells.

### The gap, measured

```text
$ git stash -- tools/native_trace/wrappers/_common.sh
$ python3 -m pytest -q tests/unit/test_a_signalled_wrapper_returns_its_tokens_once.py
12 failed, 2 passed
```

All 12 signal cases fail (pool 6 of 3, two `release` rows, rc 0); the
two SIGSTOP/SIGCONT cases pass, since a pause never fired a trap.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_signalled_wrapper_returns_its_tokens_once.py
14 passed in 25.00s
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the old `trap bga_release EXIT INT TERM HUP` | 12 of 14 |
| A2 | `bga_on_signal` without `kill -s "$1" "$$"` | 12 of 14: rc 0 everywhere, and the script runs on to a second release |
| A3 | `trap - "$1"` without `EXIT` | 6 of 14: every bash case (bash runs the EXIT trap on a fatal signal; dash does not) |

An idempotence flag on `bga_release` was tried first and dropped: no
mutation of it reddened anything once A3's `trap - EXIT` was in.

### Owner review of `0ced0dea` (2026-12-01)

Held: a signal during the EXIT trap's own release paid twice (3 -> 6 under dash and bash). Fixed: `bga_release`
defers INT/TERM/HUP while it repays, then re-raises; exit and signal share it.

| mutation | reddened |
|---|---|
| no deferral in `bga_release` | 4 of 18: `test_a_signal_during_repayment_pays_once_and_still_kills` |
| no re-raise of the deferred signal | 16 of 18 |

A `paid` flag beside the deferral was tried and dropped: each hid the other's mutation.

### Deviation from the Required Fix

None.
