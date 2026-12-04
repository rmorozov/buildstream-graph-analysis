# UX-1541: the holder tail is quadratic on a newline-free run

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1528` | **Found by:** the round-182 review of `UX-1512`'s fourth fix (the fifth breaker brief) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_newline_free_ledger_run_reads_in_linear_time.py`

## Motivation

`_HolderTail.refresh` reads the ledger in `_TAIL_CHUNK` pieces and hands `_take` the carry plus the chunk; with no
`\n` in the run, `_take` keeps all of it, so every chunk copies (`carry + chunk`) and rescans (`rfind`) everything
before it. `_TAIL_MAX` (1 GiB, `UX-1528`) bounds the bytes one refresh reads, not its time. The brief's figures:

```text
32 MiB 1.20 s    64 MiB 6.12 s    128 MiB 24.35 s    ~26 min per refresh extrapolated to the 1 GiB cap
```

Re-measured on this tree (a file of `b"x"`, one `pool._HolderTail(path).refresh()`, scratch `p5/quad.py`):

```text
8 MiB newline-free: refresh 0.04 s
16 MiB newline-free: refresh 0.12 s
32 MiB newline-free: refresh 1.19 s
```

A writer that never writes `\n` (a raw blob, a torn stream) stalls the broker's and the controller's poll for as long.

## Decomposition

surfaces: `_HolderTail.refresh` and `_take` in `tools/jobserver/pool.py`
guards: a refresh over a newline-free run linear in its size
gap: a newline-free run of the ledger
track: bounded

## Required Fix

In `tools/jobserver/pool.py`, keep a refresh linear in the bytes it reads: search for `\n` only in the new chunk and
join the carry once a line completes (or cap the carry, a line past the cap read as malformed, `UX-1531`'s count).

## Out of Scope

`_TAIL_MAX` itself; resynchronising inside a malformed line (`UX-1536`).

## Acceptance Test

A refresh over a 64 MiB newline-free run takes under 8x one over 16 MiB (linear is 4x; the brief's 6.12 s against
this tree's 0.12 s is 51x), then reads the next framed row. Mutation: restore `carry + chunk` with the whole-carry
`rfind` (red).

## Outcome

The surface is `tools/jobserver/audit.py` (`_HolderTail` moved there in `UX-1519`), not `pool.py`.

### The gap, measured

```text
$ python3 quad.py   # scratchpad: one `_HolderTail.refresh()` over N MiB of b"x", then a framed acquire - at 096c0fd03
16 MiB newline-free: refresh 0.14 s  holders {(7, '', ''): ('cc', 2, '')}  malformed -
64 MiB newline-free: refresh 4.36 s  holders {(7, '', ''): ('cc', 2, '')}  malformed -
```

### The close, measured

`_take` searches only the new chunk and joins the carry once a line completes; a newline-free run past
`_LINE_MAX` (1 MiB, 128 x token.c's `ROW_MAX`) is dropped as it is read, counted once in `malformed`.

```text
$ python3 quad.py   # this commit
16 MiB newline-free: refresh 0.01 s  holders {(7, '', ''): ('cc', 2, '')}  malformed 1
64 MiB newline-free: refresh 0.03 s  holders {(7, '', ''): ('cc', 2, '')}  malformed 1
$ python3 -m pytest -q tests/unit/test_a_newline_free_ledger_run_reads_in_linear_time.py
2 passed in 0.39s
$ python3 -m pytest -n 2 -q $(python3 tools/dev_touching.py --base 096c0fd03 --list)   # 49 files
3064 passed, 4 skipped, 1 warning in 76.37s
```

### Mutations

| mutation in `audit.py` | reddened | run |
|---|---|---|
| `_LINE_MAX = 1 << 40` and `chunk = b''.join(carry) + chunk` before the search (the old whole-carry scan) | `test_a_newline_free_run_reads_in_linear_time` (ratio 48.2: 0.075 s vs 3.62 s) | 1 failed, 1 passed |
| `_LINE_MAX = 1 << 40` (no cap; the scan stays linear) | `test_a_newline_free_run_reads_in_linear_time` (`malformed` 0, run held) | 1 failed, 1 passed |
| `_LINE_MAX = 1 << 12` | `test_a_run_under_the_cap_is_held_and_reads_once_it_lands` | 1 failed, 1 passed |
| the whole-carry scan with the cap kept | nothing: the cap alone bounds the carry to 1 MiB | 2 passed |

Each reverted from the scratch copy; 2 passed after.
