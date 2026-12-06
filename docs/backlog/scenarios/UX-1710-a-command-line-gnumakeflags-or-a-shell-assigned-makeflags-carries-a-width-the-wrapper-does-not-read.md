# UX-1710: a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width the wrapper does not read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1632` | **Found by:** UX-1632's track, 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1632` reads a command-line `MAKEFLAGS=`, `+=`, `:=`, `::=` and `:::=`. make 4.4.1 reads two more spellings
`bga_make_scan` and `pool_escapes.jobs_word` pass as plain words: `GNUMAKEFLAGS=-j8`, and `MAKEFLAGS!=echo -j8`,
whose value is a shell command's output, and `MAKEFLAGS?=-j8`, read when nothing is inherited.

```text
probe2.py (UX-1632's scratch), make 4.4.1, 12 sleeping jobs, peak at once:
GNUMAKEFLAGS=-j8 8 (MAKEFLAGS a recipe sees: " -j8 --jobserver-auth=fifo:/tmp/GMfifo1861 -- GNUMAKEFLAGS=-j8")
MAKEFLAGS!=echo -j8 8
MAKEFLAGS?=-j8 8 with no MAKEFLAGS inherited (verifier, round 194); under a FIFO pool make 4.4.1 segfaults (rc -11) on it
```

## Decomposition

surfaces: `bga_make_mf` in `tools/jobserver/client/wrappers/_common.sh`; `jobs_word` in
`tools/native_trace/pool_escapes.py`
guards: none yet
gap: no `ASSIGNED` row in `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` names either spelling
track: judgement (how GNUMAKEFLAGS merges with MAKEFLAGS; whether a `!=` assignment is relayed, refused or said)

## Required Fix

A width make 4.4.1 reads from a command-line `GNUMAKEFLAGS=` is read and relayed as `UX-1632`'s are; a `!=` assignment
is left to make and said on stderr.

## Out of Scope

The five spellings `UX-1632` reads.

## Acceptance Test

`make GNUMAKEFLAGS=-j8 all` under a FIFO pool of 4 peaks at most 4 with every row the relay's, read in
`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the GNUMAKEFLAGS branch dropped (red).

## Outcome

## Outcome (round 203, 2026-12-05) — 🟢 Done

**Premise:** held, and wider: GNUMAKEFLAGS is a fold of its own, read before MAKEFLAGS.

### The gap, measured

```text
probe.py (scratch), make 4.4.1, inherited MAKEFLAGS=" --jobserver-auth=fifo:F", a recipe printing $(MAKEFLAGS)
GNUMAKEFLAGS=-j8 / j8 / +=-j8 / :=-j8 / ?=-j8 / !=echo -j8   "-j8 forced in makefile: resetting jobserver mode."
-j3 GNUMAKEFLAGS=-j8                                          "-j3 forced in submake" (the option wins)
GNUMAKEFLAGS=-j8 MAKEFLAGS=-j5 (either order) -> 5; MAKEFLAGS=-k -> 8; MAKEFLAGS=-j0 -> 8; MAKEFLAGS=-j -> unlimited
GNUMAKEFLAGS=-- -j8                                           no -j
GNUMAKEFLAGS=-j8 in the environment                           -j8 beside the same fifo, no reset: a client
MAKEFLAGS+=j8 under " AUTH"                                    no -j (the inherited flags come first)
```

### After

`bga_make_mf` reads GNUMAKEFLAGS as a second fold (`bga_fold_swap`); the width is an option's -j, else MAKEFLAGS',
else GNUMAKEFLAGS', else the last a dropped -j left its fold at; `?=` is read as setting GNUMAKEFLAGS. `!=` on
either name is named on stderr and relayed (`UX-1711`'s branch). `+=` on MAKEFLAGS appends to the inherited flags, so a word it adds
is not read first; `pool_escapes.jobs_word` reads the same, `inherited=True` by default.

```text
test_a_makes_own_width_is_a_ceiling_inside_the_pool.py -k "read_and_dropped or left_to_make or
ceiling_inside_the_pool or cannot_read or spelling" -n 8: 273 passed in 93.71s
make GNUMAKEFLAGS=-j8 all, FIFO pool of 4: peak <= 4, every row the relay's at width 8
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | the GNUMAKEFLAGS branch dropped | 2 of `read_and_dropped or ceiling_inside_the_pool` (the GNUMAKEFLAGS rows) |
| A2 | the `!=` branch dropped | 2 of `left_to_make or cannot_read` (the `!=` rows) |
| A3 | `+=` read with no inherited flags before it | 1 of `read_and_dropped` (`MAKEFLAGS+=j8`) |

