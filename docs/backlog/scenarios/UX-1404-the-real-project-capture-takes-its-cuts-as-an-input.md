# UX-1404: the real-project capture takes its cuts as an input, so a second target can be captured

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 3 on fdsdk, 2026-11-28 (Ruslan's thread) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_capture_takes_its_cuts_as_an_input.py`

## Motivation

`.github/workflows/real-project-capture.yml` hardcodes eight `--cut` elements. A target whose closure lacks one (fdsdk
`components/llvm.bst`, which needs only runtime-minimal, cmake and python3-minimal) fails in `tools/bst_rebuild_set.py` with
`KeyError: cut elements not present in the graph`. A public LLVM case is the owner's wanted showcase.

## Decomposition

Surfaces: the workflow's inputs and "Compute the rebuild set" step. Classes: default (unchanged), a custom cut list, a cut absent from
the closure.

## Required Fix

A `cuts` dispatch input (space-separated, default the current eight); an absent cut is a named error before any build.

## Out of Scope

Choosing the LLVM cut; a per-runner host class pin.

## Acceptance Test

A dispatch with `target: components/llvm.bst` and `cuts: components/llvm.bst` reaches the build step (dispatched and read from a container through the jobs API); the scheduled run's
rebuild set is byte-identical to before.

## Decision

```text
Route:     a `cuts` dispatch input, default "" meaning the eight; the eight live once in
           `env CUTS: ${{ github.event.inputs.cuts || '<eight>' }}` (a schedule supplies no inputs); "Compute the rebuild
           set" expands CUTS into --cut args plus --cut "$TARGET" and gets `shell: bash`
Finding:   the named error exists (bst_rebuild_set.py:132, test_rebuild_set.py:143) but the step runs `bash -e` without
           pipefail, so `| tee` exits 0 with an empty rebuild-set.txt; `shell: bash` (-eo pipefail) is the mechanism
Rejected:  the default holding the eight (a second copy); a committed cuts file + flag; a Python pre-check step
Files:     .github/workflows/real-project-capture.yml (~+6/-8), tests/unit/test_the_capture_takes_its_cuts_as_an_input.py
Guard:     that file - `cuts` is a dispatch input; no literal `--cut components/` in the step; the step's shell is bash;
           inputs 8->9 (limit 10); no blank line in the description (test_the_capture_doc_reads_its_workflow.py:67)
Mutation:  remove `shell: bash`; re-hardcode one cut; delete the input - each reddens
Identity:  old and new expansions through tools.bst_rebuild_set on cap783 graph-declared.json, equal sha256 in the Outcome
Class:     product
Split:     one track
Question:  none; if a push is refused for workflow permission, the patch goes to Ruslan and the row stays open
```

## Outcome

**Gap measured.** `grep -c -- '--cut components/' .github/workflows/real-project-capture.yml` read 8 in the step; no `cuts` input.

**Close measured.** Old (eight literal `--cut` + `"$TARGET"`) and new (`$CUTS` expanded into `cut_args` + `"$TARGET"`) through
`python3 -m tools.bst_rebuild_set` on cap783 `graph-declared.json` (target components/libxml2.bst), 25 lines each:

```text
old  4c71b771172ea65e651ff637bc78e867caf35fb6d17e668d3fbf8c004ec9b39e
new  4c71b771172ea65e651ff637bc78e867caf35fb6d17e668d3fbf8c004ec9b39e
```

Inputs 8 -> 9. A whitespace-only `cuts` is truthy and would drop the eight; the step now exits 1 with `cuts names no element`.
The guard parses the YAML, pins the default against the eight in `git show d80f63af:.github/workflows/real-project-capture.yml`,
and runs the step under `bash -eo pipefail` with a stub `python3`.

```text
python3 -m pytest -q -n 2 tests/unit/test_the_capture_takes_its_cuts_as_an_input.py tests/unit/test_the_capture_doc_reads_its_workflow.py \
  $(ls tests/unit/*workflow*.py tests/unit/*capture*.py | sort -u)      -> 327 passed, 4 skipped (before the rework)
python3 -m pytest tests/unit/test_the_capture_takes_its_cuts_as_an_input.py tests/unit/test_the_capture_doc_reads_its_workflow.py -q   -> 16 passed
```

**Live dispatch reading:** run 46186931388 (783dba2b incremental b4, AMD EPYC 9V74), `target=components/llvm.bst cuts=components/llvm.bst`: `rebuild-set.txt` holds exactly `components/llvm.bst` (1 line), `traced_build_exit=0`; the duplicate `--cut` the step appends for the target is harmless (`rebuild_set` walks a set). An 8-character `fdsdk_ref` fails the clone (run 46186521170) - dispatch the full sha.

**Mutations** (guard file, 8 tests):

| mutation | result |
|---|---|
| M3 `# shell: bash` (comment, no key) | 1 failed, 7 passed |
| M5 `--cut "components/ninja.bst"` quoted hardcode | 2 failed, 6 passed |
| M8 env CUTS = the literal eight, input ignored | 2 failed, 6 passed |
| M10 `nina.bst` typo in the default | 1 failed, 7 passed |
| whitespace guard removed from the step | 1 failed, 7 passed |
| reverted | 8 passed |

**Deviation:** the input defaults to `""` (the eight live once in `env CUTS`, per the Decision) where the Required Fix says "default the current eight"; the rebuild set is byte-identical either way.
