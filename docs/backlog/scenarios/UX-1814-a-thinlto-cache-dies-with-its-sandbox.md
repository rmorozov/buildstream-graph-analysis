# UX-1814: the ThinLTO cache directory does not outlive the sandbox, and what persisting it saves a DTLTO relink is not read

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1653` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R1, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading row; `tests/dtlto_cache_arms.py` re-reads it

## Motivation

lld 22 probes its own ThinLTO cache under DTLTO and leaves cached backends out of the job list it hands the distributor, so the distributor needs no cache of its own. What is missing is persistence: `--thinlto-cache-dir` lives inside the sandbox. A REAPI lookup keyed on inputs and arguments would never hit, because job paths embed lld's PID.

## Decomposition

Surfaces: `UX-1653`'s DTLTO arms (`tests/dtlto_arms.py`, pinned clang/lld 22.1.8); a cache directory that survives the sandbox (a cache-backed mount, or stored and restored as a CAS directory). Input classes: first link; relink after a one-module change; relink with no change.

## Required Fix

Read a relink after a one-module change with the cache persisted and without, beside `UX-1653`'s arms: backends run, link wall, cache size.

## Out of Scope

Changing BuildStream to persist the directory; the reading decides whether that is worth a row.

## Acceptance Test

With the cache persisted, a one-module relink runs fewer backends than the unpersisted arm, which runs all; the count is recorded (the changed module and its importers), with host and repeats. A 16-core owner arm for the wall is optional.

## Outcome

Read 2026-12-06 with `python3 tests/dtlto_cache_arms.py --reps 3` (new; UX-1653's 12x400 fixture plus `imp.c`,
one importer of `m0`), this container, 4 vCPUs, load 0.78 at start; pinned clang/lld 22.1.8, make 4.4.1 `-j4`
`fifo`, the `ld.lld` wrapper with `BST_TRACE_JOBSERVER_LTO=dtlto`. `persisted` keeps one `--thinlto-cache-dir`
across three links, `sandboxed` gives each link an empty one, as the sandbox does today.

| arm | link | backends run | link s, median [min-max] | cache KB |
|---|---|---|---|---|
| persisted | first | 13 | 12.32 [11.91-12.35] | 5161 |
| persisted | no change | **0** | 0.05 [0.04-0.05] | 5161 |
| persisted | one module (`m0`) | **2** | 3.56 [3.55-3.58] | 5592 |
| sandboxed | first | 13 | 12.30 [11.99-12.31] | 5161 |
| sandboxed | no change | 13 | 12.52 [12.20-13.13] | 5161 |
| sandboxed | one module | 13 | 12.66 [12.30-13.26] | 5161 |

- Output sha256 agrees per link across both arms, all three reps.
- The changed module and its one importer rerun (2 of 13); lld drops cached backends from the distributor's job
  list itself, so `bga-token dtlto` needs no cache of its own. The relink is 3.5x faster on this fixture; the cache
  grows 431 KB a changed module (pruning under lld's default policy not read).
- Not read: a 16-core owner arm, and how BuildStream would persist the directory (a cache-backed mount, or a CAS
  directory stored and restored), which this reading says is worth a row: no change costs 0.4% of a cold link.
- Mutation: none - a reading row with no guard; the reading's own check is one output sha per link across arms.
