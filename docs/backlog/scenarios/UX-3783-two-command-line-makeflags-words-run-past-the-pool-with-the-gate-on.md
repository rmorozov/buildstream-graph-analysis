# UX-3783: two command-line MAKEFLAGS words run past the pool with the gate loaded

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-2042`'s comparison of the wrapper with plain make, round 326 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py

## Motivation

A pool of 4, ten jobs, `jsgate.so` in `LD_PRELOAD`, the most jobs at once, three runs each, all three alike (`e9256cf33`):

```text
command                               make           wrapped, gate   wrapped, no gate   plain, no gate
make -j3 MAKEFLAGS+=-k                4.3, 4.4.1     10              3                  10
make -j8 MAKEFLAGS+=-k                4.3, 4.4.1     10              4                  10
make MAKEFLAGS=-j8, over a $(MAKE)    4.2.1 - 4.4.1  8               1                  8 (4.4.1)
```

Here the gate makes a wrapped make wider. The gate's probe answers, so the wrapper hands make its own argv (`UX-1859`). In the first two make 4.3 and later read the inherited
auth again after the append, with no limit (`UX-1849`'s cause, for `-j1`); in the third the sub-make's pool is its own. `-j3 GNUMAKEFLAGS+=-k` and make 4.2.1's
`-j3 MAKEFLAGS+=-k` stay at 3. No capture has shown either word: 254 freedesktop-sdk element logs hold no command-line `MAKEFLAGS` assignment.

## Decomposition

surfaces: `tools/jobserver/client/jsgate.c`; `bga_run_make` in `tools/jobserver/client/wrappers/_common.sh`; `token.c`'s `gate` verb
inputs: the three commands on 4.2.1, 4.3 and 4.4.1; wrapped and by path
track: judgement: the gate follows what make reads after an append, or the hand-off is refused for such an argv

## Decision

One design with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), whose Decision, Proof and Attacks are this row's: parts 1 and 2 of its Route end the three commands above.

## Required Fix

With the gate loaded neither command runs more jobs at once than the pool holds.

## Out of Scope

A make the gate cannot load in (`UX-1848`); the `-j1` pin (`UX-1849`).

## Acceptance Test

The three commands peak at 4 or less on each make with the gate loaded, every job runs, and the vault gets its bytes back. Mutation: the fix undone (red).

## Outcome (round 330, 2026-12-26)

Built by [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), whose Outcome holds the mutations. The most jobs at once, gate on, a pool of 4, `ea7eb28c5` against now, by path and wrapped, both auth spellings:

```text
command                              make         main  now
make -j3 MAKEFLAGS+=-k               4.3, 4.4.1   10    4
make -j8 MAKEFLAGS+=-k               4.3, 4.4.1   10    4
make MAKEFLAGS=-j8, recipe $(MAKE)   all          8     4
```

4.2.1 read 4 on the first two before too. Every job ran and the vault had its bytes back. **Deviation:** none.
