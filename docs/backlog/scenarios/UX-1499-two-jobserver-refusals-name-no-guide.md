# UX-1499: two jobserver refusals shipped in round 180 and no guide names them: the open-file limit, and a width of 0 or less

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-1464, UX-1465 | **Found by:** review 42 (2026-12-01) | **Serves:** `--jobserver N --plan` on a large project, and a script that passes `--jobserver 0` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Checklist item 4, two shipped behaviours with no sentence outside their task
files:

```text
$ grep -rn "RLIMIT\|ulimit\|open files\|capture fewer\|open-file limit" docs/guides docs/design docs/README.md README.md
(no output)
$ sed -n 1341p docs/guides/cli.md | grep -o "\`N\` binds that many tokens"
`N` binds that many tokens
```

`UX-1464`: the tracer raises the soft `RLIMIT_NOFILE` to the descriptors a
proxy set needs (doubled under admission) and, when it cannot, refuses with a
`TraceError` naming both numbers and `ulimit -n`, before any FIFO exists
(`fit_proxies_under_fd_limit`, about 500 elements under a 1024 limit).
`UX-1465`: `bga capture run --jobserver 0` used to mean `off`; `0` and `-1`
now exit 2: `bga snapshot` says *a width the pool cannot honour (use off,
auto or a positive integer)*, the tracer's parser *is not a width the pool
can honour (a positive integer)*, and `cli.md:1341` still says `N` binds that many tokens with no floor.

## Required Fix

`cli.md`'s `--jobserver` entry names the positive-integer floor and the
refusal's wording; its `--plan` entry names the descriptor need (one per
element, two with admission), the automatic raise and the refusal;
`jobserver.md` carries one line for an operator who meets it.

## Out of Scope

The 64 KiB pipe limit and the vault's own descriptors; changing either
refusal.

## Acceptance Test

A guard reads the refusal's lead words from `bga/cli.py`/`tools/jobserver/fdlimit.py`
and finds them in `cli.md`; a reworded refusal reddens it.
