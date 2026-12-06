# UX-1852: a dropped MAKEFLAGS width adds make's first-word dash before expansion

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker pass 4 on 03327d6b (brk-c15 R2, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass4/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_dropped_makeflags_width_keeps_every_other_word.py`

## Motivation

`make 'MAKEFLAGS=$(J) -j8' J=-n` on main: the wrapper drops `-j8` and writes the value back as `MAKEFLAGS=-$(J)`,
because it applies make's "first word with no `-` is switches" rule before make expands the word. make then reads
`--n`, the dry run is lost, and the recipes run (pass 4, main `b05a49b2`). A backslash-dash first word does the same.

## Decomposition

surfaces: `bga_make_mf` (`_common.sh`)
guards: `$(J)`, `${J}`, `\-n` first words, with and without a literal -j after them, on 4.2.1, 4.3 and 4.4.1
gap: make applies the `-word` rule after expansion
track: judgement — keep a first word that holds `$` or `\` as written, or lead with a lone `-`

## Required Fix

Dropping a -j from a MAKEFLAGS value never changes what its other words mean to make.

## Out of Scope

The GNUMAKEFLAGS spelling, which main does not read (`UX-1851`).

## Acceptance Test

`'MAKEFLAGS=$(J) -j8' J=-n` under a pool of 4: no recipe runs, rc 0. Mutation: the fix undone (red).

## Outcome (round 203, 2026-12-06) — 🟢 Done

**Premise:** held — main wrote `'MAKEFLAGS=$(J) -j8' J=-n` back as `MAKEFLAGS=-$(J)`, and lost F4's dash too.

### The gap, measured

```text
$ git checkout b05a49b2 -- tools/jobserver/client/wrappers/_common.sh   # main's wrapper
$ pytest tests/unit/test_a_dropped_makeflags_width_keeps_every_other_word.py
FAILED [R2] [R2 braces] [a backslash dash] [R2 an append] [F4]   5 failed, 6 passed
I2 recipes 4.3 F4: 8||...[MAKEFLAGS=t X=y]   (original: 6 recipes; main's rewrite: `t` first, 0)
```

Main applied make's "first word with no `-` is switches" rule to the text before make expands it, and wrote the guess
back (`-$(J)`, `-\-n`); where the dropped -j was the first word, `t` became first and read as `-t`.

### After

```text
$ pytest tests/unit/test_a_dropped_makeflags_width_keeps_every_other_word.py    # 4.2.1, 4.3, 4.4.1 under make -j4
11 passed in 1.34s
'MAKEFLAGS=$(J) -j8'  ->  MAKEFLAGS=$(J) -        'MAKEFLAGS=j8 t X=y'  ->  MAKEFLAGS=- t X=y
'MAKEFLAGS=kj8'       ->  MAKEFLAGS=k             'MAKEFLAGS+=-j8'      ->  MAKEFLAGS+=-
```

Each -j token is `-` where it stood and a cluster loses only `j<value>`, so no word moves: the re-lead (`bga_rn`) and
the emptied-append drop are deleted. Per cell and version the guard runs the original line and the rewrite under a real
`make -j4`: no "forced in" line (I1), and the same recipes, rc and sub-make switches less `j` (I2). The architect's
substitute-in-place, track 1 (architecture review 47, §5).

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the fix undone (main's `bga_make_mf`) | R2, R2 braces, a backslash dash, R2 an append, F4: 5 |
| A2 | the first word's `-` kept (no lead strip) | R2, R2 braces, a backslash dash, R2 an append: 4 |
| A3 | a -j deleted, not substituted | a first word, F4, an emptied append: 3 |

### Deviation from the Required Fix

None. Out of scope still: a -j make reads only after expansion (`-j$(N)`, `UX-1711`), GNUMAKEFLAGS (`UX-1710`), and
4.3's inherited -j past any `+=` (`UX-1843`; the guard allows `-j4` there, the pool's own).

```text
ASSIGNED regenerated: 22 rows' rewrite text now `-` in place; widths unchanged
```
