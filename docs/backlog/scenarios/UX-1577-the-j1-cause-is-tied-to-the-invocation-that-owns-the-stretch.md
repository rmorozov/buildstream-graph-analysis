# UX-1577: the serial stretch's -j1 cause names the invocation that owns the stretch, not any -j1 in the element

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R2 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_serial_stretch_is_measured_not_averaged.py`, `tests/unit/test_the_records_parse_in_pid_shards.py`

## Motivation

On `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores), gcc-base's 3.7 min serial stretch is owned by `freedesktop-sdk-stripper`, `strip` and `objcopy`, yet ends "its make/ninja asked for -j1". `requested_jobs` 1 comes from `make -j1 DESTDIR=… install` (element log line 137); the compile ran at 6.5 mean work processes. Same on bootstrap/gcc.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surfaces: tracer `requested_jobs`; `bga/correlate.py` `_serial_cause`. Input classes: -j1 make owning the stretch; -j1 install beside a stretch it does not own; no -j.

## Required Fix

The clause prints only when the stretch's owners descend from the -j1 invocation; otherwise the neutral wording.

## Out of Scope

Changing fdsdk's install.

## Acceptance Test

On D, gcc-base's line has no -j1 clause; UX-1358's make -j1 fixture keeps it; a mutation back to element-wide reddens one.

## Decision

```text
Route:     `_PerElementParallelism` keeps each make/ninja -jN invocation's intervals, absorbed across shards;
           `_serial_fields` publishes `serial_wall_under_jobs_one_s` (serial stretch covered by a live -j1 invocation,
           via `_covered`); `_serial_cause` prints the -j1 clause only when that is >= half the serial wall; a report
           without the field reads the neutral wording
Rejected:  element-wide `requested_jobs` (the bug); parsing `serial_owners` (capped at 3, ranked by alive time);
           ppid ancestry (parent maps live only per shard)
Files:     tools/bst_native_build_tracer.py (`_PerElementParallelism` ~5855-5935, `_serial_fields` ~5610);
           bga/correlate.py (`_serial_stretch_view` ~437, `_serial_cause` ~1093); bga/schemas.py;
           tests/unit/test_a_serial_stretch_is_measured_not_averaged.py
Guard:     that file - `make -j1 install` ending before a stripper stretch gives no clause; UX-1358's make -j1 fixture
           keeps it; an old report reads neutral
Mutation:  `_serial_cause` reading `requested_jobs == 1` again - the install fixture reds
Class:     product
Invariant: one shard's -j intervals = N shards'; the seeded walk gains make -j1/-j4 lines; breaker due
Split:     track A1 with UX-1571
Question:  none
```

## Outcome

Track A1. D's report predates the field, so its reading is the old-report fallback; the producer side waits for the
re-capture UX-1571 names.

