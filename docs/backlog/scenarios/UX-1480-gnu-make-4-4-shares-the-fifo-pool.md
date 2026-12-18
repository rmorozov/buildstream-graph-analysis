# UX-1480: no guard runs the token-holding wrappers under GNU make 4.4, whose default auth is `fifo:PATH`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1456 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture under make 4.4 | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_gnu_make_4_4_shares_the_fifo_pool.py`, `tests/unit/test_a_compat_shim_belongs_to_its_pin.py`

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

### Review answered (PR #361)

Finding 5: trees and shims were keyed by tool name, so a moved pin met the old tree. Now `trees/<store basename>`
and `shims/<store basename>/<tool>`; `shim()` is None until the current pin is staged.
`test_a_compat_shim_belongs_to_its_pin.py::test_a_moved_pin_does_not_find_the_old_shim` stages a fake closure, moves
the pin's store path, and reads None. Mutation: key by tool again -> `5 failed` of 5.

Finding 6: `_write_shim` now writes `os.path.abspath(dest)` and `shlex.quote` on every word. The guard runs the written
shim from `/` over a fake loader that echoes its argv, for a dest `it's here` and for a relative dest. Mutations:
hand-quoted `'{part}'` -> `1 failed, 4 passed`; unquoted target -> `1 failed, 4 passed`; no `abspath` -> `1 failed, 4 passed`.

The fifo guard's `_run` now names `--jobserver-style=fifo` rather than the pinned make's default.

### Review answered: gold pinned (CI on PR #361)

Gap: `test (3.12)` passed 14,257 and the census failed it - 15 skips for `GNU gold is not installed on the host`
(8 allowed); ubuntu-24.04 has no `ld.gold`. Pin: `ld.gold` -> `nix_toolchain`'s x86_64 binutils,
`i7mdvml...-binutils-2.44` (`bin/ld.gold`, GNU gold 1.16; 9 paths, 79 MB). Cold: `compat_clients.py --tool ld.gold`
4.7 s; all four pins 21.6 s, 823 MB. Its value grammar equals host gold's (Ubuntu 2.42): 681 spellings, 176 take a
value, none differ. The LLVMgold case keeps host gold - the pinned loader cannot reach `libffi.so.8` - under its
own reason, now naming `ld.gold`; `GNU gold is not installed on the host` is gone from `KNOWN_SKIP_REASONS`.

```text
$ PATH=<every PATH dir symlinked but ld.gold> BGA_COMPAT_DIR=<empty> python3 -m pytest -q -rs \
    tests/unit/test_gold_is_pinned_without_a_threads_value.py tests/unit/test_a_linkers_width_is_its_last_word.py \
    tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py
SKIPPED [1] tests/unit/test_gold_is_pinned_without_a_threads_value.py:162: no clang, strace, ld.gold or matching LLVMgold.so on the host
106 passed, 1 skipped in 20.37s
```

| # | mutation, host gold hidden | reddened |
|---|---|---|
| G1 | `_stage` execs `shutil.which("ld.gold")` | `14 failed, 1 skipped` |
| G2 | grammar guard and `_relocatable_link` read host gold | `25 failed, 59 passed` |
| G3 | the host-gold `pytest.skip` restored | `test_every_declared_skip_reason_is_known`: `1 failed` |
