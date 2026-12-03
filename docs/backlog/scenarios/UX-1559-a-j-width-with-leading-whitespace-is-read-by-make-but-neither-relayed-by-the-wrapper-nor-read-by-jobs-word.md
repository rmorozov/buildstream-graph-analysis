# UX-1559: a -j width with leading whitespace is read by make but neither relayed by the wrapper nor read by jobs_word

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1543`, `UX-1554` | **Found by:** breaker on #365 Codex answers, 2026-12-03 (F3) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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

## Outcome
