# UX-1927: the fifo-pair rewrite forks once per wrapped make to build its blank set

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk398b on #398 `33722626` (2026-12-06, L1); filed 2026-12-08 from the backlog overview | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py, tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py

## Motivation

`bga_fifo_pair` (`tools/jobserver/client/wrappers/_common.sh:1298` on `a9a73860`) runs
`bga_bl="$(printf ' \t\nx')"` before its `--jobserver-auth=fifo:` check, so every wrapped make pays one command
substitution, a fork under dash, even when no fifo auth is present: 11 clones against 10 per wrapped make on dash
(brk398b). `bga_noproc_pair` (`:1336`) repeats the same line. `bga_make_ws` already builds the blank set once per
process (`bga_ws`, `:1260`) because a fork per word made the scan quadratic (round 198).

## Decomposition

surfaces: `bga_fifo_pair`, `bga_noproc_pair` (`_common.sh`)
guards: the clone count of one wrapped make with and without a fifo auth, dash and bash
gap: the blank set is made per call, not per process
track: bounded

## Required Fix

Both functions reuse a blank set made once per process, as `bga_make_ws` does, and `bga_fifo_pair` builds nothing
before its fifo check.

## Decision

Revised after breaker passes 1-3 (H2; L2 in pass 2; two Lows in pass 3). Prototype: laneE/fix6.

