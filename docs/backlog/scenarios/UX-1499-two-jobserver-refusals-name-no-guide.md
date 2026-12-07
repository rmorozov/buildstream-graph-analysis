# UX-1499: two jobserver refusals shipped in round 180 and no guide names them: the open-file limit, and a width of 0 or less

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-1464, UX-1465 | **Found by:** review 42 (2026-12-01) | **Serves:** `--jobserver N --plan` on a large project, and a script that passes `--jobserver 0` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_jobserver_refusals_are_in_the_guide.py`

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

## Outcome (round 200, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
$ grep -rn "RLIMIT\|ulimit\|open files\|capture fewer\|open-file limit" docs/guides docs/design docs/README.md README.md   # main 3ca511e7
(no output)
$ bga capture run --jobserver 0 /tmp out.json -- true 2>&1 | tail -1
bga capture run: error: argument --jobserver: '0' is not a width the pool can honour (a positive integer)
$ bga snapshot --jobserver 0 -- true 2>&1 | tail -1
bga snapshot: error: argument --jobserver: '0': a width the pool cannot honour (use off, auto or a positive integer)
```

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_jobserver_refusals_are_in_the_guide.py
4 passed in 0.27s
```

`cli.md`'s `--jobserver` entry names the positive-integer floor and both parsers' words; its `--plan` entry names
one descriptor per element (two under admission) plus 128 spare, the raise to the hard limit and the refusal's
words; `jobserver.md`'s "What not to do" carries one paragraph. The guard reads each raise's literal text with `ast`.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| M1 | `bga snapshot`'s refusal reworded ("cannot hold") | 1 of 4 |
| M2 | the tracer's refusal reworded | 1 of 4 |
| M3 | the open-file refusal's `ulimit -n` clause reworded | 1 of 4 |
| M4 | both guides as on main | 4 of 4 |

### Breaker (round 200)

The breaker's mutant `"{elements} sandboxes need"` passed: fragments under four words were dropped. Two words now
count; the width parsers keep their `honour` fragment and assert one is there. M5 (that mutant) reddens 1 of 4.
It also found the proxies, and so the open-file refusal, run under `BGA_ADMISSION=1` with no `--plan`
(`rank_admission` falls to cached logs or the graph): both guides say so.

### Deviation from the Required Fix

The refusals live in `tools/bga_snapshot.py` and `tools/bst_native_build_tracer.py`, not `bga/cli.py`; the
guard reads them there. No element count is quoted for a 1024 limit: the need adds the descriptors already open.
