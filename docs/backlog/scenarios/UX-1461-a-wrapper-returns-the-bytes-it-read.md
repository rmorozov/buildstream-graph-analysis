# UX-1461: a wrapper returns a literal `+` per token, strips a trailing newline, and ignores `--jobserver-fds`

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-846 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** a wrapper under any GNU make's jobserver, 4.1 to 4.4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_wrapper_returns_the_bytes_it_read.py`

## Motivation

GNU make hands a client whatever bytes are in the pipe and expects the
same bytes back. `bga_release` wrote `+` once per token, and
`out=$(dd ...)` strips every trailing newline, so a pool holding
`ab\n` read as two tokens and an all-newline pool as none. `bga_run_wrapped`
read `--jobserver-auth=` only, so make 4.1/4.2's `--jobserver-fds=R,W`
ran the tool on the implicit token. Against the base wrapper:

```text
$ python3 -m pytest -q -n 3 tests/unit/test_a_wrapper_returns_the_bytes_it_read.py
24 failed, 4 passed in 1.65s
```

## Decomposition

Input classes: tokens `+++`, letters, a high byte, a valid UTF-8 pair, a trailing newline, only newlines, spaces; `--jobserver-auth=R,W` and `--jobserver-fds=R,W`; dash and bash under `LC_ALL=C.UTF-8`; the LTO shim's strip. Journey: `make -j8` of a ninja project through the wrapped `ninja`.

## Required Fix

`tools/native_trace/wrappers/_common.sh`: the read ends in a sentinel
`x` so `$(...)` keeps a trailing newline; `bga_release` writes the bytes
back with `printf '%s'`; the count is taken under `LC_ALL=C`, so a
multi-byte pair is two tokens in bash too. `--jobserver-fds=` is parsed
where `--jobserver-auth=` is: the wrapper's own read and the LTO shim's
strip (the ctest isolation already took both).

## Out of Scope

A NUL byte: no shell variable holds one and GNU make never writes one
(it writes `+`). A `--jobserver-fds` that names a FIFO: make 4.1 has none.

## Acceptance Test

`tests/unit/test_a_wrapper_returns_the_bytes_it_read.py`: for each token
set the pool holds the same bytes in the same order afterwards and the
tool saw `--threads=4`; a `--jobserver-fds` pair is held like an
`--jobserver-auth` one; with both in MAKEFLAGS, in either order, the last
is the pool read; the LTO shim leaves no jobserver flag; an empty pool
runs the tool on its implicit token and writes nothing back.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — `--jobserver-fds=R,W` held nothing, and `ab\n` came back as `++`.

### The gap, measured

```text
$ cp <base _common.sh> tools/native_trace/wrappers/_common.sh   # 980a560d
$ python3 -m pytest -q -n 3 tests/unit/test_a_wrapper_returns_the_bytes_it_read.py
24 failed, 4 passed in 1.65s
```

### After

```text
$ python3 -m pytest -q -n 3 tests/unit/test_a_wrapper_returns_the_bytes_it_read.py
28 passed in 1.59s
$ grep -rlE "native_trace/wrappers|_common\.sh" tests --include=*.py | sort | wc -l
16
$ python3 -m pytest -q -n 3 $(grep -rlE "native_trace/wrappers|_common\.sh" tests --include=*.py | sort)
301 passed in 73.66s
```

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| N1 | `+` per counted token again | 22 of 28 |
| N2 | no `x` sentinel | 6 (the newline sets, both shells) |
| N3 | length counted outside `LC_ALL=C` | 1 (the UTF-8 pair, bash only; dash counts bytes) |
| N4 | `--jobserver-fds=` not parsed by the wrapper | 4 |
| N5 | `--jobserver-fds=` not stripped by the LTO shim | 2 |
| N6 | no `\|\| :` after `dd` inside the substitution (`set -e` ends it before the sentinel; an empty pool then exits 1) | 1 (dash; bash does not inherit `-e` there) |
| N7 | the first auth wins, not the last (both spellings) | 4 (both orders, both shells) |

### Deviation from the Required Fix

None.
