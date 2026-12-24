# UX-1806: no lint names a shared include across layers, a cutter inside a waist, or an interface's runtime edge back to its implementation

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1800` | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_quiet_coupling_is_priced_by_cutting_it.py`

## Motivation

fdsdk re-couples in three measured shapes. `bootstrap/build/python3.bst`, `pkg-config` and `rsync` share includes with their runtime twins, and those 14, 13 and 7 changes were the widest cause of 31 world commits. The kernel's `include/linux.yml` also feeds bpftool, perf and the config utilities, so a kernel bump re-keys about 260 elements, not 49. `linux-headers` build-depends on rsync, which re-keyed it twice as often as its own ref. And by the trigger rule a build dependency's runtime closure is in the key, so an interface element with a runtime edge to its implementation re-couples every consumer.

## Decomposition

Surfaces: the project reader of `UX-1800`; `compute_rebuild_triggers`; the findings vocabulary and its published id list. Input classes: an include shared by elements in different trigger-set size classes; an element whose own ref moves rarely but whose build tools re-key it often (`linux-headers` through rsync); an interface-named element with a runtime edge to an element sharing its source; none of these.

## Decision

Shaped 2026-12-24 by the session.

```text
Route:     `bga churn` prices each tie by replaying the window with that tie cut, and names those that save
           builds, most first: `couplings` in `churn/v1`, five in the text.
Shapes:    a file two or more elements read (its widest one or two readers get a copy that never moves); a build tool
           edited more often than the building element it feeds; a run-time edge between two elements of one repository.
Rejected:  the filed rules, a tenfold blast ratio and "mostly reached through its build tools". On fdsdk
           `include/python3.yml` feeds readers of 1,042 and 984 elements, a ratio of 1.06, so the ratio rule does not
           name it, and it names files whose cut saves nothing. Pricing the cut ranks both.
Contract:  additive on `churn/v1`; no bump.
Guard:     tests/unit/test_a_quiet_coupling_is_priced_by_cutting_it.py - an oracle rewrites the fixture without the tie
Class:     product
Question:  none
```

## Required Fix

A project-only check (no capture) that names: includes shared across elements whose blasts differ by an order of magnitude; elements whose blast is mostly reached through their build tools; runtime edges from an element to another sharing its source url. Each finding names the edge or include and the blast it adds.

## Out of Scope

Suggesting the fix. The libc case (do the build tools run on the libc being split?) is read by hand from the staged tools' ELF interpreters: on fdsdk gcc, make and sh do, in every sandbox.

## Acceptance Test

On fdsdk at `cc867253` the check names `include/python3.yml`, the kernel include shared with bpftool, and `linux-headers -> rsync`. A fixture project carries each shape and a clean twin; a mutation that compares blasts by count rather than ratio reddens the twin.

## Outcome

**The gap, measured.** Nothing named a tie: `bga churn` ranked elements and commits, and the reader saw that a build tool re-keyed much, not
which edge or file carried it.

**The close, measured** on freedesktop-sdk `cc867253`, `bga churn . --since 2025-12-05T08:00Z` (443,985 re-keyed builds, 226 commits that
re-keyed half the project): 189 ties (121 build tools, 64 shared files, 4 of one repository), 159 of them saving a build. The three the Acceptance
Test asks for:

```text
include/linux.yml, four readers                               reach 262 -> 87     7,877 builds
linux-headers build-depends on bootstrap/build/rsync          reach 1,042 -> 0    5,948 builds
include/python3.yml, its two widest readers cut               reach 1,043 -> 740  3,939 builds
```

Each of the 189 savings was checked against a replay of the window over a graph without that tie: none disagrees. The verifier's own replay
found that the first build counted, for an edge, only the commits that key the dependency itself: 82 of 192 rows were low,
`python3-sphinx -> python3-dbus-deviation` 267 for 6,212. Every edge is priced at once now, from the dominators of what a commit reached:
the command takes 3.4 s, and 4,000 consumers of one tool 0.07 s, 4.0 s before.

**What this row's Motivation had wrong.** The three bootstrap twins are the widest *cause* of 31 world commits and not a removable one: with a source file of
their own each, 226 world commits become 221 and 443,985 builds 437,520 (−1.5%). The runtime python3 and pkg-config are build tools
themselves and re-key 984 elements. No tie is worth 2%. [graph-narrowing.md](../../design/graph-narrowing.md) §1 and §4 say so now.

### Mutations verified red and reverted (26)

| # | mutation | failed of 20 |
|---|---|---|
| M1, M2 | ranked by reach, not by what the cut leaves; ordered by name | 2; 1 |
| M3, M4 | what else the commit changed ignored for a file, in the cut; in the whole | 1; 1 |
| M5 | the same, for an edge | 1 |
| M6, M7 | a cut that spares only the copied reader; only the element itself | 6; 8 |
| M8, M9 | any build tool, however rarely edited; edited as often | 6; 6 |
| M10, M11 | a stack as the consumer; any run-time edge | 4; 5 |
| M12..M14 | one copy; three; the saving not divided by the copies | 1; 1; 1 |
| M15 | a run-time successor re-keyed | 3 |
| M16, M17 | `depends:` has no run-time half; nor `type: all` | 5; 2 |
| M18..M20 | equal commits counted once; only single-element commits; a lone build edge ignored | 2; 1; 6 |
| M21, M22 | a dominator taken for any predecessor; for the element | 1; 12 |
| M23, M24 | an element, a reader outside `--target` counted | 1; 1 |
| M25, M26 | a staged directory's readers not found; a submodule taken for the repository | 1; 5 |

### Deviation from the Required Fix

The price replaces both filed thresholds, and the check needs the git history `bga churn` reads, not the project alone. A tool under a plain
`depends:` is needed at run time as well, so it is never named as a build tool.
