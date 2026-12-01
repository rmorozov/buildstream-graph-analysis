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
