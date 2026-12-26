# UX-2042: the wrapper's value reader, bga_make_mf and bga_keep, is deleted once the gate's readings are in

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1858 | **Found by:** round 213, lane B close brief | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py

## Motivation

`tools/jobserver/client/wrappers/_common.sh` reads a make's value (`bga_make_mf`, `bga_keep`) to name a gateless
capture. UX-1858's readings (4 vCPU CI on push, the 16-core graviton `gate` leg, fdsdk x2) and the fdsdk census are
not taken, so the reader stays until they are.

## Decomposition

surfaces: `tools/jobserver/client/wrappers/_common.sh`
guards: the wrapper row cells; UX-1858's instrument
gap: a value reader kept past the evidence that would retire it
track: mechanical - deletion after the readings are recorded in UX-1858's Outcome

## Decision

```text
Route:     `_common.sh` stops decoding and rewriting a command-line (GNU)MAKEFLAGS assignment: `bga_make_mf` and `bga_keep` go, and make
           gets the word as written. The gate feeds the pool it mints. Two readings stay
           and neither rewrites a word. `bga_mf_args` reads the width the `MAKEFLAGS` assignments leave, for the `-j1` pin (UX-1849), which make 4.2.1 breaks
           under the gate too (peak 4, as plain make), and for a make below a pin, which takes the pin's pool back (`bga_pin_join`): with no auth the gate
           has none to feed from. `bga_as` says that a word MAY give a width: a word of its value could be a `-j`, or make expands it. Such a word beside an option's `-jN`, in a
           make no gate holds, goes to make with the option kept (relayed without it, make would run at the word's width); and a refused auth gives
           way to the live pool behind it (UX-2391). It asks whether the word can matter, not what it says, so a spelling the reader misses is safe.
Rejected:  dropping the `-j1` read too (4.2.1: 1 -> 4 jobs); keeping the reader for gateless makes alone (every row below stays open, and the text
           must be decoded before the probe is asked); decoding more of make's grammar (four breaker passes, a new hole each)
Files:     tools/jobserver/client/wrappers/_common.sh; docs/guides/jobserver.md; docs/design/jobserver-protocol.md;
           tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py;
           tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py; tests/unit/test_a_make_read_as_j1_runs_one_job.py;
           tests/unit/test_a_makeflags_word_never_widens_an_ungated_make.py
Guard:     the assignment is handed on as written; the pin cells of UX-1849, on 4.2.1, 4.3 and 4.4.1, relayed and gated
Mutation:  the pin read dropped; `+=` read as `=`; `bga_pin_join` without `bga_mf_args`; `bga_as` from a width read instead of a word present (breaker pass 1); the live pool not searched for; the word rewritten again; any MAKEFLAGS word counted as a width (breaker pass 2)
Class:     product (R4)
Invariant: with the gate acting, jobs at once and make's own behaviour are plain make's under the pool, but for the `-j1` pin, which stays serial.
           With no gate a make with an assignment runs as plain make does, never wider: its own pool stands beside ours, and the report names it (UX-1859's rules)
Proof:     "may the word go to make untouched" -> nothing is decided from it; what holds the width is jsgate.so in the make that reads it
           "is this make pinned" -> the caller's own argv, which nothing else writes, read in the wrapper's process before exec
Split:     one track, the session
Question:  may a gateless capture go from held to named? (the owner's, below)
```

## Required Fix

Delete `bga_make_mf` and `bga_keep` from `tools/jobserver/client/wrappers/_common.sh` once UX-1858's readings and
the fdsdk census are recorded.

Question for the owner, in this row: may a gateless capture go from held to named at element level?

## Out of Scope

Out of scope: the readings themselves (UX-1858); the owner's answer to the question above.

## Acceptance Test

`grep -n 'bga_make_mf\|bga_keep' tools/jobserver/client/wrappers/_common.sh` prints nothing, and
`python3 -m pytest tests/unit/test_a_wrapper_row_names_the_fifo_it_read.py -q` passes. Mutation: restore `bga_keep`
and the grep prints its line (red).

## Outcome (round 326, 2026-12-26)

**The readings it waited for.** `UX-1858` is closed. Its two freedesktop-sdk captures ran with the gate staged; no make in them minted a pool, and no element log (180 a run) shows a
`MAKEFLAGS` word on a make command line, nor do 254 of an earlier capture.

**Deleted.** `bga_make_mf`, `bga_keep` and every rewrite of a word. What stays in `_common.sh` reads and rewrites nothing.

