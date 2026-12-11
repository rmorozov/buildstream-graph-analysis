# UX-2014: the project.conf reader raises on a conf that is not a mapping

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker brk402b on #402 `a51d6297` (2026-12-07, suspect; `/mnt/project-files/steward-breaker-2026-12-04/brk402b/REPORT.md`); reproduced on main `a9a73860` 2026-12-08 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_an_unreadable_project_conf_reads_as_no_declaration.py`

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

## Outcome (round 215, 2026-12-11) — 🟢 Done

**Premise:** held — all six cases raised through both callers.

### The gap, measured

```text
$ python3 measure.py  # scratch, the guard's scenario; run in a main ca6573be worktree, then on the branch
UX-2014 list      RAISES AttributeError        doctor RAISES AttributeError
UX-2014 scalar    RAISES AttributeError        doctor RAISES AttributeError
UX-2014 varscalar RAISES AttributeError        doctor RAISES AttributeError
UX-2014 varlist   RAISES AttributeError        doctor RAISES AttributeError
UX-2014 nonutf8   RAISES UnicodeDecodeError    doctor RAISES UnicodeDecodeError
UX-2014 dir       RAISES IsADirectoryError     doctor RAISES IsADirectoryError
```

The reader read the root and `variables` as mappings and caught only `yaml.YAMLError`.

### After

```text
UX-2014 list      None                         ['jobserver-conf']
UX-2014 scalar    None                         ['jobserver-conf']
UX-2014 varscalar None                         ['jobserver-conf']
UX-2014 varlist   None                         ['jobserver-conf']
UX-2014 nonutf8   None                         ['jobserver-conf']
UX-2014 dir       None                         ['jobserver-conf']
```

`project_conf_variables()` in `bst_extract_run.py` returns `({}, why)` for a root or `variables` that is not a mapping, a decode error or an OSError; both readers see no declaration, and the doctor adds one `jobserver-conf` warn naming the file and why. A readable conf, empty included, adds no check.

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | root check -> `if False:` | list, scalar, 4 of 15 |
| A2 | `variables` check -> `if False:` | varscalar, varlist, 4 of 15 |
| A3 | catch narrowed to `yaml.YAMLError` | nonutf8, dir, 4 of 15 |

### Deviation from the Required Fix

The mutation the row names (narrowing `_declared_jobserver_env`'s catch) no longer applies: the fix is in the reader, so its three branches are mutated instead. A YAML syntax error, `[]` before, now also gets the doctor's warn.

```text
touching selector (282 files) at ca6573be: 7530 passed, 79 skipped; 13 red only before `dev_records.py fetch`, 100/100 after
```

Codex on #415: an empty list at the root or under `variables` is now an error, not an empty declaration; only an empty document reads as absent; a present `variables:` with no value is an error too. Three new cases, red with `or {}` restored.