```text
Route:     Three mechanisms in the wrapper's prologue:
           - `: "${MAKEFLAGS:=}"` at bga_run_make's top, after BGA_MAKE_DEPTH. No later `$MAKEFLAGS` can stop
             the wrapper under `set -u`, and the variable is not exported.
           - `bga_blanks` makes the blank set once per process (bga_ws, then bga_bl=${bga_ws%???}). bga_fifo_pair
             returns before building anything when there is no `--jobserver-auth=fifo:` word.
           - `bga_mf_split` sets bga_hd and bga_tl from " $MAKEFLAGS", under `local LC_ALL=C` (bash matches
             bytes, not characters). With no blank-delimited `--` it computes no tail. With one, it strips the head
             words off in turn, then sets bga_tl to ` --` and the rest after the separator, byte for byte. A single
             `${m#"$hd"}` is quadratic in the head: on main's fifo->pair path, 4000 head words cost 1.4 s on dash
             and 3.4 s on bash. bga_fifo_pair and bga_noproc_pair (bga_auth_word after UX-2012) call it, and their
             word loops append through bga_buf_* (UX-1668).
Rejected:  - `${MAKEFLAGS:-}` at each site: H2 is that site list going stale.
           - A literal tab in the source.
           - A second cached blank set.
           - `${m#*[$bl]--[$bl]}` for the tail: 13.0 s on dash and 20.7 s on bash at 4000 words, measured.
           - Keeping the original blank before `--`: a tab there becomes a space, which make reads the same.
Files:     tools/jobserver/client/wrappers/_common.sh (bga_run_make's top, bga_make_ws 1257-1262, bga_fifo_pair
             1295-1331, bga_noproc_pair 1334-1351, bga_mf_split new);
             tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py (new);
             tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py (the MAKEFLAGS head)
Size:      55
Guard:     - Clone, clone3, fork and vfork from the wrapper's pid before make's execve, one wrapped `make -j4`, dash
             and bash: 5 with MAKEFLAGS empty (main 6). With a fifo auth: 9 on 4.3 and 7 on 4.4.1, as main.
           - MAKEFLAGS unset, with -j8 and with no -j: rc 0 on dash and bash (main: rc 2 and rc 1).
           - Linear time: a fifo auth on 4.3 after 1000 and 4000 head words, 3 runs averaged. The CPU ratio is
             <= 8 without `--` (fix6: 2.8 dash, 2.8 bash; main: 12.5, 13.0) and <= 8 with ` -- V=x\ y`, on the
             fifo and the refused path (fix6: 4.4 and 4.6 dash, 6.6 and 6.8 bash; fix5 bash 11.1 and 11.6). No
             working strace skips the count.
           - The split against main's formula, 21 MAKEFLAGS values x dash and bash: the same head and tail, except a
             tab before `--` (40 of 42).
Mutation:  - Restore the `$(printf ' \t\nx')` line: 6 clones.
           - Remove the `:=` line: the unset cells give rc 2 and rc 1.
           - Restore `bga_tl=${bga_m#"$bga_hd"}`: ratio 12.8.
           - Drop `local LC_ALL=C`: the bash ratio with `--` reads 11.1 (fix5).
Class:     optimization: one fork per wrapped make with no fifo auth (6 -> 5); the fifo->pair path at 4000 head words
           drops from 1.43 to 0.03 s on dash and from 3.41 to 0.07 s on bash.
Invariant: none; one process's own state.
Proof:     none
Split:     the first commit of track W. With the crash gone, `env -u MAKEFLAGS make -jN` below a pool runs at its own N,
           as `MAKEFLAGS= make -jN` does on main and as plain make does. That is UX-2062's residual, named there.
Question:  none
```

## Out of Scope

Other forks in the wrapper.

## Acceptance Test

`strace -f -e trace=clone,fork,vfork` over one wrapped `make -j4` under dash, no fifo auth: the count falls by one
against `a9a73860`, and with a fifo auth it does not rise. Mutation: restore the `$(printf ...)` line, and the count
guard reds.

## Attacks

Breaker design pass 1 (round 219, base 3ff665c50, laneE/fix2; breakE/NOTES.txt):

- **H2 · High.** `env -u MAKEFLAGS BGA_POOL_REFUSED=1 make -j8` gives rc 2 on dash and rc 1 on bash: bga_auth_word
  read `$MAKEFLAGS` under `set -u`. **Answer:** `: "${MAKEFLAGS:=}"` at bga_run_make's top. Pass 2 measured rc 0 on
  both shells (fix3, fix4); fix5 gives rc 0 with no marker, with -j8 and with no -j.

Breaker design pass 2 (base 3ed646bee, breakE/p2/fix4; breakE/NOTES2.txt):

- **L2 · Low.** The quadratic cost was `bga_tl=${bga_m#"$bga_hd"}`, not the split loop: 3.43 s on dash and 6.99 s on
  bash alone at 4000 words. **Answer:** bga_mf_split. With no `--` no tail is computed; with one, the head's words
  are stripped in turn. At 4000 words fix5 takes 0.03-0.14 s on dash and 0.07-0.62 s on bash, against main's
  fifo->pair path at 1.4 and 3.4 s. Residual: with variables after `--` the cost grows faster than linear (ratio 9.9
  on bash), because each strip copies the rest.

Breaker design pass 3 (base 791b852ab, laneE/fix5; breakE/NOTES3.txt):

- **Low.** ` -- V=x\ y` after 4000 head words: 0.19 s on dash and 1.79 s on bash, against main's 0.05 and 0.17.
  **Answer:** `local LC_ALL=C` in bga_mf_split. At 4000 words the bash split alone goes from 0.73 to 0.22 s, and the
  whole wrapper from 0.80 to 0.28 s on the refused path (UX-2012's Attacks carry the table).
- **Low.** With more than one blank before `--`, the tail kept the extras (`  -- X=1`). make reads it the same.
  **Answer:** the tail is now ` --` plus the rest after the separator, which matches main's formula on 40 of 42
  cells; the 2 that differ have a tab before `--`.
- **Forks and unset.** fix6 = fix5: 10 clones with MAKEFLAGS empty (main 11, make's own included), 14 with a fifo
  auth, as main. MAKEFLAGS unset gives rc 0 on dash and bash, -j8 peak 8 and no -j peak 1; main dies before make.

Breaker design pass 4 (base 0a1d5cd92, laneE/fix6; breakE/NOTES4.txt):

- **Split.** fix6's bga_mf_split against main's formula: the same head and tail, except that a tab or newline before
  `--` becomes a space (the Decision says tab; the newline is the same cell). **Answer:** held by the 21-value
  guard; make reads a tab and a space alike.
- **Scale.** 4000 words, refused with a tail: 0.19 s on dash and 0.75 s on bash (main 0.05 and 0.17); the fifo->pair
  path on 4.3: 0.03 and 0.10 s. **Answer:** the residual named in pass 2 (each head word's strip copies the rest);
  the guard bounds the ratio at 8, not the cost.
- **Forks.** Re-exec (a self-remaking makefile, gated, stdin closed): main = fix6, rc 0, peak 4, 8/8 on 4.2.1, 4.3
  and 4.4.1. No new finding for this row.

## Outcome (round 219, 2026-12-13) — 🟢 Done

**Premise:** held. Container, 4 cores, Python 3.13.18, dash 0.5.12, bash, /usr/bin/make 4.3 and the staged 4.2.1, 4.3 and
4.4.1 shims; base `2b044134f`. The wrapper's own pid is traced (`strace -f -e trace=clone,clone3,fork,vfork,execve`).

### The gap, measured

```text
# the new files against the base wrapper
python3 -m pytest -p no:xdist tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py \
  tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py -k "forks_five or unset or makeflags_head"
14 failed, 58 deselected
  assert 6 == 5                        # make -j4, MAKEFLAGS empty, dash and bash
  MAKEFLAGS: parameter not set (dash)  # env -u MAKEFLAGS: rc 2 with -j8 and with no -j; bash: unbound variable, rc 1
  ratio, 1000 -> 4000 head words, 3 runs averaged, a fifo auth on a stub make before 4.4 and a refused one:
  dash  fifo pair 12.2   with tail 10.4   refused 11.5   with tail 11.7
  bash  fifo pair 14.6   with tail 14.7   refused 10.7   with tail 10.8
```

Every wrapped make forked once to build the blank set before its fifo check, and every fifo auth then split MAKEFLAGS
with one `${m#"$head"}` over the whole head: quadratic, 4000 words at 0.28 s on dash and 1.27 s on bash.

### After

```text
python3 -m pytest -n 2 tests/unit/test_a_wrapped_make_forks_once_for_its_blank_set.py \
  tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py -k "forks or unset or makeflags_head or split"
60 passed, 12 deselected
forks before make's execve: 5 and 5 (dash, bash), MAKEFLAGS empty; fifo auth 4.3: 9, 4.4.1: 7 (as base)
ratio: dash 1.9 3.6 1.1 4.1; bash 2.5 6.0 1.3 6.9      # the same four cells, bound 8 (first draft)
# hold fix: the tail was still a per-word strip, 1000 -> 4000 read 3.9 dash / 5.7 bash, under the bound; 3000 -> 12000:
#   old  dash 2.2 11.7 (tail)   bash 3.3 12.1 (tail)     new  dash 2.2 2.3 (tail)   bash 3.3 3.6 (tail)
# bga_mf_split vs the old function: 844 cases (422 values x dash, bash), 0 diffs
the split against base's formula: SAME on 20 of 21 values x dash and bash; a tab before `--` reads a space
tests/unit wrapper batch (41 files naming the wrappers), -n 3: 1726 passed in 403.63s
make lint: rc 0
```

The wrapper makes the blank set once per process (`bga_blanks`) and returns from `bga_fifo_pair` before building
anything when no `--jobserver-auth=fifo:` word is in MAKEFLAGS; `: "${MAKEFLAGS:=}"` lets an unset MAKEFLAGS through
`set -u`; `bga_mf_split` takes the tail with one prefix strip of the head (`##` when the tail is the shorter, else `#`).

### Mutations verified red and reverted (6)

| # | mutation (`_common.sh`) | reddened |
|---|---|---|
| A1 | restore `bga_bl="$(printf ' \t\nx')"` before the fifo check | 6: `forks_five_times` x2, `fifo_auth_forks_as_it_did` x4 |
| A2 | remove `: "${MAKEFLAGS:=}"` | 4: `unset_makeflags` (-j8, no -j) x dash, bash |
| A3 | the per-word `${bga_tl#*"$bga_w"}` tail loop back (the `--` branch) | 4: the two `with a tail` kinds x dash, bash (3000 -> 12000: 11.7 to 12.1) |
| A4 | the same in the `*)` branch (no `--`) | 4: `fifo pair` and `refused auth` x dash, bash |
| A5 | drop `local LC_ALL=C` | 2: bash `fifo pair with a tail`, `refused auth with a tail` |
| A6 | drop ` --${bga_tl#*[$bga_bl]--}` (the tail keeps every blank) | 6: `two blanks before`, `three blanks`, `tab before` x dash, bash |
| A7 | `bga_bl=${bga_ws%????}` (the blank set drops newline) | 2: `newline after` x dash, bash (all 52 cells green before the reference had its own blanks) |

Every mutation reverted from the scratch copy (`cmp` clean); 60 passed. A strace line pads a short pid: a first draft
read `clone(` after one space and counted 0 under load, so the cell strips the padding (a guard that passed alone and
failed with a second suite running). No guard of mine failed to discriminate.

### Deviation from the Required Fix

- `: "${MAKEFLAGS:=}"` was added beyond the Required Fix. So were `bga_mf_split` (linear, `local LC_ALL=C`) and the
  buffered loops.
- A tab or newline before `--` becomes a space; make reads tab and space alike. A newline was rejected by 4.4.1 on main
  and is accepted now.
- An unset MAKEFLAGS now runs at its own -jN (UX-2062).
- Added the conftest strace entry (6 cells), and strace to the CI `test` job's apt install.
- The split cells' reference reads its own literal blanks (space, tab, newline), not `bga_blanks`; 24 values.
- `bga_mf_split` costs head × min(head, tail). At 8000+8000 words it is slower than before (dash 0.29 vs 0.17 s; bash
  0.70 vs 0.53 s), and far faster on skewed shapes (42000+100: dash 0.03 vs 1.98 s). Output is byte-identical on 828
  values.
