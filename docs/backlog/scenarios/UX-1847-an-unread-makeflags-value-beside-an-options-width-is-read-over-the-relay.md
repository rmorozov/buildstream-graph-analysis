# UX-1847: an unread MAKEFLAGS value beside an option's width is read over the relay

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203, the fail-closed answer to the steward's breaker pass 2 on b2c9285d (UX-1711's Outcome) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` (`test_an_options_width_beside_an_unread_makeflags_value_stays_in_the_argv`)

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

An unread MAKEFLAGS/GNUMAKEFLAGS value (`$`, `\`, `!=`) beside a numeric option `-jN` now execs make with the
option kept (option beats assignment, UX-1632), named on stderr as `make keeps its own -jN`; any other unread word
still relays (steward's call on the fail-closed head). A bare `-j` is not kept: it relays at the pool's width.

```text
_build, make 4.4.1, pool of 4, x3 each      main b05a49b2       f9e9f32e        now
-j3 MAKEFLAGS=-j$(N) N=8                    peak 8, relay 2     peak 8          peak 3, no relay (forced)
MAKEFLAGS=-j$(N) N=8                        peak 8              peak 8          peak 8 - UX-1848
GNUMAKEFLAGS=-j$(N) N=8                     peak 8              peak 8          peak 8 - UX-1848
MAKEFLAGS!=echo -j8                         peak 8              peak 8          peak 8 - UX-1848
```

| # | mutation | reddened |
|---|---|---|
| 1 | the kept exec dropped | 3 of 3 `stays_in_the_argv` |
| 2 | the value branch's `bga_unmf=1` dropped | 2 of 3 |
| 3 | the `!=` branch's `bga_unmf=1` dropped | 1 of 3 |

### Deviation from the Required Fix

The width is `N` inside make's own pool, not inside the relay's: contained only while `N` is at most the pool's.
