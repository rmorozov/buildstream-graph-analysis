# UX-2200: a shell wrapper named `bst` is refused for an interpreter that is executable

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** walk seed 11, finding 5 (2026-12-16) | **Serves:** R2 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_refused_bst_names_why.py`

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

## Attacks

### Pass 1, on the Decision (breaker design pass, `e10c650d5`)

Probes over `/tmp/claude-0/r224-brk-design/w/` (`kinds.py` calls `bst_patch._pip_script_python`); none in the repo.

1. route · the wrapper branch reads a `cmd[0]` nothing resolved: `_pip_script_python` stats unguarded
   (a missing path raises `FileNotFoundError`, reproduced) and is only safe today because `launch` calls it after
   `which` found the file; an `open` before the `S_ISREG` test blocks on a FIFO (`open(fifo).read(4096)`, killed
   by `timeout 3`, rc 124). `-- ./buid.sh` would trace back where it now refuses. **Medium.** Resolve `cmd[0]` as
   `launch` does (cwd + PATH, `which`, realpath) and give not found / not a regular file their own reasons first.
2. route · `#!/usr/bin/env bash` and `#!/usr/bin/env -S bash -e` wrappers read today "its #! line is a shell or
   wrapper, or takes arguments"; a `script_kind` naming `basename(shebang[0])` names `env`, not the shell, and
   the guard has neither. **Low.** Read env's first non-option argument; add one env case to the guard.
3. route · a one-line `#!/bin/sh` (no newline, no line 2) misses the sh branch (`len(lines) > 1`) and keeps the
   else reason; `#!/bin/sh\r\n` is named a shell script by `split()` though the kernel cannot exec it
   ("cannot execute: required file not found"). **Low.**

Tried with no break: ELF and NUL-led binaries read "no #! line"; nix `#! /nix/store/...-bash/bin/bash -e` parses
past the space; a pip trampoline whose python is gone keeps "not an executable path", as the Route intends.

## Outcome (round 224, 2026-12-18) — 🟢 Done

**Premise:** held. A `#!/bin/sh` wrapper named `bst` read "its interpreter is not an executable path"; one named
otherwise read "needs `bst` itself after --, not a wrapper command" with no remedy.

### The gap, measured

```text
$ python3 -m tools.bst_native_build_tracer run --jobserver 4 --bst-patch jobserver . o.json -- ./bst build t.bst   (3cd32b892; #!/bin/sh, line 2 not pip's)
bga: --bst-patch: .../w/bst is not BuildStream's pip console script (its interpreter is not an executable path); name the venv's bin/bst after --
$ ... -- ./buid.sh t.bst      (also ./build.sh, a shell script)
bga: --bst-patch: needs `bst` itself after --, not a wrapper command; nothing was captured
```

### After

```text
$ ... -- ./bst build t.bst
bga: --bst-patch: .../w/bst is not BuildStream's pip console script: a shell script (#!/bin/sh), not pip's exec trampoline; name the venv's bin/bst after --
$ ... -- ./buid.sh t.bst
bga: --bst-patch: needs `bst` itself after --, not a wrapper command (`./buid.sh` was not found); name the venv's bin/bst after --; nothing was captured
$ python3 -m pytest -q tests/unit/test_a_refused_bst_names_why.py tests/unit/test_the_bst_patch_refuses_moved_code.py
71 passed, 1 skipped
$ python3 -m pytest -n 2 -q (the five guard files)
111 passed, 1 skipped
```

One reader, `bst_patch._kind(head)`: ELF, no `#!`, CRLF, `env`'s first non-option argument (`-S`, `NAME=VALUE`, `-u X`
skipped), else the program; `sh` reads "a shell script (#!/bin/sh)", the rest "a bash script". `describe(cmd0, env, cwd)`
resolves like `launch` (cwd + PATH, `which`, realpath, now `_resolve`) and gives not found / not a regular file / not
executable their own reasons before any open; `_head` stats before `open`, so a FIFO is never opened. The tracer passes
PROJECT_DIR as `cwd`, and so does `bga snapshot` (unreachable by text there: its own wrapper gate fires first, so a spy on the call guards it).
`describe` reaches the tracer through `tools/jobserver/__init__.py` (`bst_patch_describe`), never the submodule. A dangling symlink reads "is a dangling symlink"; `#!/usr/bin/env` alone "env with no program". `_pip_script_python` no longer raises on a missing path. A trampoline
whose python is gone keeps "not an executable path" (a test).

### Mutations verified red and reverted

| # | mutation | reddened |
|---|---|---|
| A | the sh branch falls through to "not an executable path" | 2 failed (`bst` named: sh, one-line sh) |
| B | no remedy in the wrapper branch | 10 failed (every `build.sh` case, misspelt, FIFO/dir, end to end) |
| C | `_program` does not read `env` | 4 failed (env bash, env -S bash -e, each name) |
| D | CRLF not read | 2 failed |
| E | `describe` ignores `cwd` | 10 failed |
| F | `_head` opens before `S_ISREG` | 2 failed by the 10 s timeout (this guard and the UX-2212 FIFO test) |
| G | `describe` reads `cmd0` as given, no resolution | 11 failed |
| H | the tracer passes no `cwd` | 1 failed, 80 passed (the relative-wrapper test) |
| I | `bga_snapshot.py` drops `project` as `cwd` | 1 failed, 7 passed (`test_the_refusal_is_asked_against_the_project_not_the_cwd`) |
| J | `_program` skips no `-u NAME` argument | 2 failed, 29 passed (`env -u NAME bash`: a "FOO script") |
| K | `_program` skips no `-C dir` argument | 2 failed, 29 passed |
| L | `#!/usr/bin/env` alone reads "a env script" | 3 failed, 28 passed |
| M | a dangling symlink reads "not a regular file" | 1 failed, 30 passed |
| N | the tracer imports `.jobserver.bst_patch` by submodule | 1 failed, 10 passed (`test_only_the_tracer_reaches_the_jobserver`) |

### Deviation

Two refusal formats changed: `launch`'s "(why)" is ": why" (a kind carries its own parentheses). `bga_snapshot.py` is
touched (one argument: `project` as `cwd`), undeclared: its preflight already reads against `project`, so the refusal
must. `bst_patch_refusal` takes `cwd` and loses `switch` (5 parameters, no PLR0913 entry): its callers test `args.bst_patch`
themselves; the absent-switch assert moved out of the unit test (`tracer.main` runs it unflagged). `dev_sizes.py --adopt --force`: `bst_patch.py` grew 272 -> 342 lines, the tracer 12717 -> 12719 (longest function 668 -> 670), `bga_snapshot.py` by 0.