**Measured** by the most jobs at once, base / new / plain make, a pool of 4, ten jobs, make 4.2.1, 4.3 and 4.4.1, 16 commands. Plain is 4.4.1's: an older one stops on a `fifo:` auth
where no option gives a `-j`. With the gate only a bare `MAKEFLAGS=-j` moved (4 / 10 / 10,
report-only by the owner's word of 2026-12-11). With no gate:

```text
command                          make         base  new  plain
make MAKEFLAGS=-j8               4.3, 4.4.1   4     8    8       held -> a pool of its own, named in the report
make MAKEFLAGS=-j8, $(MAKE)      all          1     8    8       the same, below
make -j3 MAKEFLAGS=-j$(N) N=8    4.3, 4.4.1   8     3    3       better
make -j8 MAKEFLAGS=-j1           all          4     8    8       the word may give a width, so no relay
make MAKEFLAGS='$(J) -j8' J=-n   all          4     0    0       a dry run stays one (UX-1852)
```

| mutation of `_common.sh` | reddened |
|---|---|
| the `-j1` read dropped | the pin's spellings, 10 failed |
| `+=` read as `=`; `=` read as `+=` | the pin read, 4 and 2 failed |
| a make below a pin not joined | the assignment below the pin, 3 failed |
| the ungated option relayed without its `-jN` | the options' width, 30 failed |
| that decided on the width read, not on `bga_as` | the options' width, 14 failed |
| a bare `-j` handed on too | the bare `-j`, 1 failed |
| no search for the live pool | the refused auth, 3 failed |
| any MAKEFLAGS word counted; jobserver words counted | the relay kept, 26 and 5 failed |
| a letter make does not know ends the word | the options' width and the table, 23 failed |
| past `--` read as switches; `--` ends an appended value, or is taken by `--trace`, or never by an option | the table, 3, 4, 3 and 4 failed |
| a first word gets no dash | the table, 8 failed |
| an option's own value noted; words past `--` not noted | the pin read, 2 and 4 failed |
| the appends joined by copying | the linear read, 2 failed |

**Cases of the old rows read here** (joined into `UX-1848` and `UX-3765` by round 325). Gone with the reader: `UX-1840`, `UX-1841`, `UX-1852`. No wider than plain make in the spellings tried: `UX-1711`,
`UX-1847`, `UX-1851`. Left where no gate loads: `UX-1710`, `UX-1843`, `UX-1846`. Not read: `UX-3663`.

**`UX-1844` stays open.** Under a pool of 4, a recipe's `$(MAKE) -j6` below the make in the first column, base / new / plain, the same on 4.2.1, 4.3 and 4.4.1:

```text
make MAKEFLAGS=-j3         gate 6/6/6   no gate 6/6/6 (plain: 4.4.1's)
make -j3 MAKEFLAGS=-k      gate 6/6/6   no gate 6/6/6
make -j3                   gate 3/3/3   no gate 3/3/6
```

The wrapper's rewrite was not the cause: the user's own override hides the auth, and with no auth named the gate feeds the sub-make nothing.

**Seen beside it:** `UX-3783`, two commands past the pool with the gate loaded, the same before and after.

## Attacks

### Pass 1, on b3124aa96 (round 326)

new Highs: 2. Pool of 4, peaks as base / new / plain make:

1. **High**, no gate: `-j3 'MAKEFLAGS =-j8'` 3/8/3 on 4.3 and 4.4.1, and four more spellings the reader missed; `-j3 MAKEFLAGS=-j9999999999` hung. *Answer:* `bga_as`, the
   word's presence, decides. The words base could not read either (`-j$(N)`, 8/8/3) are now 3 as well.
2. **High**, gate on: a refused last auth with `MAKEFLAGS=-j8` left the live pool, 4/8/4. *Answer:* `bga_as` opens the UX-2391 search.
3. Medium: the read was quadratic in the number of `+=` words. *Answer:* the two-level buffer; 4,000 against 16,000 words is guarded.
4. Medium: `-j MAKEFLAGS=-j2` runs at 2, base 4, plain 10. *Kept:* narrower than plain, never wider.
5. Medium: the pin missed a blank before the operator or the name. *Answer:* `bga_mf_note` takes the name without them.
6. Medium: with no gate `MAKEFLAGS=-j70000` hangs, as plain make does. *Kept:* the owner's question covers it.
7. Medium: 4.2.1 below a pin, no gate, `MAKEFLAGS=-j2` reads 2/4/1, inside the pool. *Kept.*
8. Low: `-I MAKEFLAGS=-j1`, an option's own value, was read as a pin. *Answer:* the scan's word state leaves it out.

UX-1859's four pass-1 Highs replayed: the wide mint and the exposed option are closed, the bare `-j` and the ungated 4 to 8 are the known ones.

### Pass 2, on aa4eaad5f

new Highs: 0. Both Highs of pass 1 are closed, on all three makes.

1. Medium, no gate: a word that sets no width cost a make its relay: `$(MAKE) -j8 MAKEFLAGS="$(MAKEFLAGS)"` 4/10/10 and `-j8 AM_MAKEFLAGS=-j4` 4/8/8. *Answer:*
   `bga_mf_may` reads the value's words (`--jobserver-*`, `-I/usr/java`, another variable's name are none), with a table of both kinds in the guard.
