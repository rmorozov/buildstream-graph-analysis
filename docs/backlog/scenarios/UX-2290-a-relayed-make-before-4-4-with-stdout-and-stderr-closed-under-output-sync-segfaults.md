# UX-2290: a relayed make before 4.4 with stdout and stderr closed, under output sync, segfaults

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), building UX-2063's guard on `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The wrapped `make -f o.mk -j8 -Orecurse`, fds 1 and 2 closed, under a pool of 4 and no preload: the relay drops
`-j8` and hands make `--jobserver-auth=R,W`. Make 4.2.1 ends rc 137 (it grows until the kernel kills it) and make
4.3 rc 139 before any job runs. The same `make -j8 -Orecurse` unwrapped ends rc 0.

```text
plain 4.3, fds 1-2 closed, `make -f o.mk -Orecurse` (no -j):              rc 139
plain 4.3, the same with MAKEFLAGS=" --jobserver-auth=11,12":             rc 139
plain 4.3, the same with " -j2":                                          rc 0
plain 4.2.1, `make -f o.mk -Orecurse` under RLIMIT_AS 2 GiB:              rc -11 (4.4.1: 0)
```

The crash is make's own (output sync with both streams closed and no width); the relay reaches it by dropping the
width make would otherwise run with. J3': a build plain make completes fails under bga.

## Decomposition

surfaces: `relay_main` (`tools/jobserver/client/token.c`), `bga_run_make` (`wrappers/_common.sh`)
input classes: make 4.2.1, 4.3; fds 1 and 2 closed together; `-O` line, target, recurse; relayed, attached
guards: the relayed closed-stdio cells of UX-2063's trust-rule walk
track: judgement - what width a relayed make with no streams may carry without minting

## Required Fix

A relayed make 4.2.1 or 4.3 with fds 1 and 2 closed under `-O` ends as `make -jN -O` would, unwrapped.

## Out of Scope

- make 4.4.1: not affected (rc 0 above).

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`'s relayed cells (4.4.1 only there) widened to 4.2.1 and
4.3 with fds 1+2 closed under -Orecurse end rc 0, peak at most 4, the vault its seed.
