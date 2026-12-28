# UX-2656: no design page names the capture's one signal owner, its stdio sink or its process tree

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 55, 2026-12-22 | **Serves:** a session about to change a capture's teardown | **Topic:** docs | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

Round 241 closed `UX-1931` by giving every capture process one owner of SIGHUP, SIGINT and SIGTERM
(`tools/capture_owner.py`), a sink for stdout and stderr (`tools/stdio_sink.py`) and a reader of which processes are the
capture's (`tools/process_tree.py`). A new wait or `finally` in the tracer, the snapshot or the doctor has to know the owner's
three modes, or it raises where a signal must only be recorded:

```text
$ git grep -c "capture_owner\|stdio_sink\|process_tree" -- docs/design/architecture.md docs/design/areas docs/design/capture-workflow.md; echo rc=$?
rc=1
$ git grep -l "capture_owner" -- tools | wc -l
6
```

`cli.md` says what a Ctrl-C does and fixing-guide §6 gives each module one line. The modes are in the module's docstring.

## Decomposition

surfaces: `docs/design/areas/tools.md` (a section on a capture's signals and streams)
guards: none
gap: a shipped mechanism on no design page; `UX-2288` is the same gap for the patched pool, the keeper and the lab
track: judgement

## Required Fix

One short section in `areas/tools.md`: the owner is per process and nested entries find it; what OPEN, HELD and CUTTABLE
do; which signal sets the exit status; what a stop ends for a direct `bst` and for a wrapper. It cites `UX-1931`.

## Out of Scope

`architecture.md`, whose Verification Log needs `UX-2288`'s entry; the owner's behaviour.

## Acceptance Test

`git grep -c "capture_owner" -- docs/design/areas/tools.md` reads at least 1, and `test_docs_links_and_commands.py` is green.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
