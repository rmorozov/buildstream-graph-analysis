# UX-2181: the minted-pool walk calls os.unshare, which the 3.11 floor does not have

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** backlog overview 2026-12-14, main's push cells on 59e80833, b3e95b03, 17ddc049 | **Serves:** R8 | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py` — its no-/proc and noexec cells, on Python 3.11

## Motivation

main's `test (3.11)` push cell has failed on its last three pushes with the same five cells of
`test_a_minted_pools_books_hold_under_every_fault.py` (the no-/proc and the noexec `jsgate.so` ones):
`minted_fault.drive` asserts the driver's exit 0 and reads none. `tests/minted_fault.py:416` calls `os.unshare`, which
Python adds in 3.12; the floor is 3.11 (UX-1379) and pull requests run 3.12 only, so all three PRs merged green.

## Required Fix

`unshare(2)` through the `_libc` handle the helper already uses for `mount` and `umount2`, raising `OSError` on -1.

## Out of Scope

Running 3.11 on pull requests (Ruslan's 0.6.2 choice). A guard over every `os` attribute newer than the floor.

## Acceptance Test

On this container's `/usr/bin/python3.11` venv, the five cells pass, and with `os.unshare` put back they red.

## Outcome (round 220, 2026-12-14) — 🟢 Done

**Premise:** held — the floor has no `os.unshare`, and the fork that masks /proc dies on it before make's exec.

### The gap, measured

```text
$ /tmp/claude-0/v311/bin/python -c "...fork; minted_fault._no_proc()"     # Python 3.11, this container
AttributeError module 'os' has no attribute 'unshare'
$ /tmp/claude-0/v311/bin/python -m pytest -n4 tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k "proc or noexec"
5 failed in 2.46s
```

The same five cells main's 3.11 push cell reds; 3.13 masks /proc and passes.

### After

```text
$ <same, 3.11>      5 passed in 4.32s
$ <same, 3.13>      5 passed in 4.83s
$ python3 -m pytest -n4 tests/unit/test_a_minted_pools_books_hold_under_every_fault.py
194 passed in 74.43s
```

`minted_fault._unshare` calls libc's `unshare(2)` and raises `OSError` with its errno; `CLONE_NEWNS`/`CLONE_NEWUSER`
are the kernel's constants, which `os` also lacks below 3.12.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | `os.unshare` put back (the tree before this row), 3.11 | 5 cells, the no-/proc and noexec ones |

### Deviation from the Required Fix

None.
