# UX-2291: a relayed make 4.4 with stdout and stderr closed under recursive output sync mints

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`), 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The wrapped `make -f o.mk -j8 -Orecurse`, no preload, fds 1 and 2 both closed, pool of 4 (three bytes): two
sub-makes `-j8` of six 0.4 s jobs peak 12 on `+` lines and on plain lines. Open stdio, or one of the two closed, or
no `-O`, or `-Otarget`: peak 4. J1: the pool is exceeded.

```text
relayed 4.4.1, top -j8 -Orecurse, fds 1+2 closed:   plus peak 12, plain peak 12 (12 jobs, rc 0, vault 3/3)
the same, fds 0 | 1 | 2 closed alone:               peak 4
```

Make 4.4 open()s the relay's `fifo:` auth onto its lowest free fd, fd 1, and -Orecurse then treats that fd as the
sync stream. The first answer (hand a pair whenever a stdio is closed) fixed the `+` cell and put every plain line of
every closed-stdio make on `-2,-2`, where its -j8 mints (peak 12, breaker); it was reverted in UX-2063.

## Decomposition

surfaces: `relay_main` (`tools/jobserver/client/token.c`), `bga_run_make` (`wrappers/_common.sh`)
input classes: `+` and plain lines; fds 1+2 closed; -Orecurse; 4.4.1
guards: UX-2063's relayed cells
track: judgement - fill fds 1-2 for the relayed make (as jsgate does) or offer the pair only to `+` lines

## Required Fix

A relayed 4.4.1 under -Orecurse with fds 1 and 2 closed peaks at most 4 on `+` and plain lines, with the other 14 relayed cells unchanged.

## Out of Scope

- 4.2.1 and 4.3 with fds 1+2 closed: `UX-2290`.

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the two cells `RELAYED` leaves out end peak at most 4, rc 0, the vault its seed.
