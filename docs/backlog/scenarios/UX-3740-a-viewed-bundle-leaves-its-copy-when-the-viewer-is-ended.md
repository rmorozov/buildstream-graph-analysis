# UX-3740: `bga view` on a bundle leaves its unpacked copy behind when a signal ends it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3310`'s Outcome, recorded and not fixed; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4 | **Topic:** store | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3774; the guard is that row's

## Motivation

`run_store._open_bundle` unpacks a bundle into a temporary directory and removes it through `atexit`, which a signal's default action skips. On `415f9cee5`,
`bga view P.tgz --no-browser`, the signal sent once it serves:

```text
SIGINT  -2  before ['bga-bundle-u2sxcvjv'] after []
SIGTERM -15 before ['bga-bundle-utsvo2bx'] after ['bga-bundle-utsvo2bx']
SIGHUP  -1  before ['bga-bundle-c9z6xst3'] after ['bga-bundle-c9z6xst3']
```

A closed terminal sends SIGHUP. Each copy is the whole capture, so a host many people view bundles on fills up.

## Decomposition

surfaces: `bga/run_store.py` `_open_bundle`; `bga/cli.py`, the `bga-bundles-` store of `compare --bundles`
inputs: SIGINT, SIGTERM, SIGHUP; a served view, a one-shot command
track: judgement: who owns the signal in a process that serves

## Required Fix

A command ended by SIGTERM or SIGHUP removes what it unpacked and still dies of that signal.

## Out of Scope

`kill -9`, which no process can answer. The copies earlier versions left: `rm` clears them.

## Acceptance Test

For each of the three signals, on a served view and on `compare --bundles`, the temporary directory is empty after the exit and the exit status is the signal's.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3774`](UX-3774-a-signal-leaves-a-directory-a-mount-or-a-process-behind.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
