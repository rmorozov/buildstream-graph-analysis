# UX-1487: make -j1 leaves a wrapped lld unpinned

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1483, UX-1485 | **Found by:** UX-1483, 2026-12-01 | **Serves:** every wrapped lld under `make -j1` | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`, `tests/unit/test_gold_is_pinned_without_a_threads_value.py`

## Motivation

UX-1483 found that lld 22 has no jobserver client, so the wrapper pins
its width with `--thinlto-jobs=`. Under `make -j1`, GNU make 4.4.1 sets
no `--jobserver-auth` in the sub-environment, so the wrapper takes its
no-auth branch and execs the real tool with no `--threads=`. lld then
uses every core.

## Decomposition

Input classes: `MAKEFLAGS` with `-j1`; with `-j1` and a stale
`--jobserver-auth`; `-j2` or wider with no auth; no `MAKEFLAGS` at all.

## Required Fix

At the no-auth exec branch in `tools/native_trace/wrappers/_common.sh`
(the exec near line 294), when `MAKEFLAGS` carries `-j1`, pass the
pin at width 1. Flip `test_make_j1_hands_the_wrapper_no_jobserver_so_nothing_is_pinned`
in `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`, which
currently asserts that nothing is pinned. It lands with UX-1485, after
round 180's rewrite of `_common.sh`.

## Out of Scope

Wider `-jN` without auth, which keeps its present behaviour. The
jobserver protocol itself.

## Acceptance Test

Under `make -j1` with a wrapped lld, the real tool receives the width-1
pin on its command line, and a link with `-j1` uses one thread, with
the command and output pasted.

## Outcome

**Gap measured** (`$M -j1|""|-j2 -C d`, recipe `echo MAKEFLAGS=[$MAKEFLAGS] LEVEL=[$MAKELEVEL]`):

```text
make 4.3   -j1: [w -j1] LEVEL=1     none: [w] LEVEL=1     -j2: [w -j2 --jobserver-auth=3,4]
make 4.4.1 -j1: [ -j1]  LEVEL=1     none: []  LEVEL=1     -j2: [ -j2 --jobserver-auth=fifo:/tmp/GMfifoN]
outside make: MAKEFLAGS and MAKELEVEL unset
```

Serial make 4.4.1 leaves MAKEFLAGS empty, so `MAKELEVEL` is the "under make" signal.

**Fix:** `bga_serial_pin` in `_common.sh`'s no-auth branch: `MAKELEVEL` set and no `-j`/`--jobs`
other than 1 in MAKEFLAGS -> `--threads=1` (threads style) or `-j 1` with the recipe's -j stripped
(dashj). Outside make, or under a wider -jN with no auth, the tool is exec'd untouched.

**Close measured:**

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py
9 passed in 7.06s
$ python3 -m pytest -q tests/unit -k "jobserver or wrapper or pool or make or ninja or lld or cargo or token or fifo" -n4
1035 passed, 8 skipped in 97.95s
```

| Mutation | Reddened | Count |
|---|---|---|
| drop the `bga_serial_pin` call | both make -j1 lld tests, ninja and lld style cases | 4 failed, 5 passed |
| drop the `MAKELEVEL` gate (pin outside make) | both outside-make cases | 2 failed, 7 passed |
| ninja branch execs without `-j 1` | ninja style case | 1 failed, 8 passed |

**Deviation:** none.

### Verifier notes, answered

- A recipe that clears MAKEFLAGS under a wide make (`MAKEFLAGS= ninja -j8` under `make -j4`, make 4.4.1) now
  reads as serial: base `argv: -j8 x`, head `argv: -j 1 x`. Kept: the wrapper cannot see the outer `-jN` once
  MAKEFLAGS is gone, and width 1 never oversubscribes where the base ran the tool unbounded.
- The "`-j2` or wider, no auth, stays unpinned" class had no case (a dead `-jNEVER` arm stayed 9 passed).
  `test_a_wide_make_with_no_auth_is_left_alone` adds it; the same mutation now reddens 2 of 11.
