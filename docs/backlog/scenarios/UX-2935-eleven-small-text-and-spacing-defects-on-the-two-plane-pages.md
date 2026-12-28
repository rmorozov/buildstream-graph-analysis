# UX-2935: eleven small text and spacing defects on the two-plane pages

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the `bga view` design review, round 266, 2026-12-23 (`/mnt/project-files/view-ui-review/round-266/`) | **Serves:** R1 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_page_says_it_in_the_readers_words.py`

## Motivation

Read on F, N, S and D:

```text
run opened by a relative path   "run it in .."                      reads as the parent directory
runbook                         the copy button touches the command, 0 px apart at 1440
time concentration              "( 56.2% of path)"                  a stray space
Plane 2 coverage                "120,025 processes ... 120025 of them"
CPU total, blast search         "1036 could not be read", "Rebuilds 1335"
blast search                    "not measured (--no-cost, or no run)" on a page that has a run
pruning edge                    "-78.3% of the replayed build is pulled in"
starved elements                "across these 1 waiting element"
serial stretch                  the command is cut: "--install --forc."
clock agreement                 columns "Span s", "Bst elapsed s"   a unit in the label (§4b)
rail                            "· save trace" starts a line with its separator
```

F, L, D: freedesktop-sdk captures 50603910266, 47211049173, 46757126385; S: `bga gen-synthetic --store --seed 1 --layers 40
--width 60 --workload binaries`; N: the 300-element project, 4 builders x 4 jobs on 4 cores. Page code: PR 470 at `8eaa1ca87`.

## Decomposition

surfaces: the sentences in `bga/findings.py` and `bga/schemas.py`, the rail and runbook styles
inputs: a count over 999, a count of one, a relative run path, a command longer than its bound
journey: a first reading of the page
gap: each string is built beside the formatter it should use

## Required Fix

Each line above reads correctly: counts carry separators, a plural follows its count, a cut command says it is cut,
and the project path is absolute.

## Out of Scope

`UX-2853`'s fold labels and `UX-2854`'s foreign paths.

## Acceptance Test

The rendered-strings guard finds none of these on the two-plane fixture; restoring any one reddens it.

## Outcome (round 268, 2026-12-23)

Before is `8eaa1ca87`, after is this commit; read in the browser and in `bga analyze`.

```text
"run it in .."                       the project's absolute path
"( 56.2% of path)"                   "(56.2% of path)"
"120025 of them", "1036", "1335"     "all of them", "1,036", "1,335"
"--no-cost, or no run"               "not measured here: `bga blast` on this run gives the time"
"-78.3% of the replayed build"       "78.3% ..."
"these 1 waiting element"            "this 1 waiting element"
"--install --forc."                  cut between words, with " …"
"Span s", "Bst elapsed s"            "Plane 2 measured", "BuildStream logged", "Shorter by"
"· save trace", the copy button      no separator; a margin
```

`python -m pytest -q tests/unit/test_the_page_says_it_in_the_readers_words.py` prints `14 passed`; under each mutation:

| mutation | first red |
|---|---|
| counts without separators | `test_counts_commands_and_sizes_read_as_the_page_writes_them` |
| a silent cut | the same |
| sizes by 1000 | `test_a_size_reads_the_same_in_a_sentence_and_a_cell` |
| a relative project | `test_the_runbook_names_an_absolute_project` |
