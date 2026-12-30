# UX-4381: the comment names the element that used more CPU time and not the program that used it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-4221 | **Found by:** the plan of the batch after 0.11.0, 2026-12-30 | **Serves:** R4, R6 | **Topic:** guards | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_slower_element_names_its_program.py`

## Motivation

A red review says "`libcamera.bst` 1638.4s, usually 754.0s". A developer who did not touch the build system has to open the capture to learn where the 884 s went. The report that judged the build holds it, per element and program (`binary_cost`), and so do the reports of the earlier builds.

Over the stored builds of rounds 344, 348 and 352 the program that grew most is the planted one in each element that CPU time names, 34 of 34 (the plan's `named_and_why.py`).

## Decomposition

surfaces: `bga/by_element.py`, `bga/schemas.py`, `docs/guides/ci-comment.md`
inputs: one program that grew, one that never ran there before, two that share it, growth spread over many; a slower machine; reports without programs, or with damaged ones
track: judgement: how much of the added time a named program has to hold

## Decision

```text
Route:     per program, its CPU time here less its median over the earlier builds, at this machine's speed. Named are the ones that hold half of the
           element's added time, the largest first and three at most; where three do not hold half, the line says that it is spread
           the number of processes stands beside its usual one: as many runs mean that each does more, more runs mean more work
Rejected:  the program that uses most: `cc1plus` does so in each C++ element, slowed or not
           name programs beside an element that the clock alone names: it used no more CPU time
```

## Required Fix

Each element that the comment names for its CPU time comes with the programs that used what it added, where the captures say so.

## Out of Scope

Which source file or test. A verdict: the programs explain one and give none.

## Acceptance Test

On the bundles of the three rounds the program that was planted is named in each element that CPU time names. Mutation: the largest program is named in place of the one that grew (red).

## Outcome (round 356, 2026-12-30)

**The close**, by the kit's own command. The comment names three elements at most, so 27 of the plan's 34 are in it:

```text
$ python3 docs/audits/data/round-356/comments.py BUNDLES
  16  slowed reviews: elements named by CPU time          11  slowed nights: elements named by CPU time
  16  slowed reviews: elements whose program is said      11  slowed nights: elements whose program is said
  16  slowed reviews: and it is the planted one           11  slowed nights: and it is the planted one
```

The review with a costlier compiler flag now says:

```text
What used the added CPU time: in `components/libcamera.bst` `cc1plus` +883.9s (244 runs, usually 244); in `components/gtk3.bst` `cc1` +648.6s
(1,138 runs, usually 1,138); in `components/modemmanager.bst` `cc1` +312.8s (408 runs, usually 408).
```

**What it does not show.** These slowdowns were planted, and each is one program. How often a real one is spread over several is not measured; the line says so where it is.

**Mutations**, each alone, over the same guards:

```text
any program will do                        1 failed   the largest is named, not what grew        1 failed
the machine is left out                    1 failed   each build's speed is left out             1 failed
one is always named                        2 failed   spread is not said                         1 failed
one earlier build is enough                1 failed   unreadable programs end the CPU reading    2 failed
the line is not in the comment             9 failed
```

**Deviation:** none.

**Beside `UX-4321`**, which counts a threaded linker that older captures do not: an element read without its linker's part gives no program and no queue, for both hold the linker's. A build that did not count it is read beside those that did not. Mutations, each red: the programs kept, the queue kept, this build alone read so, each earlier one alone.