- The guard reads the flag the wrapper passed, not lld's thread count; lld honouring `--threads=` is lld's contract.
- `make push-check` (itself a make, so MAKELEVEL=1 reaches pytest) reddened 2 of
  `test_a_nested_build_can_run_the_ninja_wrapper.py`: the pin fed `-j 1` ahead of a nested configure's
  `ninja --version`, which the fake ninja read as a build and recursed 16 deep. Probes (`--version`, `--help`,
  `-t`) now pass untouched; `test_a_probe_under_serial_make_is_left_alone` reddens 3 of 14 without the exemption.

### Review answered (PR #361)

Finding 1: gold's `--threads` is a boolean, so `--threads=1`/`=N` is a usage error (`ld.gold --threads=1 ...` rc 1,
`--no-threads` rc 0, `--thread-count=3` rc 0). Gold now gets `--no-threads` serial and `--threads --thread-count=W`
pooled. `test_gold_is_pinned_without_a_threads_value.py` links with the host's real `ld.gold` under `MAKELEVEL=1
MAKEFLAGS=-j1` (exit 0, output runs) and under make 4.4 `-j3` on a pipe; skipped, declared, when the host has no gold.
Mutations: serial back to `--threads=1` -> `6 failed, 1 passed`; pooled `--threads=$w` -> `1 failed, 6 passed`.

Finding 2: `-t` is a probe for ninja only (lld's is `--trace`, a real link). `test_lld_dash_t_is_a_trace_link_not_a_probe`;
mutation `-t` exempt for every tool -> `1 failed, 19 passed`.

Finding 3: the recipe's `--threads=N`, `-threads=N`, `--threads N` (and gold's `--thread-count`, `--no-threads`, bare
`--threads`) are dropped before the wrapper's width, serial and pooled, in one `bga_launch`. `--thinlto-jobs` is not
set by the wrapper, so it is left alone. Cases: serial 1 and pooled 1..3 against a recipe's 8 or 64. Mutations:
no strip of `--threads=` -> `3 failed, 24 passed`; no strip of `--threads N` -> `2 failed, 25 passed`; no strip of
gold's `--thread-count N` -> `2 failed, 5 passed`.

### Review answered (PR #361, second)

Pinned lld 22.1.8: `-v --threads=1 @t.rsp` (`--threads=0` inside) rc 1, `-v @t.rsp --threads=1` rc 0; `lld --threads=1 -flavor
gnu -v` "lld is a generic driver"; `-plugin-opt[=| ]jobs=N` alias `--thinlto-jobs=N`; `--thinlto-jobs N` is refused (left alone).
Fix (`bga_launch`): a linker's width goes after every recipe arg, before a `--` (gold reads `--no-threads` past it as a
file, rc 1), so it is last after @rsp expansion and `-flavor X` stays argv[1]; lld also gets `--thinlto-jobs=W`, the
recipe's `--thinlto-jobs=`/`-plugin-opt[=| ]jobs=` dropped. Gold gets `-plugin-opt=jobs=W` only in place of the recipe's
(gold refuses `-plugin-opt` without `-plugin`); mold keeps `--threads=W`, last. Guards: `test_a_linkers_width_is_its_last_word.py`
(16; real lld 22 for @rsp serial/pooled and generic `-flavor`), a real gold `--` link. Finding 4 (clang skip) is UX-1483's.

| Mutation | Reddened | Count |
|---|---|---|
| width prepended (the old order) | @rsp argv+real lld serial/pooled, flavor, gold | 18 failed, 6 passed |
| prepended for generic `lld` only | both flavor cases | 2 failed, 22 passed |
| no insert before `--` | gold argv `--`, real gold `--` link | 2 failed, 22 passed |
| lld without `--thinlto-jobs=W` | 5 thinlto, pooled, @rsp (argv + real) | 11 failed, 13 passed |
| recipe `--thinlto-jobs=` kept / `-plugin-opt jobs=` kept / gold not re-bounded | 2 / 3 / 2 | 2, 3, 2 failed of 24 |
