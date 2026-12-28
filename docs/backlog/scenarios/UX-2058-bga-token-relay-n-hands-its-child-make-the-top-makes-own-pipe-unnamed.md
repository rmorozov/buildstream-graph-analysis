# UX-2058: `bga-token relay N --` hands its child make the top make's own pipe, unnamed

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1910 | **Found by:** round 213 breaker/verifier 2026-12-12 (break-2054 t12; UX-2054's walk) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3766; the guard is that row's

## Motivation

An upstream 4.3 top make at `-j8` mints a pipe and runs `+$BGA_TOKEN relay 4 -- $(MAKE) ...`. Its `pre_child(1)`
makes the pipe inheritable for the relay, and the relay passes it on to its own child make. That child's auth names
the relay's pipe (`--jobserver-auth=6,7`), but its plain jobs also hold the top's pipe: breaker t12 found fds 3 and 4,
and UX-2054's probe found fds 3 and 5, both of pipe inode 6963533, the top's `subpool`. A 4.4.1 top is clean,
because it marks its pool noinherit. UX-2054's walk exempts make's pipe in the three 4.3 `wrap` seeds for this
reason. These seeds are red with and without UX-2054's change. A tool in those jobs can read the top pool directly.

## Decomposition

surfaces: tools/jobserver/client/token.c relay_main (the child's exec setup, near child_flags)
input classes: top make 4.2.1, upstream 4.3, 4.4.1; `relay N --` and `relay N --style fifo --`; child plain line, `+` line
guards: the walk's 4.3 `wrap` seeds with the exemption removed
track: judgement - the relay reads its parent pool through those fds, so it must mark them CLOEXEC before its exec,
not close them

## Required Fix

The relay's child, and every plain job below it, holds no fd of the relay's parent pool. The relay keeps reading that
pool itself.

## Out of Scope

- UX-2057's `/proc/self/fd/700` source, which the relay offers on purpose.
- make's own pipe in a 4.2.1/4.3 sub-make with no relay between (make's behaviour, UX-2054's table).

## Acceptance Test

`python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -q -k wrap` is green with the 4.3
`wrap` exemption (`relayed`) removed. Restoring the inheritable parent-pool fds in the relay reddens the 4.3 `wrap`
seeds.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3766`](UX-3766-a-make-that-passes-alone-fails-or-keeps-our-descriptor-at-the-edges-of-the-gate.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): top make -j8, + line `bga-token relay 4 -- make -f S`; child plain line's fds against the top's pipe. 4.2.1 does it too; 4.4.1 does not.

```text
4.3 top recipe  [(3,'pipe:[68038]'), (4,'pipe:[68038]'), ...]
4.3 child plain [(3,'pipe:[68038]'), (4,'pipe:[68038]'), (900,..), (903,..)]
4.4.1 child plain: no pipe of the top's
```
