# UX-3661: a relayed make splits a MAKEFLAGS value that spells a switch

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 313's breaker, 2026-12-25, pre-existing (`358db8101`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relayed_makes_flags_keep_every_byte.py`

## Motivation

A blank inside a MAKEFLAGS value is written `\ `. The wrapper splits there when it writes the relay's auth, so part of a value goes as a switch would.
`make -j4 --eval='X=ninja -j3'` whose recipe runs `$(MAKE) -j8`, make 4.4.1 (4.3 and 4.2.1 alike), rc 0:

```text
no pool   X=ninja -j3
relayed   X=ninja --jobserver-auth=fifo:/proc/self/fd/700
gated     X=ninja -j3
```

A newline in the value is lost too: `--eval=$'X=1 2\nX+=3'` reads `X=3` for `1 2 3`. The gate leaves MAKEFLAGS alone, so only a make it is not loaded in
is relayed so. `UX-1849` fixed the `-j1` path.

## Decomposition

surfaces: `bga_auth_word`, `bga_fifo_pair`, `bga_mf_split` and the auth loop of `bga_run_make` (`_common.sh`)
inputs: `\ -j3`, `\ --jobserver-auth=3,4`, `\ --\ `, a tab, a newline; each on 4.2.1, 4.3 and 4.4.1, relayed
gap: four readers split on every blank, one (`bga_word_starts`) on make's
track: mechanical — read each word's start through `bga_word_starts`

## Decision

```text
Route:     one reader of a word's start: make's own (`next_token` and `find_char_unquote`): a space or a tab that no backslash escapes. A newline
           is a byte of its word. `_common.sh` cuts the auth words out of the text and leaves every other byte where it was, instead of joining
           the split words again; `trust.h` has the same rule once for `token.c` and `jsgate.c` (its pair for a make before 4.4), and `hook.c`
           follows it, so the raw log's `jsauth=` is the pool the client reads. An auth with a blank or a newline in it names no pool
Rejected:  the split words escaped and joined again: a tab or two blanks in a value would still become one blank
           the auth handed to make beside MAKEFLAGS: 4.2.1 takes none but from there
Files:     tools/jobserver/client/wrappers/_common.sh
           tools/jobserver/client/token.c
           tools/jobserver/client/trust.h
           tools/jobserver/client/jsgate.c
           tools/native_trace/hook.c
           tests/unit/test_a_make_read_as_j1_runs_one_job.py
           tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py
           tests/unit/test_a_relayed_makes_flags_keep_every_byte.py (new)
Size:      about 150 lines of shell, 20 of C, 100 of tests
Guard:     the new file: the values of `test_a_value_that_spells_a_switch_is_the_callers` below `$(MAKE) -j8`, relayed, on 4.2.1, 4.3 and
           4.4.1; and seeded random MAKEFLAGS against a model of make's split, under dash and bash
Mutation:  the split put back in the shell; the split put back in `token.c`; the backslash not looked at
Class:     product
Invariant: a relayed make reads the MAKEFLAGS its parent wrote, but for the auth words and the width
Proof:     is this a word's start: the count of backslashes before the blank is even, make's own test
           may a value be read as an auth: only text at a word's start before the word `--` is looked at
Question:  none
```

## Attacks

A breaker's pass over the design and its prototype, 2026-12-26: no new High. "Changed" is the design's answer above.

- 13,000 random MAKEFLAGS against a model of make's split, dash and bash, under noglob, nounset, another IFS and bytes that are no UTF-8 - held
- 540 runs beside real make 4.2.1, 4.3 and 4.4.1: the same output and vault - held
- a hand-written MAKEFLAGS that ends in an odd backslash takes the auth into its last word, on main too: accepted, a Low (make never writes one)
- 100 kB of flags as a build has them: 0.37 s at most - held; 100 kB of `\ --jobserver-auth=3,4` in one value under bash: 3.2 s, main 0.04 s: accepted, a Low

## Required Fix

A relayed make's MAKEFLAGS keeps every byte of every value.

## Out of Scope

The command line's own assignments (`UX-1841`, `UX-1845`).

## Acceptance Test

The values of `test_a_value_that_spells_a_switch_is_the_callers` below a `$(MAKE) -j8`, relayed: as written. Mutation: the split put back (red).

## Outcome (round 335, 2026-12-26) — 🟢 Done

```text
$ python3 -m pytest -q -n 4 tests/unit/test_a_relayed_makes_flags_keep_every_byte.py
86 passed in 6.22s
$ # mutation: the shell takes an escaped blank for a word's end
8 failed, 78 passed in 7.52s
```

**The gap, measured.** The new file's relayed half on main's `tools/`: `20 failed, 12 passed`.

**The close, measured.** 86 passed. Eleven values below a `$(MAKE) -j8`, relayed and gated, on 4.2.1, 4.3 and 4.4.1: as written, 2 to 4 jobs at once over a pool of 4. 600 random
MAKEFLAGS through the wrapper's functions, dash and bash, read as make's split reads them. 3,000 ` -- ` in one value: 0.04 s in dash, 0.12 s in bash.

| mutation | reds |
|---|---|
| `flag_word` takes an escaped blank for a word's end | 20 of 62 |
| `flag_word` ends a word at a newline | 3 of 68 |
| the hook does; the hook or the client keeps an auth with a blank in it | 1 of 10 each, `test_the_doctor_names_each_refusal.py` |
| the gate cuts an auth out of any value | 6 of 86 |
| the gate cuts none out of an assignment before ` -- ` | 8 of 30, `test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py` |
| the shell takes an escaped blank for a word's end | 8 of 86 |
| a newline ends a word | 2 of 32 |

`test_a_wrapped_make_forks_once_for_its_blank_set.py` held that a newline ends a word. make 4.3 does not take it so (`-k`, a newline, `--`, a newline, `X=1` leaves X unset), and
the file now says so.

**Deviation from the Required Fix.** Wider: the row names the relay; the gate, which has its own splitter, lost the same bytes (`cut_auth` before the make starts, the
pair for a make before 4.4) and is repaired here. An `--eval` that names MAKEFLAGS still loses the auth words inside it, as `UX-3783` needs.
