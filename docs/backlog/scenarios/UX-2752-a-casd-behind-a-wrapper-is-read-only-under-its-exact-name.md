# UX-2752: a buildbox-casd behind a wrapper is read only under its exact name

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2440 | **Found by:** breaker, round 257, on PR 464 at `e69d4b2af`, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_sandbox_daemons_cpu_is_named.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

## Motivation

UX-2440's sampler follows a wrapper to the real daemon only when that is a direct child whose name is `buildbox-casd`.
A wrapper that runs `buildbox-casd.real`, or `timeout 60 buildbox-casd`, leaves the daemon and every `buildbox-fuse`
unread. With a wrapper that used some CPU itself, on 1.50 s of real daemon CPU:

```text
dot-real-busywrap  casd=50000 fuse=None unread=0 faults=0
  Sandbox daemons: 0.05s CPU outside every element, up to 0.00s more not read (no buildbox-fuse was seen)
```

The bound is right when the wrapper reaps the daemon before the last read, and 0 when the daemon is still alive.

## Decomposition

surfaces: `tools/sandbox_daemons.py`
input classes: a wrapper that forks another name; one through `timeout`; one that execs; a daemon alive at the last read
gap: a wrapped daemon reads as nearly free
track: judgement

## Required Fix

Follow the wrapper's descendants instead of one exact name, or publish the unread bound as unknown while a daemon has a
live child that is not read.

## Out of Scope

The three ordering Lows of the same pass, in round 257's record.

## Acceptance Test

With each wrapper above, the daemon's CPU is in its figure or in the bound, and no figure counts it twice.

## Outcome (round 271, 2026-12-23) — 🟢 Done

**Premise:** held, on a real build too: a wrapped daemon read as nothing.

### The gap and the close, measured

`bga capture run -- bst build storm.bst`, BuildStream 2.8.1, `buildbox-casd` replaced by a shell wrapper; us of CPU:

```text
wrapper runs                       main: casd fuse unread     here: casd   fuse    unread
timeout 600 buildbox-casd          -     -     0              30000  890000  30000
buildbox-casd.real                 -     -     0              30000  890000  40000
casdd (no name of casd's)          -     -     0              -      890000  80000
```

Everything under a casd is followed, at any depth, but a sandbox and a fuse. A name that holds `buildbox-casd` goes to
casd's figure; any other's own CPU goes to `unread_us`, through a row of its own, and one that used nothing writes none.

### Mutations verified red and reverted (11)

| mutation | reddened |
|---|---|
| casd by its exact name | 6 cells, `another name` and `exec` |
| only casd-named processes followed | `test_a_fuse_that_starts_later_under_a_wrapped_casd_is_read` |
| a new child not listed in its first tick | `timeout`, gone and killed |
| an unnamed process's own CPU dropped, or put in casd's figure | `no name of casd's`; `test_a_fuse_gone_mid_settle_..` |
| what an unnamed row holds not taken from its parent's unread | the same |
| a row for a wrapper that used nothing | `test_a_wrapper_that_leaves_nothing_writes_no_row` |
| what a wrapper reaped before it execs into a fuse or a sandbox not credited | `test_a_wrapper_that_reaped_a_helper_and_then_execs_counts_it_once` |
| all a leaving wrapper reaped credited, said by its row or not | `test_what_a_wrapper_reaped_just_before_it_left_stays_in_the_bound` |
| what a fuse had reaped when first seen credited | `test_what_a_fuse_had_reaped_when_first_seen_stays_in_the_bound` |
| a fuse's children followed | `test_a_fuse_that_starts_later_under_a_wrapped_casd_is_read` |

**Deviation:** a fuse and its wrapped casd gone within one tick still leave the bound too large (round 257's Low): the bound
errs up. So do a fuse and a wrapper of its own: ten in turn, 0.3 s each, read 2.38 s in fuse's figure and 3.03 s unread. Who
reaped the fuse is not known by then, and crediting it would hide the CPU of one nobody reaped. `test_a_fuse_gone_mid_settle_..` now
sums every row's bound, since the other process has a row of its own. A wrapper that execs a daemon under no name of casd's is not seen, and the reason says no buildbox-casd was.
