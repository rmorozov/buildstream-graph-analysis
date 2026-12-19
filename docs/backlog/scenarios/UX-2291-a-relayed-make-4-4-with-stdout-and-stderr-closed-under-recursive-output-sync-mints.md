# UX-2291: a relayed make 4.4 with stdout and stderr closed under recursive output sync mints

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), the breaker's pass on UX-2063 (`08c9cfbf4`), 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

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

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`: the relayed walk's 4.4.1 -Orecurse fds 1+2 cells, `+` and
plain lines (the two the old `RELAYED` left out), end peak at most 4, rc 0, the vault its seed; the relayed talk cells
(fds 0+1, 0+2, 1+2, 0+1+2) too.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — a relayed 4.4.1 with fds 1+2 closed under -Orecurse peaks 12; make 4.4 opens the relay's `fifo:`
read end then write end onto its two lowest free fds, so with two of 0-2 closed the write end sits on stdio.

### The gap, measured

At b9c799cbc (token.c, wrappers/_common.sh at base), this commit's test file, `-k "2] or no_width" --tb=line`:

```text
(('relay', '4.4.1', '+', ('-Orecurse',), (1, 2)), 0, 12, 12, [43, 43, 43], '')     rc, peak, ran, vault
(('relay', '4.4.1', '', ('-Orecurse',), (1, 2)), 0, 12, 12, [43, 43, 43], '')
(('relay', '4.4.1', '+', (), (0, 2)), 0, 9, 12, [43, 43, 43], '')                  talk cells
(('relay', '4.4.1', '+', (), (1, 2)), 0, 12, 12, [43, 43, 43], '')
(('relay', '4.4.1', '+', (), (0, 1, 2)), 0, 12, 12, [43, 43, 43], '')
16 failed, 49 passed in 34.14s
```

### After

token.c `stdio_hold()` in relay_main's child: with two or more of fds 0-2 closed, all but one get an inherited
/dev/null the wrong way round (0 write-only, 1-2 read-only), fd 1 (else 2) left closed; the read end may take it, the
write end lands above 2. `python3 -m pytest -n 3 -q tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`:

```text
110 passed in 52.04s
```

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| (4) | `stdio_hold` returns before it fills | 17 failed, 93 passed: the 16 above plus talk 4.4.1 fds 0+1 |
| (4b) | keeps fd 0 instead of fd 1 (`keep = closed & 1 ? 1 : ...`) | 6 failed, 104 passed: talk 4.2.1/4.3/4.4.1 fds 0+1 and 0+1+2 (fd 1 read-only: make's own lines rc 2) |
| (4c) | fill a closed fd the pair names (`~named` dropped) | 3 failed: `as --hold`, ` -j --jobserver-auth=3,2`, fds 1+2: rc 2, pipe drained |
| (4d) | a dead `x` or `1,2` word ahead of the live one names all three | 2 failed: 4.4.1 -Orecurse fds 1+2, peak 12, text in the vault |

Codex on #436 (P2): stdio_hold filled fd 2 under a `3,2` pair, so make took tokens it could not give back. A closed
fd MAKEFLAGS' last auth word names as a pair now stays closed (`stdio_named`). Counting every word (42e4e77e2) let a
dead `x` or `1,2` ahead of the live word turn the hold off: 4.4.1 peak 12, make's text in the vault (breaker). 395
passed; getopt spellings of the option filed as UX-2393.

Talk 4.4.1 fds 0+1 passed once on base (16 vs 17 failed): its gap is timing-dependent; fds 0+2, 1+2, 0+1+2 are not.

### Deviation from the Required Fix

None. Relayed 4.4.1's plain line under -Otarget with fds 1+2 closed now runs whole (rc 0, 12 jobs) where plain make
ends rc 2: the read-only fd 2 enables sync, UX-2390's class.
