# UX-1632: a command-line MAKEFLAGS assignment carries a width the wrapper does not read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1563` | **Found by:** verifier on UX-1563, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`

## Motivation

make 4.4.1 reads a command-line variable assignment `MAKEFLAGS=-j8` (and `MAKEFLAGS+=-j8`) as its own width, 8.
`bga_make_scan` (`tools/jobserver/client/wrappers/_common.sh`, `bga_make_walk`) reads only options, so the word
passes as a non-option, nothing is relayed, and make runs its own eight beside the pool. Pre-existing: the scan never
read a variable assignment.

```text
verifier on UX-1563 (its scratch test_escape_probe.py), make 4.4.1:
MAKEFLAGS=-j8 / MAKEFLAGS+=-j8 on make's command line -> make's width 8, the wrapper's none
under the pool -> peak 11
```

## Decomposition

surfaces: `bga_make_walk`/`bga_make_word` and `bga_make_refs` in `tools/jobserver/client/wrappers/_common.sh`;
`pool_escapes.jobs_word` in `tools/native_trace/pool_escapes.py`
guards: none yet
gap: no row in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` spells a width as a variable
track: judgement (how make merges a command-line `MAKEFLAGS` with the environment's and the option words, and whether
the wrapper rewrites the assignment or relays and drops its `-j`)

## Required Fix

A width make 4.4.1 reads from a command-line `MAKEFLAGS=` or `MAKEFLAGS+=` assignment is read by the wrapper and
`jobs_word` alike and relayed as a ceiling, as an option-word width is.

## Out of Scope

A width set inside a makefile (`MAKEFLAGS += -j8`), which no argv shows; option spellings (`UX-1563`).

## Acceptance Test

`make MAKEFLAGS=-j8 all` and `make MAKEFLAGS+=-j8 all` under a FIFO pool of 4 peak at most 8 with one relay row each,
read in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the assignment branch dropped
(red).

## Outcome (round 194, 2026-12-04) — 🟢 Done

**Premise:** held — make 4.4.1 (`compat_clients.PINS["make"]`) reads a command-line `MAKEFLAGS=-j8` as its width.

### The gap, measured

```text
probe2.py/probe3.py (scratch), make 4.4.1, 12 sleeping jobs, peak running at once:
MAKEFLAGS=-j8 8   MAKEFLAGS+=-j8 8   MAKEFLAGS:::=-j8 8   "MAKEFLAGS += -j8" 8   MAKEFLAGS=kj8 8   "MAKEFLAGS=k -j8" 8
-j3 MAKEFLAGS=-j8 3   MAKEFLAGS=-j8 -j3 3 (an option's -j wins, either order)   -- MAKEFLAGS=-j8 8
"MAKEFLAGS=-- -j8" 1   "MAKEFLAGS=-j8 -- -j3" 8   "MAKEFLAGS=-j0 -j8" 8 (refused -j warned, skipped)
"MAKEFLAGS=X=1 j8" 1   "MAKEFLAGS=-j8\n-k" 1 (blanks split, newline does not)   MAKEFLAGS=-j8 MAKEFLAGS=-k 1
MAKEFLAGS=-I MAKEFLAGS+=-j8 1 (-I eats it: += reads on)   MAKEFLAGS+= (empty) -> rc 139, make segfaults
under a FIFO pool of 4 through the wrapper, before: MAKEFLAGS=-j8 peak 8, MAKEFLAGS+=-j8 peak 11, 0 relay rows
```

An assignment's value is decoded as switches: split on blanks, a first word with no `-` and no `=` read as `-word`,
a refused `-j` skipped, `--` ending it; `=` restarts the value and `+=` reads on. The scan read none of it.

### After

```text
test_a_command_line_makeflags_width_is_read_and_dropped: 21 spellings x dash, bash, and jobs_word, as measured above
test_a_command_line_makeflags_width_is_a_ceiling_inside_the_pool[MAKEFLAGS=-j8, MAKEFLAGS+=-j8]: peak <= 4,
  no "resetting jobserver mode", every row the relay's at width 8, the vault's 3 bytes back
the 7 files naming pool_escapes or bga_make_scan: 317 passed in 167.90s
```

`bga_make_mf` reads each assignment (an option's value excepted, past `--` too) into a running width that an option's
`-j` beats, and rewrites it less its `-j` words into `bga_mfa_<i>`, which `bga_make_refs` prints; an append left
empty is not passed. `jobs_word` folds the same values.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | `bga_make_mf` returns at once (the assignment branch dropped) | 2 relay builds (peak 8, 11) and 26 scan rows: 28 failed |
| A2 | `jobs_word` reads no assignment (`assigned[:0]`) | 26 rows, the shell's agreeing: 26 failed |

### Breaker, answered

| finding | answer |
|---|---|
| `MAKEFLAGS=-j8 n` relayed as `MAKEFLAGS=n`, read as `-n`: every recipe a dry run | a value's first word is read as `-word` whichever assignment brings it, and a rewrite whose front was dropped leads with a lone `-` (make 4.4.1: `MAKEFLAGS=- n` runs, `- -j8` reads 8); `test_a_dropped_width_promotes_no_word_to_a_switch`, red with the `-` lead dropped (2 failed) |
| `MAKEFLAGS=` then `+=j8`, ` MAKEFLAGS=-j8`: read by make, not by the scan | read now (5 `ASSIGNED` rows) |
| bash 15x on 32000 words past `--` (`eval` of `${i}` each) | `bga_make_rest` shifts once and loops `for`; `test_32000_words_past_a_double_dash_are_read_inside_their_bound`, the `eval` restored: 0.98 -> 11.68 s, red |
| a value make expands (`$(N)`, `\8`), and `+=` past an inherited `--` | not read: `UX-1711` |
| verifier: `MAKEFLAGS+=j8` alone, `MAKEFLAGS=-j -j0`, `=-j2 -- k` then `+=-j3` (make: 8, unlimited, 3) | read as make does (3 rows); the bare-`-j` and `--` reset lines each restored: 2 failed |
| verifier: `?=` unfiled | named in `UX-1710` |

`tests/quality_reference.json` adopted `tools/native_trace/pool_escapes.py` file_lines 959 -> 986 (`dev_sizes.py --adopt --force`).
A lone `MAKEFLAGS+=-j8` is not passed at all, so make's children get the MAKEFLAGS make builds, as with no assignment.

### Deviation from the Required Fix

`MAKEFLAGS=` keeps its operator: make's children see the rewritten literal value and lose the relay's auth, as
they lose the parent's under bare make; `+=` keeps it. `GNUMAKEFLAGS=`, `?=` and `!=` are not read (UX-1710); nor a value make expands (UX-1711).
