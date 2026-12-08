# UX-2014: the project.conf reader raises on a conf that is not a mapping

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, suspect; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); reproduced on main `a9a73860` 2026-12-08 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

`_declared_jobserver_env` (`tools/bst_native_build_tracer.py:2769`) catches `RuntimeError` only. Both the doctor
(`tools/jobserver_preflight.py:18`) and the capture (`:3208`) call it. On main `a9a73860`:

```text
$ python3 -c '...; _declared_jobserver_env(dir)'   # one project.conf per case
list       RAISES AttributeError 'list' object has no attribute 'get'
scalar     RAISES AttributeError 'str' object has no attribute 'get'
varscalar  RAISES AttributeError 'int' object has no attribute 'get'      (variables: 3)
varlist    RAISES AttributeError 'list' object has no attribute 'get'     (variables: [a])
nonutf8    RAISES UnicodeDecodeError 'utf-8' codec can't decode byte 0xff
dir        RAISES IsADirectoryError [Errno 21] Is a directory
```

Its docstring says it returns `None` when the declaration is absent or malformed. End to end is unread: `bst show`
runs first and likely refuses all six, so the doctor would say `jobserver-show FAIL` before the read.

## Decomposition

surfaces: `_read_bga_jobserver_env` (`tools/bst_extract_run.py`), `_declared_jobserver_env`
guards: the six cases above, through both callers
gap: a non-mapping root or `variables` is read as a mapping
track: bounded

## Required Fix

A `project.conf` that cannot be read as a mapping, or whose `variables` is not one, reads as no declaration (`None`),
and the doctor says it could not read the file.

## Out of Scope

`(@)` includes, `(?)` conditionals and `%{var}` expansion in `bga-jobserver-env` (doctor and capture agree; not a
failure).

## Acceptance Test

The six cases return `None` through `_declared_jobserver_env`, and `preflight()` with a stubbed `bst show` names the
unreadable file without raising. Mutation: narrow the catch back to `RuntimeError`, and the six red.

## Outcome
