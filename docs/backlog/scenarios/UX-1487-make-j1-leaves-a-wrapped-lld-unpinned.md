# UX-1487: make -j1 leaves a wrapped lld unpinned

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1483, UX-1485 | **Found by:** UX-1483, 2026-12-01 | **Serves:** every wrapped lld under `make -j1` | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`, `tests/unit/test_gold_is_pinned_without_a_threads_value.py`, `tests/unit/test_a_linkers_width_is_its_last_word.py`, `tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py`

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

**Fix:** serial make 4.4.1 leaves MAKEFLAGS empty, so `MAKELEVEL` is "under make": set, with no `-j`/`--jobs` other
than 1 -> width 1 (`--threads=1`; ninja `-j 1`, its own -j stripped). Outside make, or a wider -jN with no auth, untouched.

**Close measured:** `test_lld_22_stays_pinned_by_the_wrapper.py` `9 passed in 7.06s`; `-k "jobserver or wrapper or pool
or make or ninja or lld or cargo or token or fifo" -n4` `1035 passed, 8 skipped in 97.95s`.

| Mutation | Reddened | Count |
|---|---|---|
| drop the `bga_serial_pin` call | both make -j1 lld tests, ninja and lld style cases | 4 failed, 5 passed |
| drop the `MAKELEVEL` gate (pin outside make) | both outside-make cases | 2 failed, 7 passed |
| ninja branch execs without `-j 1` | ninja style case | 1 failed, 8 passed |

**Deviation:** none.

### Verifier notes, answered

- `MAKEFLAGS= ninja -j8` under `make -j4` now reads as serial (`-j8 x` -> `-j 1 x`): kept, the outer -jN is gone with MAKEFLAGS.
- "-j2 or wider, no auth" had no case: `test_a_wide_make_with_no_auth_is_left_alone`; a dead `-jNEVER` arm reddens 2 of 11.
- The guard reads the flag passed, not lld's thread count; lld honouring `--threads=` is lld's contract.
- Probes (`--version`, `--help`, ninja `-t`) pass untouched: under `make push-check` the pin fed a nested `ninja --version`
  `-j 1` (recursed 16 deep); `test_a_probe_under_serial_make_is_left_alone` reddens 3 of 14 without the exemption.

### Review answered (PR #361, first and second)

1. Gold's `--threads` is a boolean (`--threads=1` rc 1): `--no-threads` serial, `--threads --thread-count=W` pooled, real gold
   in `test_gold_is_pinned_without_a_threads_value.py`. Serial `--threads=1` 6 failed of 7; pooled `--threads=$w` 1 of 7.
2. `-t` is a probe for ninja only (lld's is `--trace`): exempt for every tool -> 1 failed, 19 passed.
3. The recipe's width is dropped: no strip of `--threads=` 3 of 27, of `--threads N` 2 of 27, of gold `--thread-count N` 2 of 7.
4. lld 22.1.8 expands @rsp in place and takes the last width (`--threads=0` in `t.rsp`: `-v --threads=1 @t.rsp` rc 1,
   `-v @t.rsp --threads=1` rc 0), `-flavor` at argv[1] only: the width goes after every recipe arg, lld also
   `--thinlto-jobs=W` (recipe `--thinlto-jobs=`/`-plugin-opt[=| ]jobs=` dropped), gold `-plugin-opt=jobs=W` where it had one.
   `test_a_linkers_width_is_its_last_word.py`: width prepended 18 failed of 24; for `lld` only 2; lld without
   `--thinlto-jobs=W` 11; recipe `--thinlto-jobs=` kept 2, `-plugin-opt jobs=` kept 3, gold not re-bounded 2.

### Review answered (PR #361, third)

Measured: gold and ninja 1.11.1 read past `--` as operands (`ninja -- -j8` builds target `-j8`); lld 22 ELF, darwin and
wasm refuse `--` ("unknown argument"); `lld-link` only warns and keeps parsing. COFF (a 20-byte x86-64 header links
`/dll /noentry`): `/threads:0` rc 1, `/threads:0 /threads:2` rc 0, `-THREADS:0` rc 1 (case-insensitive), `--threads=4`
"ignoring unknown argument"; `/opt:lldltojobs=bogus /opt:lldltojobs=2` rc 1 (checked at every occurrence, the last
wins, after `/threads:`). Darwin, wasm and MinGW (`ld.lld -m i386pep`) take `--threads=`/`--thinlto-jobs=`, last wins.

Fix (`bga_launch`): one scan, no rebuild, lists drops and the `--` (nothing past it is read); a rebuild is one `eval set --`
of `"${i}"` printed by a subshell. `-flavor link` or `lld-link` -> `/threads:W /opt:lldltojobs=W` last, `[/-][?]threads:N` dropped.

```text
wrapper-only ms, stub ld.lld, MAKELEVEL=1, best of 3   100   500  1000  2000   4000
dash before  plain / --threads=8 first / -- midway       11    78   270  1088   4241 (4371, 4309 at 4000)
dash after   plain / --threads=8 first / -- midway        9     9    11    15     18 / 65 / 54
bash before  plain                                       22   209   892  3822  19097
bash after   plain / --threads=8 first / -- midway       15    20    23    36     71 / 208 / 198
`sh -x` trace bytes 250 -> 1000 objects: before 15.5-15.8x, after 3.6-3.8x (dash and bash, all three)
```

Guards: `--` verbatim for gold, lld, mold, ninja under sh and bash; a real gold link of a file named `--threads=8`; COFF
argv, pooled, and real lld 22 `lld -flavor link`/`lld-link` with `/threads:0` in an @rsp; the linear-time file. Close: the 51
wrapper, linker, ceiling and jobserver files `713 passed, 2 skipped in 60.94s`; with `MAKELEVEL=1 MAKEFLAGS=` exported,
`713 passed, 2 skipped in 60.19s` (both skips: no `bst`).

| Mutation | Reddened | Count |
|---|---|---|
| no stop at `--` | `--` argv (8), real gold `--` file links (3) | 11 failed, 42 passed |
| no COFF dispatch | COFF argv 3, pooled 1, real lld 22 COFF 4 | 8 failed, 45 passed |
| COFF strip case-sensitive / COFF honours `--` | the `-THREADS:3` case / the `-- /threads:9` case | 1 failed, 52 passed each |
| COFF without `/opt:lldltojobs=W` | COFF argv 3, pooled 1 | 4 failed, 49 passed |
| eval string appended in the parent | trace with a drop or `--`, dash and bash 4; CPU bash 1 | 5 failed, 48 passed |
| the old per-arg rebuild | every trace and CPU case 8, `--` 11, COFF and `lld-link` 9 | 28 failed, 25 passed |

Not done: mold's `--` and a ThinLTO COFF link are unmeasured (no mold, no COFF bitcode here); no `lld-link`, `ld64.lld` or
`wasm-ld` wrapper is added — an operator's symlink to `lld` gets COFF or the GNU spellings above.
