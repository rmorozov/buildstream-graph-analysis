# UX-1711: a MAKEFLAGS assignment make expands hides a width the wrapper cannot read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1632` | **Found by:** breaker on round 194 (`UX-1632`), 2026-12-04 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`UX-1632` reads a command-line MAKEFLAGS assignment as written. make 4.4.1 expands it first, so a width the text
does not spell still reaches make beside the relay's auth, and make resets the jobserver.

```text
breaker, round 194 (/tmp/claude-0/brk194/e2e.py), make 4.4.1, FIFO pool of 4, the test module's _build:
MAKEFLAGS=-j$(N) N=8 / MAKEFLAGS=$(J) J=-j8 / MAKE$(E)FLAGS=-j8 / MAKEFLAGS=-j\8   peak 8, "resetting jobserver mode", 0 relay rows
-j3 MAKEFLAGS=-j$(N) N=8 / -j3 MAKEFLAGS=-j\8                                    peak 8, 2 relay rows (the option relayed)
MAKEFLAGS+=-j8 under an inherited "-- N=8": make reads no -j (peak 1), the wrapper reads 8 and relays it
```

## Decomposition

surfaces: `bga_make_mf` in `tools/jobserver/client/wrappers/_common.sh`; `jobs_word` in
`tools/native_trace/pool_escapes.py`
guards: none yet
gap: no `ASSIGNED` row holds a `$` or a backslash
track: judgement (an assignment holding `$` or `\` is unknown to the wrapper: leave make alone and say it, refuse
the relay, or pin)

## Required Fix

An assignment whose name or value holds `$` or `\` is never passed beside a relayed auth unread: the wrapper says so
and takes a stated, measured choice; `+=` reads on from the inherited MAKEFLAGS as make does.

## Out of Scope

GNUMAKEFLAGS and `!=` (`UX-1710`).

## Acceptance Test

The five spellings above under a FIFO pool of 4 peak at most 4 or are named on stderr, read in
`tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Mutation: the `$`/`\` branch dropped (red).

## Outcome

## Outcome (round 203, 2026-12-05) — 🟢 Done

**Premise:** held; the `+=` clause did not reproduce.

### The gap, measured

```text
probe.py (scratch), make 4.4.1, inherited " AUTH", no wrapper
MAKEFLAGS=-j$(N) N=8 / MAKE$(E)FLAGS=-j8 / MAKEFLAGS=-j\8 / MAKEFLAGS=-k\ -j8   "-j8 forced in makefile: resetting"
-j3 MAKEFLAGS=-j$(N) N=8 / -j3 MAKEFLAGS!=echo -j8                            "-j3 forced in submake" (option wins)
" AUTH -- N=8" and " -j4 AUTH -- N=8" inherited, MAKEFLAGS+=-j8                  -j8 read, reset (not peak 1)
```

### After

An assignment whose name holds `$` or `\`, or a MAKEFLAGS/GNUMAKEFLAGS value that does, or a `!=` on either, sets
`bga_unread`, and the wrapper says `'<word>' is an assignment make expands or runs: relayed at -j<N>`. Since the
steward's pass 2 it fails closed: N is the width read, or `unlimited` (make joins the pool) where that is none or 1
and no option's -j1 proves serial; never an untouched exec. `jobs_word` answers N, but `UNREAD` for that
fallback: an unread word alone proves no escape (Codex on #392, comment 4813833671).

```text
the five spellings and -j3 beside one, make 4.4.1, FIFO pool of 4: each named on stderr, no relay row, vault whole
UNREAD rows (10), dash and bash: the wrapper and jobs_word agree
```

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the name's `$`/`\` branch dropped | 2 of `left_to_make or cannot_read` (`MAKE$(E)FLAGS=-j8`, dash and bash) |
| A2 | the value's `$`/`\` branch dropped | 4 of `left_to_make or cannot_read` (`-x` stops at the first) |

### The steward's breaker on the catch-up (7e737b80)

`make -j8 '-Ifoo\bar=baz'` peaked 8 under 4 (10/10; main 4): an option's attached value was read as an expanded
assignment. Only a non-option word is now an assignment. The notice took SIGPIPE on a closed stderr (rc -13) and
dash's `echo` read `\c` in the word: it is a subshell's `printf '%s'` now. `jobs_word` reads a `$` value only where
the assignment sets anything (`UX-1845`, Codex). Undone: 4 of `read_and_dropped`; the closed-stderr and notice
guards red; `UX-1845`'s two 10 and 2.

### Fail closed (steward's breaker, pass 2 on b2c9285d)

`make -j8 -l '999$(X)=y'` peaked 8 under 4 (10/10 per cell, N1): `-l` eats a word led by a digit or `.`, the scan
read it as unread and exec'd make untouched. Now relayed at 8. The trade, measured (make 4.4.1, pool of 4):

```text
args                                b2c9285d (untouched)          now (relayed)
-j8 -l 999$(X)=y                    peak 8                        peak 4, relay rows 6
-j3 MAKEFLAGS=-j$(N) N=8            peak 3, own pool (forced)     peak 8, relayed at 3 - UX-1848 (main 8)
MAKEFLAGS=-j$(N) N=8                peak 8                        peak 8 - UX-1848 (main too)
MAKEFLAGS=-j4 A$(B)=1               peak 4, own pool              peak 4, relay rows 6
```

Undone: untouched exec on unread, 5 of `kept_inside_the_pool`; the `unlimited` fallback, 18 of `expands_or_runs`
(shell and `jobs_word` each). Pass 3 (1c80b198): a -j1 read stays serial, an unread `=` value's literal -j is read and
dropped, an unread append is kept verbatim, the lone `-` leads past a `?=` make may not set (M2-M4, `UX-1847`).

### Deviation from the Required Fix

`+=` already read on from the inherited flags in make 4.4.1 as measured; the fix models make's order (inherited
words first, so nothing appended is read first), and the breaker's "peak 1 under -- N=8" did not reproduce.

```text
make test-touching (63 files, the four rows' tree): 3861 passed, 8 failed, 4 skipped in 366.50s - the 8 were
test_a_linkers_width_is_its_last_word.py reading `bga_t_N` (UX-1713), 143 passed once it reads the store
```
