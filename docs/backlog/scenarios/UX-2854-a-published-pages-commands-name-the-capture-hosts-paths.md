# UX-2854: a published page's commands name the capture host's paths

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R1, R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_page_names_the_run_where_its_reader_is.py`

## Motivation

A page or report made from a downloaded capture prints commands to copy such as `bga blast ... capture/run`, and paths
under `/home/runner/work/...`. Neither exists for the person who reads it, so "Copy command" copies a failure.

## Decomposition

surfaces: the page's and the report's command builder
inputs: a run in the reader's store, a downloaded one, an exported page
journey: reading someone else's capture; beside `UX-1680`
gap: the command is right only on the machine that made it

## Required Fix

Where the run's directory is not one this machine can open, the command shows a placeholder for it and says what to
put there. The export does the same.

## Out of Scope

Rewriting paths inside the capture.

## Acceptance Test

A page exported from a run and opened elsewhere has no command with the first machine's path; restoring the recorded
path reddens it.

## Outcome (round 264, 2026-12-23)

A served page's commands name the run it serves; an exported page's name `RUN`, and one line under the next steps
says what it stands for. A store run keeps `@<stamp>`. The path of a Plane 2 report beside the run follows the run.
`run_instance` keeps the recorded path, which is a fact about the capture.

`python3 -m bga.cli view /root/walk5/E/run --export page.html`, every `code` that starts with `bga` and names a run:

```text
before  bga blast components/_private/cmake-stage1.bst capture/run
        bga correlate /home/runner/work/…/capture/run /home/runner/work/…/capture/native-report.json
after   bga blast components/_private/cmake-stage1.bst RUN
        bga whatif --drop-edge components/doxygen.bst components/libxml2.bst RUN
        bga correlate RUN RUN/../native-report.json
        RUN in a command stands for this capture's run directory on your machine: the one that holds graph.json and trace.json.
```

`python3 -m pytest -q -n0 tests/unit/test_a_page_names_the_run_where_its_reader_is.py` prints `5 passed`; under each
mutation:

| mutation | output |
|---|---|
| the export keeps the served path | 1 failed, 4 passed |
| the page serves the recorded path | 1 failed, 4 passed |
| a run named by one word is replaced in prose too | 1 failed, 4 passed |
| the word is not explained | 1 failed, 4 passed |

Deviations: the page's what-if box printed the directory's name, `bga whatif run`, and now prints the same word. The
export's data budget moved 107,000 -> 108,000: macro_micro measures 107,124 B, 107,542 before this commit.
