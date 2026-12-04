# UX-1559: a -j width with leading whitespace is read by make but neither relayed by the wrapper nor read by jobs_word

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1543`, `UX-1554` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (F3) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`, `tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py`

## Motivation

make 4.4.1 reads `-j`'s value with `strtoul`, which skips leading whitespace: `-j' 8'`, `--jobs=' +08'`,
`-j'\t4'` and `-j'\n4'` all run 8 or 4 wide. `bga_make_scan` (`tools/jobserver/client/wrappers/_common.sh:728`,
`:745`) and `jobs_word` (`tools/native_trace/pool_escapes.py:149-150`) take only `[+]digits`, so the wrapper does
not relay the width and the classifier does not read it. Pre-existing in the `UX-1554` base too.

```text
python3 brk185c/sp.py brk185c '[["-j8"],["-j 8"],["--jobs= +08"]]'   (FIFO pool P=4, adaptive, 8 tools)
-j8: peak 4 relay rows 6 | '-j 8': peak 8 rows 0 "-j8 forced in submake: resetting jobserver mode" | ' +08': peak 8 rows 0
argv_measure.py repro "'-j 8'": escape width None, width_used 8 (observed), tools at once 8
```

## Decomposition

surfaces: `bga_make_scan`/`bga_make_jval` in `_common.sh`; `jobs_word`/`_jval` in `pool_escapes.py`
guards: the spelling parity sweep in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`
gap: whitespace before a `-j` width
track: judgement (which whitespace `strtoul` skips under make's locale, and whether a separate word `' 8'` is one)

## Required Fix

The wrapper and `jobs_word` read a width as make's `strtoul` does — leading whitespace, then a sign, then digits —
and agree on every spelling; a relayed width is relayed whatever its spelling.

## Out of Scope

Widths make itself rejects; the `UX-1554` framing.

## Acceptance Test

`-j' 8'` and `--jobs=' +08'` under a pool of 4: peak ≤ 4, relay rows written; parity sweep rows for each
whitespace spelling. Mutation: the wrapper's whitespace skip dropped (red).

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — make 4.4.1 skips the six C-locale spaces before a width; the wrapper and `jobs_word` did not.

### The gap, measured

```text
probe.py (scratch) on make 4.4.1, the MAKEFLAGS a recipe sees:
'-j 8' -> -j8   '-j\t4' '-j\n4' '-j\v4' '-j\f4' '-j\r4' -> -j4   '--jobs= +08' -> -j8   ['-j', ' 8'] -> -j (unlimited)
'-j 8 ' '-j\x1c8' '-j\xa08' '-j- 8' -> rc 2
jobs_word before: ['-j 8'] ' 8', ['--jobs= +08'] ' +08', ['-j\t4'] '\t4'; width() None for each
the ceiling test with the wrapper's skip dropped: -j' 8' and --jobs=' +08' peak 8 under a pool of 4; 8 parity rows red
```

A separate word `' 8'` is not the width (make's next-word rule is all digits), so only an attached value is read.

### After

```text
jobs_word after: ['-j 8'] '8', ['--jobs= +08'] '8', ['-j\t4'] '4'
test_a_width_after_whitespace_is_read_as_make_reads_it: 12 rows, make 4.4.1, the wrapper and jobs_word agree
test_a_width_after_whitespace_is_relayed_like_its_number: peak <= 4, relay rows balanced at width 8 (2 rows)
the ceiling file and UX-1562's file: 128 passed in 195.91s
```

`bga_make_jval` reads each value as strtoul: whitespace (one IFS split on the six characters, `bga_make_ws`), a `+`,
digits; anything else is left as written for make to refuse. `jobs_word` reads it with the same character set.

### Verifier hold, answered

The first close forked `IFS=$(printf ...)` per whitespace-led value: the verifier measured `-j\v8` x 8000 at 32.1 s
in bash, and dash 32000 at 22.5 s against 0.43 s for `-j8`; an unset IFS came back as `IFS=""`. Now the six
characters are made once per process, as `bga_rsp` makes its own (`bga_spec`), and `bga_ifs_keep`/`bga_ifs_back`
give an unset IFS back unset. 32000 args, best of 3 (scratch `bench10.py`): `-j8` dash 0.28 s, bash 2.56 s; `-j\v8`
dash 0.54 s, bash 4.09 s; `-j \t8` dash 0.50 s, bash 3.86 s. The linear guard reads all three words; its args bound
went from 5/15 s to 2/8 s.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the wrapper's whitespace skip (`[[:space:]]*) bga_make_ws`) dropped | 8 parity rows (`' 8' == '8'`, ...) and both relay builds (`8 <= 4`): 10 failed |
| A2 | the whitespace set made per word again (`if :; then bga_ws=$(printf ...)`) | the 32000 `-j\v8` and `-j \t8` bounds, dash past 2 s and bash past 8 s: 4 failed |
| A3 | `bga_ifs_back` as a bare `IFS=$bga_ifs` | `test_the_scan_gives_back_the_callers_ifs`, unset under dash and bash: 2 failed |

### Deviation from the Required Fix

None. 4.2.1 refuses `-j' 8'` (its width is all digits); the wrapper reads it as 4.4.1 does, the ground truth taken.

```text
make lint: clean
```
