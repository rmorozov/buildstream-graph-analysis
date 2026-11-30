# UX-1406: two pinned install sites are outside the pin guard's reach, so they drift a release behind in silence

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-939 | **Blocks:** — | **Found by:** the weekly release-watch routine, 2026-11-30 — the 2.8.1 → 2.8.2 bump's own `git grep 2.8.1` found two literal install sites the guard does not read | **Serves:** every capture and probe that installs BuildStream, and the next bump | **Topic:** guards | **Area:** tests | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_pinned_bst_is_the_documented_one.py`

## Motivation

`UX-939`'s guard reads two files by name: `ci.yml`, which carries the
pin, and `real-project-capture.yml`, the one file that existed then and
cannot read another workflow's `env:`. Two more install sites have
landed since, and the bump that moved the pin to 2.8.2 found both still
on 2.8.1:

```text
$ git grep -nI '2\.8\.1' -- .github .circleci tools bga
.circleci/real-project-capture.sh:76:   after this line moved is on 2.8.1, and `run_context` records
.circleci/real-project-capture.sh:84:pip install 'BuildStream==2.8.1' 'buildstream-plugins==2.8.0' dulwich requests
.github/workflows/codspeed-probe.yml:65:  pip install -q 'BuildStream==2.8.1' 'buildstream-plugins==2.8.0'
.github/workflows/codspeed-probe.yml:71:  # UX-1009: bst 2.8.1's aarch64 install has no buildbox-casd/
```

The guard was green on all four clauses while two of the four sites
named a version CI does not run. That is `UX-939`'s own finding - two
pinned sites, two versions - one level up: the row fixed the sites it
could see and named them, so the register of sites became the thing
that drifts.

A second hole, found by mutating the new clause rather than reading it:
the floor check asked whether the *line* contains `==`. A line that
installs `buildstream` bare and `buildstream-plugins==2.8.0` beside it
has an `==`, so M5 below passed against the old clause too.

## Decomposition

Input classes: a site that reads `${BST_VERSION}`; a site that repeats
the version literally; a site with a bare requirement; a site with a
floor; a site nothing has added yet.

## Required Fix

The guard finds the sites instead of being told them: every runnable
file (`.github/`, `.circleci/`, `tools/`, suffix `.yml`/`.yaml`/`.sh`)
whose line installs BuildStream must name the pin, as `==<pin>` or
through `${BST_VERSION}`. The floor clause reads the requirement, not
the line. One named list survives, as the floor of discovery rather
than its scope: a glob that stops reaching the four known sites reds.
`pyproject.toml`'s extras floor - `UX-939`'s own cause - is asserted
equal to the pin.

## Out of Scope

The claims register's `VERSIONED` pattern, which sees `BuildStream
2.8.1` and not `bst 2.8.1`, so two provenance lines in `tools/` escape
its per-line completeness: `UX-1407`.

## Acceptance Test

With `BST_VERSION: "2.8.2"`, the guard is green; returning either newly
found site to 2.8.1, unpinning either requirement while its neighbour
keeps a pin, or pointing the scan away from them reds it.

## Outcome

**The gap, measured.** The guard read 2 of 4 install sites. Both
unread ones named 2.8.1 against a pinned 2.8.2 - the pasted grep in
Motivation - and the suite was green:

```text
$ python3 -m pytest tests/unit/test_the_pinned_bst_is_the_documented_one.py -q
4 passed in 0.22s
```

**The close, measured.** The scan finds every install line in the
runnable tree; the sites are discovered, not listed:

```text
$ python3 -m pytest tests/unit/test_the_pinned_bst_is_the_documented_one.py -q
6 passed in 0.12s
```

| # | mutation | reddened |
|---|---|---|
| M1 | `BST_VERSION` moved to 2.8.0 | the document, literal and floor clauses (3) |
| M2 | one exercised line moved to 2.8.0 | the document clause |
| M3 | `.circleci/real-project-capture.sh` back to 2.8.1 | the literal clause |
| M4 | `codspeed-probe.yml` back to 2.8.1 | the literal clause |
| M5 | that install bare, `buildstream-plugins` still pinned | the floor clause |
| M5b | that install a `>=` floor | the floor clause |
| M5c | both requirements unpinned | the floor clause |
| M6 | the extras floor moved to 2.8.1 | the extras clause |
| M7 | `RUNNABLE_ROOTS` pointed at `docs/` | the reach clause |
| M8 | `BST_VERSION` deleted | four clauses |

M3 and M4 are the drift this row was filed for, replayed. M5 is the
one that mattered: it passed against the clause as written, and the
requirement-level read is what reddens it. M7 is the new failure mode
the discovery introduces - a scan that reaches nothing asserts nothing -
so the four known sites are a floor the glob must clear.

**The price, measured.** A tree-walking guard is a census member:
`test_the_selector_carries_the_census.py` reddened on the new file
because no grep selects it, so it is declared in `tests/tiers.py`'s
`CENSUS` and the three bounds that read that set move with it -
`CENSUS_FLOOR` 36 -> 37, `HANDFUL` 50 -> 51, and the selection shape
`{median 43, p90 73, max 226}` -> `{44, 74, 227}`, since every mapped
module now carries one more file. The set reads 37 files, 2495
tests/35.5s at `-n auto`, load 1.5 (was 36 files/2445 tests). That
cascade is the honest cost of discovery over a list, and it is four
registers rather than one line.

**Deviation.** The row rides the release-watch bump rather than a
round: the drift it fixes is live on `main`, and the bump is what
measured it. The two stale comments beside those install lines moved
with their pins; `tools/bst_show_to_graph.py:86` did not, because its
`bst 2.8.1` is when a duration was measured, not what anything
installs.