2. Medium: such a word sent a make with a refused auth to the live pool, 1/4/1. *Answer:* the same change; a word that may give a width still does.
3. Low: a `$` in a long value was matched in quadratic time in dash. *Answer:* only the name is matched.
4. Low, not fixed: a value ending in tens of thousands of backslashes is quadratic (100,000 in bash over 12 s); `MAKEFLAGS=-j1 'MAKEFLAGS!=echo -k'` stays a pin, as before.

Seen there, older, with no gate, 4.3 and 4.4.1: a `MAKEFLAGS=-j8` that reaches a `make -j3` through the environment's MAKEFLAGS, past its `--`, reads 8 against plain make's 3 (`UX-1848`'s kind).

### Review, on 692dbe8d8

A verifier on a fresh context held it. No gate, base / new / plain:

1. **High:** `-j3 MAKEFLAGS=-hj8`, `-k,j8`, `-k=j8` 3/8/3 on 4.3 and 4.4.1: make ignores a letter it does not know and reads on to the `j`. *Answer:* `bga_mf_may` names what
   takes a `j` as its value and counts the rest.
   Random values against the real makes then found four more shapes (a newline, a first `x`), fixed. The run is a guard now, 120 values a make by default, red on this High's code:

```text
$ BGA_MAKEFLAGS_VALUES=2000 BGA_MAKEFLAGS_SEED=11 pytest -s tests/unit/test_a_makeflags_word_never_widens_an_ungated_make.py -k random
make 4.3: 2250 values, 418 wide, 0 missed
make 4.4.1: 2250 values, 416 wide, 0 missed
```

2. Medium: `MAKEFLAGS="$(MAKEFLAGS)"` below `make -j6 "CFLAGS=-O2 -g"` still lost its relay to an escaped blank. *Answer:* past `--` only a `$`, `MAKEFLAGS` or another escape counts.
3. Medium: `-j2000000 MAKEFLAGS=-j2` hangs, as plain make does, where base relayed it. *Kept*, as pass 1's 6; the line that said "relayed" is said only by a relay now.
4. Medium: the `unlimited` clause and the letters had no guard. *Answer:* a bare `-j` cell and 21 words in the table.
5. Older, closed here: a newline before the name, and `GNUMAKEFLAGS?=-j8`, 8/8/3. The protocol and the guide now name both cases.

### Pass 3, on 8bf1560db

new Highs: 0. Base / new / plain, no gate:

1. Medium: `$(MAKE) -j8 MAKEFLAGS="$(MAKEFLAGS)"` below `make --no-print-directory "CFLAGS=-O2 -g"` still lost its relay, 10/10/10. *Answer:* the three long options make itself writes
   before `--` take no word.
2. Medium: `-j3 MAKEFLAGS=-I 'MAKEFLAGS+=-- -j8'` 8/8/3: `-I` takes the `--`. *Answer:* a `--` ends no `+=` value.
3. Low: 100,000 leading newlines took 3.3 s in dash. *Answer:* a value that starts so counts as one that may give a width.
4. Older: with the gate, `$(MAKE) -j8 MAKEFLAGS="$(MAKEFLAGS)"` runs 10 under a pool of 4 on 4.4.1, before and after. `UX-1844`'s kind, handed to its design.

### CI, on 2b3104958

`UX-1850`'s guard went red: with no gate `make MAKEFLAGS=-j1000000` was relayed and now hangs, as plain make does (4.3 and 4.4.1; from about 65,536, the pipe make fills). With
the gate it peaks at 4 as before, but a `$(MAKE)` below it, 1 on main, hangs too, as in plain make. *Kept*, like pass 1's 6: the word is make's to read, and the sub-make is
`UX-1844`'s. The guard's cell now runs with the gate.
