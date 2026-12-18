# UX-2200: a shell wrapper named `bst` is refused for an interpreter that is executable

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** walk seed 11, finding 5 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write (`test_a_refused_bst_names_why.py`)

## Motivation

`--bst-patch` refuses a `#!/bin/sh` wrapper named `bst` with "(its interpreter is not an executable path); name the
venv's bin/bst after --". `/bin/sh` is an executable path; the refusal is right and its reason is not. A wrapper
under any other name gets only "needs `bst` itself after --, not a wrapper command", with no remedy, while the
not-found, `#!`-with-arguments and ELF refusals all carry it.

## Decomposition

Input classes: a POSIX shell wrapper; a wrapper not named `bst`; a nix wrapper. Journey: `bga capture run ...
--bst-patch jobserver -- <wrapper>`.

## Required Fix

Each refusal says what it read (a shell script, not BuildStream's console script) and names the venv's `bin/bst`.

## Out of Scope

Accepting wrappers; the launcher refuses them by design (`UX-2212`).

## Acceptance Test

A `/bin/sh` wrapper named `bst`, and one named otherwise, are refused naming the shell and the remedy (container).

## Decision

```text
Route:     one shebang reader, `bst_patch.script_kind(path)` ("a shell script (#!/bin/sh)", "a bash script", "an ELF
           binary", ...), is the reason in both refusals: `_pip_script_python`'s, where a sh script whose line 2 is not
           pip's exec trampoline reads as a shell script and "not an executable path" is left to a python shebang
           failing X_OK; and `bst_patch_refusal`'s wrapper branch, which gains `cwd=None` (the tracer passes
           PROJECT_DIR), names what cmd[0] is, and ends "name the venv's bin/bst after --"
Rejected:  dropping the wrapper branch for `launch` to judge every name - a pip script named otherwise passes a 30 s
           check then meets WRAPPER_JOBSERVER_REFUSAL; accepting wrappers - Out of Scope (UX-2212)
Files:     tools/jobserver/bst_patch.py, tools/bst_native_build_tracer.py, tests/unit/test_a_refused_bst_names_why.py
Size:      ~60 (15 code, 45 test)
Guard:     test_a_refused_bst_names_why.py - a #!/bin/sh wrapper named bst, the same named build.sh, a nix-style
           `#! .../bash -e` one: each refusal names the shell and the remedy, none says "not an executable path"
Mutation:  the sh branch falls through to "not an executable path" -> bst case reds; no remedy -> build.sh reds
Class:     product
Invariant: none
Proof:     none - one file's first 4 KiB, read before the pool opens; nothing shared
Split:     track A with UX-2199, one implementer; parallel with UX-2222, UX-2201; before UX-2223 (bst_patch.py)
```
