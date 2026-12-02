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

**Fix:** `MAKELEVEL` set with no `-j`/`--jobs` other than 1 -> width 1 (`--threads=1`; ninja `-j 1`). Outside make, or a wider -jN with no auth, untouched.
**Close measured:** `test_lld_22_stays_pinned_by_the_wrapper.py` `9 passed in 7.06s`.

| Mutation | Reddened | Count |
|---|---|---|
| drop the `bga_serial_pin` call / the `MAKELEVEL` gate / ninja's `-j 1` | make -j1 cases / outside make / ninja | 4 / 2 / 1 failed of 9 |

**Deviation:** none.

### Verifier notes and reviews 1-3 (PR #361), answered

A wide make with no auth is left alone (`-jNEVER` arm reddens 2 of 11); `MAKEFLAGS= ninja -j8` under `make -j4` reads as serial. Gold's `--threads` is a
boolean: `--no-threads` serial, `--threads --thread-count=W` pooled. lld 22.1.8 expands @rsp in place and takes the last width (`--threads=0` in `t.rsp`: `-v
--threads=1 @t.rsp` rc 1, `-v @t.rsp --threads=1` rc 0), `-flavor` at argv[1] only: the width goes after every recipe arg, `--thinlto-jobs=W` too. gold and
ninja read past `--` as operands, lld ELF refuses it, COFF only warns. COFF: `/threads:W /opt:lldltojobs=W` last (`/threads:0 /threads:2` rc 0;
`/opt:lldltojobs=` checked at each, last wins). One argv scan, at most one `eval set --`: wrapper-only ms at 4000 objects, dash 4241 -> 18, bash 19097 -> 71.
Mutations (of 53): no stop at `--` 11, no COFF dispatch 8, no `/opt:lldltojobs=W` 4, per-arg rebuild 28, eval in the parent 5.

**Review 4 (PR #361):** ninja 1.11.1 and 1.13.1 parse with getopt `"d:f:j:k:l:nt:vw:C:h"` (permuting; `-t` ends the options; `-h`, `--help`, `--version` exit),
so `ninja -C -j8 all` is directory `-j8` (old wrapper: `chdir to 'all'`; `-- -t`, `-C -t` ran unpinned as a probe). LLVMgold (`gold-plugin.cpp`, 18.1.3 =
22.1.8) takes the last `jobs=`: host gold 1.16 + LLVMgold 18, five ThinLTO modules, `strace -f` threads: `jobs=4` in `@opts.rsp` 4, then `-plugin-opt=jobs=1` 1;
no plugin rc 1; gcc 13's lto-wrapper opens `jobs=1` as a file. Fix: `bga_ninja_scan`, one getopt pass for probe and width (`-vj8` becomes `-v`; UX-888's repairs
kept); a linker is never a probe; gold appends `-plugin-opt=jobs=W` for a last `*LLVMgold*` plugin or a recipe `jobs=`. Close: 52 files `733 passed, 2 skipped`,
the same under `MAKELEVEL=1 MAKEFLAGS=`. Mutations (of 91): values never consume the next word 7; `--` not ending options 4; `-vj8` keeps -j 2; linkers exempt
`--version` 2; gold re-bounds only the recipe's jobs= 3; jobs= for any plugin 2. `lld-link` shipped, COFF by its name (real lld 22, `/threads:0` in `@bad.rsp`,
serial and pooled rc 0); mutations (of 74): unsized 6, COFF `-plugin` value 1, COFF stops at `--` 2. Not covered: ninja under `POSIXLY_CORRECT`; LLVMgold 22
(host gold cannot load it), so the real run is LLVMgold 18.

### Codex (PR #361), answered

