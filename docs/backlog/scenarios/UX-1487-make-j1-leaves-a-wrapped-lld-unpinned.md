# UX-1487: make -j1 leaves a wrapped lld unpinned

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1483, UX-1485 | **Found by:** UX-1483, 2026-12-01 | **Serves:** every wrapped lld under `make -j1` | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`, `tests/unit/test_gold_is_pinned_without_a_threads_value.py`, `tests/unit/test_a_linkers_width_is_its_last_word.py`, `tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py`, `tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py`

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

**Fix:** `MAKELEVEL` set with no `-j`/`--jobs` other than 1 -> width 1 (`--threads=1`; ninja `-j 1`). Outside make, or
a wider -jN with no auth, untouched. **Close measured:** `test_lld_22_stays_pinned_by_the_wrapper.py` `9 passed in 7.06s`.

| Mutation | Reddened | Count |
|---|---|---|
| drop the `bga_serial_pin` call / the `MAKELEVEL` gate / ninja's `-j 1` | make -j1 cases / outside make / ninja | 4 / 2 / 1 failed of 9 |

**Deviation:** none.

### Verifier notes and reviews 1-3 (PR #361), answered

- `MAKEFLAGS= ninja -j8` under `make -j4` reads as serial (the outer -jN is gone with MAKEFLAGS); a wide make with no
  auth is left alone (`-jNEVER` arm reddens 2 of 11); the guard reads the flag passed, lld honouring it is lld's contract.
- Gold's `--threads` is a boolean: `--no-threads` serial, `--threads --thread-count=W` pooled (serial `--threads=1` 6 of 7).
- lld 22.1.8 expands @rsp in place and takes the last width (`--threads=0` in `t.rsp`: `-v --threads=1 @t.rsp` rc 1,
  `-v @t.rsp --threads=1` rc 0), `-flavor` at argv[1] only: a linker's width goes after every recipe arg, lld adds
  `--thinlto-jobs=W`; the recipe's own width is dropped (width prepended 18 of 24; recipe `--threads N` kept 2 of 27).
- gold and ninja read past `--` as operands, lld ELF refuses it, COFF only warns: the width goes before `--`, args past
  it verbatim. COFF (`-flavor link`, `lld-link`): `/threads:W /opt:lldltojobs=W` last, `[/-][?]threads:N` dropped
  case-insensitively (`/threads:0 /threads:2` rc 0, `-THREADS:0` rc 1; `/opt:lldltojobs=` checked at each, last wins).
- One argv scan, no rebuild; a rebuild is one `eval set --`. Wrapper-only ms at 4000 objects, before -> after: dash
  4241 -> 18, bash 19097 -> 71 (`test_a_wrapper_reads_its_args_in_linear_time.py`).

| Mutation (review 3) | Count |
|---|---|
| no stop at `--` / no COFF dispatch / COFF without `/opt:lldltojobs=W` | 11 / 8 / 4 failed of 53 |
| the old per-arg rebuild / eval string appended in the parent | 28 / 5 failed of 53 |

### Review 4 (PR #361), answered

Measured: ninja 1.11.1 and 1.13.1 parse with getopt `"d:f:j:k:l:nt:vw:C:h"` (permuting; `-t` ends the options; `-h`,
`--help`, `--version` exit), so `ninja -C -j8 all` is directory `-j8`; old wrapper: `chdir to 'all'`, and `-- -t` /
`-C -t` read as the `-t` probe ran unpinned (review: peak 4). LLVMgold (`gold-plugin.cpp`, same in 18.1.3 and
22.1.8): `Parallelism = opt` per `jobs=`, the last wins. Host gold 1.16 + LLVMgold 18, five ThinLTO modules, threads by
`strace -f` `clone`: `jobs=4` in `@opts.rsp` 4, then `-plugin-opt=jobs=1` 1; plugin and jobs both in the rsp, then
`-plugin-opt=jobs=1` 1; no plugin + `-plugin-opt=jobs=1` rc 1 ("requires --plugin"); gcc 13 `-flto -fuse-ld=gold
-Wl,-plugin-opt=jobs=1` fails (`lto1: open jobs=1 failed`), bare rc 0. gold and lld 22 answer `--version`/`--help` with
the width appended (rc 0).

Fix: `bga_ninja_scan`, one getopt pass shared by the probe and the width: values consumed (attached or next word), a
`-vj8` cluster becomes `-v`, `--` and `-t` end it; UX-888's dangling `-j` and `--jobs=` repairs kept. A linker is never
a probe (its width goes last, which a probe ignores). Gold appends `-plugin-opt=jobs=W` when the last plugin named is
`*LLVMgold*` or the recipe set a `jobs=`, never for GCC's.

Close: the 52 wrapper, linker, ceiling and jobserver files `733 passed, 2 skipped in 58.11s`; with `MAKELEVEL=1
MAKEFLAGS=` exported `733 passed, 2 skipped in 57.81s`. Before the fix the new ninja file: `10 failed, 2 passed`.

| Mutation (review 4; 5 guard files, 91 cases) | Reddened | Count |
|---|---|---|
| option values never consume the next word | ninja `-C -j8`, `-vC -j8`, `-C -t` (both ninjas); UX-888 `-j 8` | 7 failed, 84 passed |
| ninja's `--` does not end the options | ninja `-- -t` (both); `--` verbatim, ninja under sh and bash | 4 failed, 87 passed |
| a `-vj8` cluster keeps its -j | ninja `-vj8 all` (both) | 2 failed, 89 passed |
| linkers exempt `--version`/`--help` anywhere again | real gold, files `--version`/`--help` past `--` | 2 failed, 89 passed |
| gold re-bounds only the recipe's jobs= | gold argv LLVMgold 2; real LLVMgold threads 1 | 3 failed, 88 passed |
| gold appends jobs= for any plugin | gold argv with GCC's plugin last | 2 failed, 89 passed |

Not covered: a linker's dropped width is still a pattern match (a `-o --threads=8` output is dropped); a plugin named
after LLVMgold inside an @rsp gets the jobs=; ninja under `POSIXLY_CORRECT` (no permutation); LLVMgold 22 is not
loadable by host gold (needs `libLLVM.so.22.1` from the nix closure), so the real run is LLVMgold 18.

**`lld-link` wrapper (review 4 addition):** shipped beside `ld.lld`, `threads` style, COFF by its name: `/threads:W
/opt:lldltojobs=W` last, `[/-][?]threads:N` dropped past `--` too; `-plugin` consumes nothing in COFF. Real lld 22
through it with `/threads:0` in `@bad.rsp`: serial and pooled rc 0; `--version`, `/?`, `/help` rc 0 with the width.

| Mutation (`lld-link`; 3 files, 74 cases) | Reddened | Count |
|---|---|---|
| the wrapper passes its tool through unsized (`flto`) | COFF argv 4, real lld 22 serial and pooled 2 | 6 failed, 68 passed |
| COFF takes `-plugin`'s value / stops at `--` | `-plugin /threads:8` / both `--` rows | 1 / 2 failed of 74 |
