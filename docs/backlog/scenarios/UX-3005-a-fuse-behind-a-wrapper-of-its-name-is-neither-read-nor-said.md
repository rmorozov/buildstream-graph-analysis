# UX-3005: a buildbox-fuse behind a wrapper of its name is neither read nor said

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_daemons_bound_follows_who_reaped_whom.py`, `tests/unit/test_the_sandbox_daemons_cpu_is_named.py`

**Invariant:** what was not read of the daemons' CPU is said, and a bound never claims less than was missed.

## Motivation

`tools/sandbox_daemons.py` follows what runs under a casd by any name (`UX-2752`), but not what runs under a fuse, and a fuse's
row carries no unread. A script named `buildbox-fuse` that runs `buildbox-fuse.real`, 1.3 s burned and alive at the last read:

```text
unread_us 0, "every buildbox-fuse read under one clock tick"
```

## Decomposition

surfaces: `daemon_of`, `Daemons._followed`, `Daemons._put` in `tools/sandbox_daemons.py`
inputs: a fuse wrapper that forks, that execs; the inner one alive and gone at the last read; the view, which is the wrapper's argument too
gap: a wrapped fuse reads as nearly free

## Required Fix

What runs under a fuse is in its element's figure or in the bound.

## Out of Scope

A sandbox's own processes.

## Acceptance Test

With the wrapper above the 1.3 s are in `fuse_cpu_us` or `unread_us`, once. A mutation that stops at the wrapper reddens it.

## Outcome (round 278, 2026-12-23) — 🟢 Done

**Premise:** held, on a real build too.

### The gap and the close, measured

BuildStream 2.8.1, `buildbox-fuse` replaced by a shell script that runs `buildbox-fuse.real "$@"`; `bga capture run
--invocation-log inv . rep.json -- bst build storm.bst`, one element that writes 30,000 lines; us of CPU:

```text
                          main: fuse   unread   storm.bst     here: fuse   unread   storm.bst
wrapped                         -      0        -                   790000 0        790000
not wrapped                     850000 30000    850000              740000 30000    740000
a 1.3 s inner fuse, alive       30000  0                            1310000 0
the same, gone                  20000  0                            1320000 0
```

A name that holds `buildbox-fuse` goes to the fuse figure of its view, as casd's does since `UX-2752`; what else runs under a fuse
is followed, and what a fuse reaped unread is a row of the bound beside its own. A tick over eight fuses of twelve threads costs
0.68 ms of CPU, 0.24-0.26 on main, ten times a second.

### Mutations verified red and reverted (7)

| mutation | reddened |
|---|---|
| stop at the wrapper | six cells of `test_a_wrapped_fuse_is_in_its_views_figure_or_the_bound_once` |
| fuse by its exact name | its `another name` and `exec` cells |
| a fuse's children listed, not settled | `test_with_one_event_a_tick_it_is_exact` |
| the fuse's bound not written; the reader keeps one row of the two | `test_what_a_fuse_reaped_is_said_once_though_its_read_fails` |
| the fuse's bound not taken from casd's | `test_what_a_fuse_had_reaped_when_first_seen_stays_in_the_bound` |
| a failed fuse read leaves its bound | `test_a_failed_read_leaves_no_bound_until_one_succeeds` |

**Deviation:** a wrapper and its fuse gone within one tick leave the bound too large, as `UX-2752` says; it errs up.
`test_a_fuse_that_starts_later_under_a_wrapped_casd_is_read` held that a fuse's child has no row: it now holds that the child is in the
bound. The renamed fuse of `test_what_was_not_read_is_what_casd_reaped_beyond_its_fuses` took a name without `buildbox-fuse`.
