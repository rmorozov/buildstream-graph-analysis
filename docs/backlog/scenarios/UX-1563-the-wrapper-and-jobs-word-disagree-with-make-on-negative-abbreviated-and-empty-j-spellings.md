# UX-1563: the wrapper and jobs_word disagree with make on negative, abbreviated and empty -j spellings

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1554`, `UX-1559` | **Found by:** breaker on #365's breaker-fix commit b30593ad1, 2026-12-03 (F2, F5, F6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

Three spellings of `-j` take a different width in make than in the wrapper and `jobs_word`, so the pool is not the
ceiling it claims to be.

- **Negative (F2).** make 4.4.1 reads `-j-4294967288`, `--jobs=-4294967288`, `-j-18446744073709551608` and
  `-j-018446744073709551608` as `-j8` (strtoul negation, mod 2^32). The wrapper passes the junk through silently,
  and `jobs_word` returns `'-4294967288'`. Measured (`/mnt/project-files/round-184-breaker/brk185d/sp.py`, FIFO pool
  P=4, adaptive, 8 tools): `-j8` peak 4, relay rows 6; `-j-4294967288` peak 8, rows 0, "resetting jobserver mode";
  `--jobs=-4294967288` peak 8. The negative spelling gets no note; the analyzer does report it
  (`topf/top.py` gives escapes 1, width None).
- **Abbreviation (F5).** make's getopt takes `--what`, `--include`, `--dir`, `--fil`, `--ev`, `--jobserver-a` with
  the next word as its value. make alone: `--what -j8` rc 0, MAKEFLAGS empty; `--include -j8` rc 0, `-I-j8`. The
  wrapper (`sp.py '[["--what","-j8"],["--include","-j8"]]'`) returns rc 2 and drops `-j8`, the option's value. Direct
  make under the FIFO pool (`topf.py "MAKE44 --what -j8"`) gives escapes 1 with no foreign auth.
- **Empty (F6).** `make -j ''` (also `--jobs ''`, `-kj ''`) is rc 2: "the '-j' option requires a positive integer
  argument". The wrapper and `jobs_word` read unlimited, drop `-j`, and the build runs: `sp.py [["-j",""]]` rc 0,
  peak 4. A make that refuses is not run.

Held, from the same run: `diff.py` over 374 argv spellings and 60 clusters agrees with make on all values the
wrapper relays (`UX-1559` is the leading-space case, filed separately).

## Decomposition

surfaces: `bga_make_scan` / `bga_make_jval` (`tools/jobserver/client/wrappers/_common.sh`); `jobs_word` / `_jval`
(`tools/native_trace/pool_escapes.py`); `bga_run_make` (the `*[!0-9]* | 0) bga_make_exec` branch)
guards: the spelling parity sweep in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
gap: no parity row for a negative, an abbreviated long option, or an empty `-j` value
track: judgement (which negative widths make accepts and how a refused one is reported; which abbreviations getopt
resolves and to which long option)

## Required Fix

The wrapper and `jobs_word` read a `-j` value as make does: a negative value wraps as make wraps it, an abbreviated
long option takes its value from the next word exactly as getopt does, and an empty value is refused the way make
refuses it. Every spelling agrees with make on width, and an unrelayable one is reported, not passed silently.

## Out of Scope

Leading whitespace before a width (`UX-1559`); the trace framing (`UX-1564`); the argument-count scaling (`UX-1562`).

## Acceptance Test

`-j-4294967288` under a pool of 4: peak ≤ 4 and relay rows written, or a refusal note; `--what -j8` and `--include -j8`
match make's rc and MAKEFLAGS; `-j ''` is rc 2 in the wrapper as in make. Parity sweep rows for each. Mutation: the
negative-wrap branch dropped in `bga_make_jval` (red).

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — measured on make 4.4.1 (`compat_clients.PINS["make"]`), the ground truth taken.

### The gap, measured

```text
probe.py (scratch), make 4.4.1, the MAKEFLAGS a recipe sees:
-j-4294967288, --jobs=-4294967288, -j-18446744073709551608, -j-018446744073709551608 -> -j8
-j-4294967295 -> -j1   -j-4294967296, -j-0 -> rc 2   -j-18446744073709551617 -> no -j (UINT_MAX)
-j '' / --jobs '' / -kj '' / --jobs= -> rc 2 "the '-j' option requires a positive integer argument"
gap1563.py, bga_make_scan under dash, before (UX-1559's tree):
['-j-4294967288'] rc 0 mw [-4294967288]   ['--what','-j8'] rc 0 mw [8], keeps [--what]
['--include','-j8'] rc 0 mw [8], keeps [--include]   ['-j',''] rc 0 mw [unlimited]   ['-kj',''] rc 0 mw [unlimited]
jobs_word before: ['-j-4294967288'] '-4294967288', ['--what','-j8'] '8', ['-j',''] 'unlimited'
```

The long-option table is make 4.4.1's `--help` plus its three hidden options (jobserver-auth, jobserver-fds,
sync-mutex), 44 names; getopt_long's rule (an exact name, else a prefix whose candidates are one option) was checked
against make on every prefix of every name (`diff2.py`, scratch: 1712 spellings, 0 disagreements where the wrapper
acts; the 4 flagged were its harness passing an empty argument).

### After

```text
gap1563.py after: ['-j-4294967288'] rc 0 mw [8]   ['--what','-j8'] / ['--include','-j8'] rc 0 mw [] (-j8 kept)
['-j',''] ['-kj',''] ['--jobs',''] rc 1 mw []: bga_run_make execs make unchanged, which refuses it (rc 2)
jobs_word after: '8', '', ''
the 63 wrapper-naming files and UX-1562's: 1454 passed, 1 skipped in 433.24s; the two escape files: 27 passed
jobs_word restructured under C901 (NUL for "no word"): those four files 186 passed; diff2.py jobs_word == wrapper 1712/1712
```

A value make refuses (empty, 0, no number, `-junlimited`) ends the scan with status 1 and `bga_run_make` execs the
real make unchanged, so `-j '' -j8` is refused as make refuses it. `jobs_word` returns it as written and stops. A
width wraps mod 2^32 in the shell's 64-bit arithmetic on two 10-digit halves, either sign; past 2^64-1 it is
4294967295, which the past-the-relay note names. A separate word after `-j` is the width only when all digits or empty.

### Mutations verified red and reverted (6)

| # | mutation | reddened |
|---|---|---|
| A1 | the negative-wrap branch (`bga_make_wrap`) dropped from `bga_make_jval` | 7 parity rows (`'4294967288' == '8'`, ...) and the `-j-4294967288` relay build: 8 failed |
| A2 | `bga_make_long`'s prefix branch never matching | 6 abbreviation rows, the every-prefix sweep, the wrapper's `--what`/`--include` rc and MAKEFLAGS: 9 failed |
| A3 | an empty word after `-j` read as no value | 4 empty rows and the wrapper's three `''` rc rows: 7 failed |
| A4 | the positive wrap dropped (`[ "${#bga_mw}" -gt 9 ]` out of `bga_make_jval`) | 6 parity rows, 2 zero-led sweep rows, the `-j4294967304` build: 9 failed |
| A5 | `[ "$bga_lo" -gt 3709551615 ]` -> `-ge` | the `-j-18446744073709551615` row: 1 failed |
| A6 | `bga_lo=1${...}` -> `bga_lo=${...}` (the low half's octal guard) | `-j30064771080`, `-j-30064771064`: 2 failed |

### Deviation from the Required Fix

None. 4.2.1 refuses a negative, a sign and whitespace, which the wrapper reads as 4.4.1 does.

### Verifier hold, answered

A positive width past 2^32 escaped: `['-j4294967304']` under a FIFO pool of 4 peaked 8 with 0 relay rows, make reading
8. It now wraps as a negative does and is relayed; only a width whose wrap stays past 999999 keeps the note, so
`test_a_width_past_the_relay_is_left_to_make_and_said` moved to `-j4295967296` (make reads 1000000) on a stub make,
since make 4.4.1 at a width that wide fills its own pipe and hangs (`probe.py`: `-j1000000` timed out, `-j65536`
ran). Boundary rows at 2^64-1 and 2^64 either sign and at a zero-led low half were added (A5, A6 green before).
`jobs_word` shares the shell's long table (`_MAKE_LONGS`); `_LONG_VALUED` and `_SIGNED` are gone.

```text
wrapcheck.py: dash, bash, jobs_word == model on 14 values (4294967304 -> 8, -18446744073709551616 -> 4294967295, ...)
the ceiling, linear and two escape files: 203 passed in 251.26s; the 63 wrapper-naming files: 1471 passed, 1 skipped
dev_sizes.py --check: sizes ok: 186 file(s)
```

```text
make lint: clean
```
