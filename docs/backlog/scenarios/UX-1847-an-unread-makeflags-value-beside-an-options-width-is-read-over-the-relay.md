# UX-1847: an unread MAKEFLAGS value beside an option's width is read over the relay

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203, the fail-closed answer to the steward's breaker pass 2 on b2c9285d (UX-1711's Outcome) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` (`test_a_width_beside_an_unread_word_is_relayed_and_a_pin_stays_serial`)

## Motivation

The wrapper fails closed on an assignment it cannot read: it relays at the width it did read, dropping an option's
`-jN`. Where the unread word is a MAKEFLAGS value that expands to a `-j`, make then reads that `-j` over the relay's
auth and resets: `make -j3 'MAKEFLAGS=-j$(N)' N=8` peaks 8 under a pool of 4 (make 4.4.1, 1/1), where the untouched
exec before it ran its own pool of 3 (`-j3 forced in submake`). `MAKEFLAGS=-j$(N) N=8` alone peaks 8 either way.

## Decomposition

surfaces: `bga_run_make`, `bga_make_mf` (`_common.sh`); `jobs_word` (`pool_escapes.py`)
guards: `-jN` beside an unread MAKEFLAGS and GNUMAKEFLAGS value, `$`, `\` and `!=`, on 4.2.1/4.3/4.4.1
gap: an option's -j proves make's width only while it stays in the argv, and there it resets the relay's auth
track: judgement — a width make reads from an unread value is bounded only by make

## Required Fix

An unread (GNU)MAKEFLAGS value beside an option's `-jN` never yields a make wider than `N` or the pool.

## Out of Scope

An unread word that is not a (GNU)MAKEFLAGS value (`A$(B)=1`): it relays inside the pool today. An unread value with
no option's -j: `UX-1848`.

## Acceptance Test

`-j3 MAKEFLAGS=-j$(N) N=8` and its GNUMAKEFLAGS and `!=` spellings under a pool of 4 on each make: peak ≤ 3.
Mutation: the fix undone (red).

## Outcome (round 203, 2026-12-05) — 🟢 Done

Answered by reverting the change it first got, because that answer was itself an escape. `7c077604` kept an option's
`-jN` in make's argv beside an unread (GNU)MAKEFLAGS value. The steward's breaker pass 3, run on `1c80b198`, found
that a make given `-jN` beside an auth always resets, whatever N is. It measured, against main `b05a49b2`:
`-j8 'MAKEFLAGS=$(E)'` peaks 8 (main 4); `-j3 'MAKEFLAGS+=$(E)'` reaches 16 of 16 jobs (the `+=` re-reads the auth as
`-2,-2`); two sibling `-j3` sub-makes reach 6. The steward's rule replaces it: no untouched exec except a `-j` value
make refuses; every other width relays, and `-j1` stays serial.

```text
_build, make 4.4.1, pool of 4               main b05a49b2   7c077604        now
-j8 MAKEFLAGS=$(E)                          4               8               4, relayed at 8
-j3 MAKEFLAGS+=$(E)                         3               16              3, relayed at 3
MAKEFLAGS=-k$(E) -j8                        4               8               4, relayed at 8 (the literal -j8 dropped)
MAKEFLAGS=-j1 A$(B)=1                       1               4               1, serial
-j3 MAKEFLAGS=-j$(N) N=8                    8               3               8 - UX-1848
```

The guard is `test_a_width_beside_an_unread_word_is_relayed_and_a_pin_stays_serial`.

| # | mutation | reddened |
|---|---|---|
| 1 | the kept exec restored | 4 of 6 `beside_an_unread` |
| 2 | a read -j1 widened to `unlimited` | 3 of `beside_an_unread or expands_or_runs` |
| 3 | an unread `=` value left unread (shell; `jobs_word`) | 3 of `read_and_dropped or beside_an_unread`; 2 |

### Deviation from the Required Fix

The Required Fix is not met for `-j3 MAKEFLAGS=-j$(N)`. That shape is the same as `UX-1848`'s: the width exists only
after make expands the value. It is carried there, with main's 8.