The linker scan dropped any word matching a width, operands too: bare `ld.lld -r -o --threads=8 a.o` rc 0, wrapped under `MAKELEVEL=1 MAKEFLAGS=-j1` "no input
files". Every spelling measured last-wins, so nothing is dropped. lld 22: `--threads 0 --threads=1` rc 0, `--threads=1 --threads 0` rc 1, `-plugin-opt
jobs=jobserver --thinlto-jobs=1` rc 0, COFF `-THREADS:0 /threads:1` rc 0. Host gold 1.16, 31 objects, `strace -f` `CLONE_THREAD` (W-1):

```text
--threads --thread-count=6 --no-threads 0       --no-threads --threads --thread-count=6 5
--threads --thread-count=6 --thread-count=2 1   --threads --thread-count=2 --thread-count=6 5
--threads --thread-count-initial=6 --thread-count=2 5, and with the two swapped 5: a phase beats --thread-count
initial/middle/final=6, --thread-count=2, then each phase =2 last: 1
```

Fix: `bga_linker_scan` drops nothing (it finds `--`, the plugin, a recipe `jobs=`); gold's pooled width sets every phase
(`--thread-count{,-initial,-middle,-final}=W`); lld 22 refuses `--` (`a.o -- b.o` rc 1), so its width always goes last (`-o -- a.o` now links as bare). Guards
that asserted a recipe width absent assert ours last and prove it by exit status (lld `--threads 0`, `-plugin-opt jobs=jobserver` on argv; COFF `-THREADS:0`) or
gold's threads (0 serial; at most W-1 pooled, 63 bare). Close: 59 files `943 passed, 2 skipped`, the same under `MAKELEVEL=1 MAKEFLAGS=`. The linear-time guard
now runs gold (lld no longer scans) and reads rusage (`os.times` ticks 10ms: `dash: 1ms -> 10ms` red once under load); a `: "$@"` per scanned arg reds 8 of 8, a
string appended per rebuilt arg 4 of 8.

Mutations (3 files, 88 cases): the pattern drop restored 28 (8 of 9 bare-vs-wrapped rows; gold thread counts); PR #361's head `721a0bd6e` 38; no linker width
appended 67 (real lld 22 ELF 4, COFF 4; gold thread counts 7; argv rows); gold pooled without the phases 1 (7 threads at W=3, against 2); lld honours `--` again
3.

**Codex 2 (PR #361):** gold 1.16, `MAKEFLAGS=-j1`: bare `-r -o -- a.o` wrote `--`, wrapped `--no-threads`; `-o --plugin-opt=jobs=8` wrapped rc 1. The scan eats
each value gold takes: the 176 of 681 spellings (`--help`'s 296 names, both dashes, letter runs) that say `missing argument` alone, held exact by
`test_the_gold_scan_reads_gold_s_own_value_grammar`; bare = wrapped, real gold and lld 22, serial and pooled. Close: 69 files `1024 passed, 21 skipped`, also
under `MAKELEVEL=1 MAKEFLAGS=`. Mutations (of 84): head 15, long names 5, letter runs 11, `-EL -dy -pie` 1, `g i V )` 1, `--oformat` 1.

**CI (2e26e03d, test 3.12):** `5 threads at width 3`; here 2 in 52 runs (loaded, `taskset`, injected delays). gold 2.44's `set_thread_count(n)` creates `n -
threads_`, and its three phase callers pass the option (disassembly): at `--thread-count*=3` exactly 2, so no width leaked; the bound holds. The guard counted
every `CLONE_THREAD` in the tree, refused clone3s too (ENOSYS: 3 lines, 2 threads): now `-z`, gold's pid, the lines in the message. Mutations (of 16): no `-z`
1, gold never matched 4, no phases 1, every process 1.

**Codex 3 (PR #361):** gold 2.44, `MAKEFLAGS=-j1`: `-r -o out -- a.o` in an @file links bare, wrapped `cannot open --no-threads`. gold expands @files (libiberty
`expandargv`) before parsing, so the scan reads that stream: each readable @file (nested from cwd; unreadable: a word) via a buildargv reader held to gold's on
15 quoting cases (sh, bash); a `--` in one inlines its words, ours before the `--` (past 128 KiB a word or 1 MiB in all: ours before the @file); a value option
left with nothing gets ours before it (both `missing argument`); a plugin in one counts. Dash ms, 1000 -> 4000 objects: @file 13.7 -> 30.9, quoted 19.8 -> 57.2,
inlined 33.1 -> 108.9 (run-wise: 199 -> 3093). lld 22 refuses `--` in an @file too; a value option last links wrapped as `-o --threads=1` where bare is rc 1,
unchanged: it needs lld's 130 value spellings. Close: 46 files `708 passed, 5 skipped`, also under `MAKELEVEL=1 MAKEFLAGS=`. Mutations (of 139): @files unread
13, nested 2, no inlining 1, dangling takes ours 4, `\` escapes all in `"..."` 2, double blanks field-wise 2, all run-wise 4, no size fallback 2 (rc 126).
**Codex 4-7:** gold 2.42 reads `-o 'a\b'` as `ab`, 2.44 as `a\b`: a `\` probes `--version` once, 2.42 and older read old buildargv (`\` escapes all, `\`newline stays; 15 words held to host 2.42), 2.44 on new, others put ours before the file (before an option it is the value of). Mutations (of 7): no hold 8, collect ignores it 4, 2.42 unmeasured 1, old quotes 6/newline 2/`"` 2, 2.43 as new 1. **Codex 8:** a recipe `jobs=` is its plugin's, cleared at each `-plugin` (2 mutations, 1 each). **Codex 9:** inlining fits half of ARG_MAX (stack/4, floor 128 KiB, cap 1 MiB) less argv and env (fixed 1 MiB 2, env 1). **Codex 10:** the scan runs under `LC_ALL=C`, so lengths are bytes (bash under UTF-8 red 1). Not covered: mold, lld `--rsp-quoting`.