### The breaker on the fix, round 203

Five findings at aa0ad924e, each reproduced, each now an `ASSIGNED` row read the same by `jobs_word`:
`GNUMAKEFLAGS=-j8 GNUMAKEFLAGS?=-k` left the pool (`?=` over a set word; now `bga_hset`), `\nMAKEFLAGS=-j8` too
(make skips every isspace byte; now `[[:space:]]`), `GNUMAKEFLAGS?=` twice and GNUMAKEFLAGS' `+=` past `--` read
the wrong width. The strip of leading blanks, run on every `=` word and on the inherited MAKEFLAGS, was x16 per 4x
in dash: a word naming neither now returns first, `bga_base` reads one IFS field.

| # | mutation | reddened |
|---|---|---|
| B1-B3 | `bga_hset` dropped; `[ \t]` for `[[:space:]]`; GNUMAKEFLAGS' `+=` resets `--` | 4, 4, 2 of `read_and_dropped` |
| B4-B5 | the `*MAKEFLAGS*` gate dropped; `bga_base`'s strip restored | 1 of `leading_blanks` each |
| B6-B8 | `jobs_word`'s `?=`, `[ \t]*` lead, GNUMAKEFLAGS `--` | 4, 4, 2 of `read_and_dropped` |

The breaker on that fix (c7b7784dc): isspace after the name or the operator (`MAKEFLAGS \v=-j8`,
`MAKEFLAGS+=\v-j8`: peak 8 under a pool of 4) and `GNUMAKEFLAGS=-j3 MAKEFLAGS=\v-- -j8` (relayed 8) are now
`ASSIGNED` rows; `jobs_word` keeps a `+=` value's first word after any earlier word, as the wrapper does. Each fix
undone reddens 6, 6, 6, 6 and 2 of `read_and_dropped`. Over-read after `--`: `UX-1841`; bga_json under a caller's
IFS or later locale: `UX-1842`.

The third pass (4f16c5ece): only a blank ends a name before an isspace run, so `MAKEFLAGS\v=-k` is another
variable and the strip reopened an escape (peak 8); an emptied `+=` is now kept (`MAKEFLAGS+=-`, an empty
`GNUMAKEFLAGS+=`: make rc 0), so `GNUMAKEFLAGS+=-j2 GNUMAKEFLAGS?=-j9` stays 2 (was peak 9) and `MAKEFLAGS+=
MAKEFLAGS+=-j8` no longer segfaults. Undone: 10, 22 and 10 of `read_and_dropped` red.
Passes four to six: dropping an emptied append dodges make 4.3's re-applied -j (peak 9, none/widen) but segfaults
4.4.1 and lets `-t`/`-k` reach sub-makes; it stays `MAKEFLAGS+=-`, two guards run make 4.4.1 (223 argvs; `-t`
through `$(MAKE)`), drop/empty reddens 29/27. Filed: 4.3 `UX-1843`, `UX-1844`; leading blanks (3.30 s) `UX-1840`.
Steward's breaker (7e737b80): a dropped -j led `t` as `-t` past any later `=` word (first word only now). Its pass 2
(b2c9285d) broke the env/`--`/`--help` reading of GNUMAKEFLAGS three ways (N2-N4, N7); it now fails closed, never read
as set before, `?=` always setting (4.3 and 4.2.1 relay narrower). Undone: 4, 4+6, 2 red. `--eval`: `UX-1846`.

### Deviation from the Required Fix

None; GNUMAKEFLAGS in the environment is not read, neither as a width nor as a word before (fail closed).
`tests/quality_reference.json` adopted `tools/native_trace/pool_escapes.py` file_lines 986 -> 1011 -> 1022 -> 1025 (the breaker passes)
(`dev_sizes.py --adopt --force`): the GNUMAKEFLAGS fold and `_assignment`.

```text
make test-touching (63 files, the four rows' tree): 3861 passed, 8 failed, 4 skipped in 366.50s - the 8 were
test_a_linkers_width_is_its_last_word.py reading `bga_t_N` (UX-1713), 143 passed once it reads the store
```
