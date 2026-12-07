# UX-1483: lld 22 has no jobserver client, so the wrapper keeps pinning it

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-846, UX-1456, UX-1480 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture that links with lld | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py`

## Motivation

The row was filed as "lld ThinLTO takes its jobs from the pool: LLVM 22
`--thinlto-jobs=jobserver`". False, measured: lld 22.1.8 refuses the flag
and `--help` never says "jobserver". LLVM 22 ships Jobserver.cpp, but only
clang's driver/linker-wrapper selects it (ClangLinkerWrapper.cpp:1326-1332).
The wrapper's pin (`--threads=<held + 1>`) is therefore still the only thing
holding lld to its tokens, and its comment said "below LLVM 22".

## Required Fix

Correct the comment in `tools/native_trace/wrappers/ld.lld`. Guard (a) the
premise as a canary, (b) a real ThinLTO link by lld 22 through the wrapper
in a make 4.4 recipe beside other jobs, peak of summed widths <= -jN.

## Out of Scope

`_common.sh` and `pool.py`. The -j1 gap below is reported, not fixed.

## Acceptance Test

`python -m pytest -q -p no:randomly tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py` green;
each mutation below reddens it.

## Outcome

Gap measured:

```text
$ ld.lld(22.1.8) --thinlto-jobs=jobserver
ld.lld: error: --thinlto-jobs: invalid job count: jobserver
$ ld.lld(22.1.8) --help | grep -ci jobserver
0
```

Found while writing (c): `make -j1` hands the recipe no `--jobserver-auth`, so
`_common.sh:294` execs lld unpinned (no `--threads=`), and lld uses every core.
The test records it as a fact (`seen == ["none"]`); the fix is `_common.sh`'s.

Close measured:

```text
$ python -m pytest -q -p no:randomly tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py
4 passed in 4.77s
```

| Mutation (`_common.sh`) | Reddened | Printed |
|---|---|---|
| drop `--threads=$width` from the final exec | ceiling[4], ceiling[2] | `assert 4 <= 2`, 2 failed, 2 passed |
| `width=$((bga_held + 9))` (claim extra) | ceiling[4], ceiling[2] | 2 failed, 2 passed |

The first draft's shim read an absent `--threads=` as width 1, so mutation 1
passed (4 passed); it now reads `nproc`, what unpinned lld does.

### Review answered (PR #361, second)

Finding 4: the module-level clang `skipif` skipped all 17 non-link cases (argv cases and the pinned-lld canary) on a
host without clang. It is now `needs_clang` on the four links that compile ThinLTO objects only.
`test_a_host_without_clang_still_runs_the_argv_cases_and_the_canary` reruns the file with clang hidden from PATH (a
symlink farm of every PATH command but `clang*`) and reads the JUnit report: exactly 4 skipped, the canary run.

```text
clang hidden from PATH, scoped:      17 passed, 4 skipped in 2.03s
clang hidden from PATH, re-blanketed: 21 skipped (canary and argv cases included)
```

| Mutation | Reddened | Count |
|---|---|---|
| `pytestmark = [pytestmark, needs_clang]` (the blanket back) | the no-clang guard | 1 failed, 20 passed |

On a host with no clang the guard itself skips under the blanket; a host with clang is where it reddens.

CI on `721a0bd6`: the farm raised `FileExistsError` on `/bin/grub-ntldr-img` (merged-usr names a command twice and
`exists()` follows a dangling first link); it keeps the first of each name, and `exists()` back reddens the farm guard
and the clang-skip guard under `PATH=/dup:/dup` (1 failed each, `FileExistsError`).
