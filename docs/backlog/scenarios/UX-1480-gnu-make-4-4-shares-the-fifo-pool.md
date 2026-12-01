# UX-1480: no guard runs the token-holding wrappers under GNU make 4.4, whose default auth is `fifo:PATH`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1456 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture under make 4.4 | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_gnu_make_4_4_shares_the_fifo_pool.py`

## Motivation

UX-1456 ran the host's make 4.3 (pipe pair). make 4.4 hands sub-makes
`--jobserver-auth=fifo:PATH` (measured below), and nothing ran a wrapper there.

```text
$ make-4.4.1 -j3   # recipe prints $MAKEFLAGS, with and without +
noplus:  -j3 --jobserver-auth=fifo:/tmp/GMfifo4027
plus:  -j3 --jobserver-auth=fifo:/tmp/GMfifo4027
```

A line without `+` keeps the path, so the wrapper still joins (4.3 closed
the fds and warned): three wrapped linkers, `-j16`, no `+`, widths 5/5/5, no warning.

## Required Fix

Half one is on the base (1c399b5cd): `tests/jobserver_peak.py` (UX-1456's meter
lifted) and `tools/compat_clients.py` (pinned make 4.4.1, staged on first use).
Half two: the guard, driving `jobserver_peak.client("make")` over flat `+` and
plain recipes (-j1/2/4/16, more and fewer targets), recursive `$(MAKE) -C`
into two sub-makes (top `+` or not), `--jobserver-style=pipe`, and a spare slot.
Each: peak <= N, balance 0, rc 0, no `jobserver tokens` in stderr.

## Out of Scope

`_common.sh` and `pool.py`; ninja and lld clients.

## Acceptance Test

`pytest tests/unit/test_gnu_make_4_4_shares_the_fifo_pool.py` passes; a wrapper
that over-claims, leaks or mints reddens it.

## Outcome (round 181, 2026-12-01) — 🟢 Done

**Premise:** held; the one thing to measure (a plain line's auth) is above.

### After

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_gnu_make_4_4_shares_the_fifo_pool.py
15 passed in 10.39s
```

### Mutations verified red and reverted (3), in a scratch copy of the wrappers

| # | mutation | reddened |
|---|---|---|
| A1 | `bga_held=$cap` (over-claim) | 10 of 15: peaks past `-jN` |
| A2 | `bga_release` writes nothing back | 5 of 15: make's exit count / spare slot |
| A3 | `bga_release` writes two per token | 5 of 15: make's exit count / spare slot |
| A0 | control: unmutated copy | 15 passed |

### Deviation from the Required Fix

None.
