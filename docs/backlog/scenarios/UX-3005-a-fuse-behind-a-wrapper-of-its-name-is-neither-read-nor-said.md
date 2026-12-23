# UX-3005: a buildbox-fuse behind a wrapper of its name is neither read nor said

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 271's breaker, 2026-12-23, pre-existing | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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
