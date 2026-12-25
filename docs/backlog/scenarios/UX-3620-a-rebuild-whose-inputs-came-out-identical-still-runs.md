# UX-3620: a rebuild whose inputs came out identical still runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 311's design, 2026-12-25 ([early-cutoff.md](../../design/early-cutoff.md)); waits for Ruslan's choice of route | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

27 to 32 points of a year's rebuilds on freedesktop-sdk repeat work on identical inputs, and BuildStream's local sandbox never asks whether it has run a command
before. A prototype `buildbox-run` on `PATH` that asks an action cache first, on GitHub's 4-vCPU runner:

```text
             full build   the update   answered   predicted by `bga cutoff`
meson 1.13.1     1162 s        342 s         42                          42
expat 2.11       1612 s       1168 s         33                          33
```

## Decomposition

surfaces: a new tool behind a boundary of its own, as the jobserver is; `docs/guides/`; the wheel's packaged tools
inputs: a hit; a miss; an evicted output; a failed command; a bind mount; an interactive shell; a dead, slow or read-only server; SIGTERM and SIGINT mid-command; two builds asking for one action at once; `--bst-patch`; BuildStream 2.8.0 to 2.8.2
gap: [`early_cutoff_run.py`](../../design/graph-narrowing/early_cutoff_run.py) is a prototype: its signal, server and packaging cases are unread
track: judgement, a systems lane: designed and attacked before it is built

## Required Fix

Off by default, one switch puts the wrapper in front of a build. A mode that reads and never stores, for review builds. A lookup that fails or
outlasts a bound runs the command. A build that must not reuse, such as a reproducibility check, can switch it off and is told how.

## Out of Scope

Patching BuildStream. Running a cache server. Naming answered elements in a capture: `UX-3621`, which ships with this one.

## Acceptance Test

On the toy project of `docs/audits/data/round-311-cutoff/mechanisms.sh` a tool change with the same output runs one command of three, and a header change reaches the top
element. With the server stopped mid-build the build succeeds. On freedesktop-sdk's expat update every output equals, byte for byte, that of
the same update built without the wrapper. A mutation that leaves the input tree out of the lookup's key reddens it.