**Gap measured** (df1311e2, UX-1571's commit): on D gcc-base's 3.7 min stretch, held by `freedesktop-sdk-stripper`,
`strip` and `objcopy`, ends "its make/ninja asked for -j1" (`requested_jobs` 1, from `make -j1 ... install`); so does
bootstrap/gcc's. This commit's guards against df1311e2's tracer and `correlate.py`: 4 failed, 32 passed
(`KeyError: 'serial_wall_under_jobs_one_s'`); the install fixture under element-wide `requested_jobs` is M1 below.

**Close measured**: `_PerElementParallelism.jobs` keeps each make/ninja `-jN`'s start, end and N, absorbed across
shards; `serial_wall_under_jobs_one_s` is the serial stretch held by an innermost live `-j1` (review fix below); the clause needs
>= half the serial wall; a report without the field reads neutral.

```text
$ bga correlate D/run D/native-report.json          (cap/D, 615ab47f-cold-b4j4; 64db01be -> this commit)
"asked for -j1": 2 lines -> 0 lines
gcc-base: ...: its make/ninja asked for -j1, so this may be a narrow job setting ... rather than a dependency chain
       -> ...: the sampling shows low parallelism here, and cannot tell a dependency chain from a narrow job setting
(bootstrap/gcc the same; against 64db01be every other line of the output unchanged)
$ the seeded walk, makes=True: shared/make.bst serial 113 s, -j1 cover 18.0 s (6 sandboxes x 3 s), requested_jobs 4;
  load_and_summarize at 2, 3 and 5 workers == the serial report
$ python3 -m pytest -n 2 -q <377 files dev_touching.py --base df1311e2 names>
8039 passed, 110 skipped, 8 warnings in 809.34s
```

Fixtures moved by the added key alone: `report.json` and `pre_rebaseline_report.json` gain it (null, or 0.0 on
shared.bst); `_SHA_BEFORE` and `_SHA_ODD_BEFORE` read their previous pins with the key dropped.

**Mutation table** (each applied, run, restored from a copy; 15 and 21 passed after):

| mutation | reddened | count |
|---|---|---|
| `_serial_step` reads `requested_jobs == 1` again | the install fixture; the old report | 2 failed, 13 passed |
| `absorb` drops another shard's `-j` intervals | the seeded walk at 2, 3, 5 workers | 1 failed, 20 passed |
| the `-j1` intervals summed without their union | the make -j1 fixture's nested sub-make (160 s, not 100) | 1 failed, 14 passed |

**Review fixes** (verifiers at 47851587). A `make -j1` wrapping `make -j8 -C sub` named the -j1 cause (`attack1577.py`;
base did not): the cover is now the time the innermost live `-jN` - the latest started still alive - is `-j1`, a tie
going to the one ending first, then the wider, so the claim is never made on a tie. `attack1577.py` after: sub-make
cover 0.0, no clause; `-j 1` 100.0, clause; cover 50.0 clause, 49.0 none; lost exit 0.0. Pinned besides: the half
line at 40% and 60%, the grouped rule (one member under half names none), and the merge's first-seen branch
(`shared/once.bst`, built only in `inv-7`, never shard 0 at 2, 3 or 5).

| mutation | reddened | count |
|---|---|---|
| any live `-j1` covers, not the innermost | the nested and same-stamp sub-makes | 2 failed, 19 passed |
| a tie goes to the narrower | the same-stamp sub-make | 1 failed, 20 passed |
| a quarter of the stretch, not half | 40% fixture; the group's member at 40% | 2 failed, 19 passed |
| the group names the cause when any member has it | one member under half | 1 failed, 20 passed |
| the merge's first-seen element keeps no `-j` intervals | the seeded walk (`ONCE` at 2, 3, 5 shards) | 1 failed, 20 passed |

**Codex review** (#366 at 738ff096, P2): the latest-started live `-jN` need not be the owner's ancestor. Sibling
`make -j8` 0-100 s, `make -j1 install` 10-90 s and `freedesktop-sdk-stripper` (ppid the shell) over a 100 s stretch:

```text
738ff096:  serial 100.0, under -j1 80.0, "...asked for -j1, so this may be a narrow job setting..."
this fix:  serial 100.0, under -j1 0.0,  "...cannot tell a dependency chain from a narrow job setting"
           the stripper under `sh` under the -j1: under -j1 80.0, clause kept
```

The cover is now the innermost live `-j1`'s time while a non-orchestration owner descending from it (the records' ppid
chain, the parent instance alive at the child's start, 64 deep) is alive; unknown ancestry descends from nothing, so
reads neutral. `_PerElementParallelism` keeps each process row's pid, ppid and sandbox and absorbs them with row offsets,
so the Decision's per-shard objection does not hold. Fixtures moved: the install fixture's cover 5.0 -> 0.0 (no owner
is alive under the install); UX-1358's sub-make cc1s now have the sub-make as parent; the seeded walk's `-j1` makes each
gain a `strip` child, the `-j4` none, so a shard's rows differ from another's.

| mutation | reddened | count |
|---|---|---|
| the cover is the innermost `-j1`'s whole time again (no ancestry) | sibling fixture; install fixture | 2 failed, 48 passed |
| the ancestry walk stops at the direct parent | descendant fixture | 1 failed, 49 passed |
| `absorb` drops the row offset | the seeded walk at 3 workers | 1 failed, 49 passed |
