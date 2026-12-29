# UX-3747: no shell script is linted, the wrappers in the user's sandbox included

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the quality gates audit of 2026-09-29, draft G3; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_shell_bga_ships_is_linted.py`

**Raises:** `tools/jobserver/client/wrappers/_common.sh`

## Motivation

bga puts shell wrappers for `make`, `ninja`, `ctest`, the compilers and the linkers into the user's sandbox (`tools/jobserver/client/wrappers/`). `make lint` runs ruff and
PyMarkdown; no workflow or make target names `shellcheck`, and faults in these scripts are still found by attack passes.

## Decomposition

surfaces: `Makefile` `lint`, `pyproject.toml`'s dev extra and the lock, the wrappers
inputs: `sh` scripts with no suffix; sourced `_common.sh`; bash scripts under `tools/`
track: judgement: which findings hold for dash and bash and which are switched off, with a reason each

## Required Fix

`make lint` runs a pinned `shellcheck` over the shipped wrappers and `tools/*.sh`, each switched-off code with its reason.

## Out of Scope

The examples' and audits' scripts and the workflow files: they run on no user's host.

## Acceptance Test

An unquoted variable planted in `make`'s wrapper turns `make lint` red; the tree is clean; a new wrapper without a suffix is covered without editing a list.

## Outcome

```text
$ python3 -m pytest -q tests/unit/test_the_shell_bga_ships_is_linted.py
16 passed in 31.51s
$ make lint-shell; echo rc=$?
rc=0
$ sed -i '$a echo $planted' tools/jobserver/client/wrappers/make && make lint-shell
     ^------^ SC2086 (info): Double quote to prevent globbing and word splitting.
make: *** [Makefile:156: lint-shell] Error 123
```

`make lint` and `make push-check` run `lint-shell`: shellcheck 0.12.0 from the dev extra, over every script of `tools/` and `examples/ci/` that its first line or its `.sh` names, git-tracked or new. 19 files, 3.3 s.
A wrapper with no suffix needs no list. `jobserver_pool.py` is left out: it is Python after its 15th line, and shellcheck cannot parse that.

What it found, and what was done:

```text
SC2086   12   one was a fault: PATH split without `set -f`, so a directory `[ab]` was read as `a` and its tool ran. Fixed; the others split on purpose, said at each
SC2337    1   `marked | grep -q` under pipefail in the pilot kit: a match could read as none. Fixed
SC1007   56   `a= b=`: off, in .shellcheckrc
SC1090   12   `_common.sh` found at run time: off, it is read by itself
others   14   text for an eval, a set of characters, one set by eval, bash's own variable: said at each
```

| mutation | reddened |
|---|---|
| `lint` without `lint-shell` | its test |
| no suffix rule, no first-line rule, tracked files alone, `examples/ci` left out | 1, 7, 10 and 1 cells |
| the Python file read too | 11 cells |
| SC2086 off for all | 11 cells |
| `set -f` taken out | both shells' cells |
| another version in the lock | the version's cell |
| a check switched off with no reason | its cell |

**Deviation:** `examples/ci/bga-pilot.sh` is in, though Out of Scope names the examples: it is the pilot kit, and it runs in a user's CI. `farm/recc` is in too, for the reason the wrappers are.
