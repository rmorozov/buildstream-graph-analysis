# UX-1481: ninja's own client joins on both auth styles, and no guard drives it under a real make

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1001, UX-1456 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every ninja element under make 4.3 or 4.4 | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_ninja_1_13_joins_the_pool_on_both_auth_styles.py`

## Motivation

ninja v1.13.1 `src/jobserver.cc:154-157` accepts only `fifo:`; a pipe
`R,W` auth is rejected with `Ignoring jobserver: Pipe-based protocol is
not supported!` (`ninja.cc:1570`) and ninja runs at its default width
(nproc+2); an explicit `-jN` disables the client (`ninja.cc:1722-1724`).
The ninja wrapper (`_common.sh:301-361`) is therefore a client under
`fifo:` (holds nothing, strips the recipe's `-j`) and a token holder
under a pipe. No guard ran either under a real make.

## Required Fix

A guard: a build.ninja of 12 fake-tool edges under a `+ninja` recipe,
wrapper first on PATH, pinned ninja 1.13.1 after it. Peak of summed
widths <= `-jN` for make 4.4 fifo, host make 4.3 pipe, 4.4
`--jobserver-style=pipe`, and a recipe `ninja -j64` under both; the
wrapper ledger's `acquire` events say who held (none under fifo). Bare
ninja 1.13 under a pipe exceeds `-j2`.

## Out of Scope

`pool.py` and `_common.sh` (read-only here).

## Acceptance Test

The seven cases pass; each mutation below reddens.

## Outcome (round 181, 2026-12-01) — 🟢 Done

**Premise:** held. One trap: the pinned client directory also holds
make 4.4, so a PATH carrying it made "host make" 4.4 (peak 2, negative
vacuous); the guard symlinks ninja alone and resolves host make first.

### After

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_ninja_1_13_joins_the_pool_on_both_auth_styles.py
7 passed in 10.48s
```

### Mutations verified red and reverted (3)

| # | mutation in `_common.sh` | reddened |
|---|---|---|
| A1 | the `-j` strip disabled (`if false`) | 2 of 7: `-j64` under fifo and under a pipe |
| A2 | ninja 1.13 under a pipe treated as a client | 3 of 7: both pipe arms, `-j64` under a pipe |
| A3 | ninja 1.13 never a client | 3 of 7: fifo arms (wrapper held tokens), `-j64` under fifo |

### Deviation from the Required Fix

None.

### Review answered (PR #361)

Finding 4: the pipe cases ran the host make (4.3 here, 4.4.1 on the reviewer's host). Every case now runs the pinned make
4.4 with `--jobserver-style=pipe` or `fifo` named; `HOST_MAKE` and its skip are gone. Mutation: `PIPE` names `fifo` ->
`2 failed, 4 passed` (the wrapper-holds-tokens case and the bare-ninja negative).
