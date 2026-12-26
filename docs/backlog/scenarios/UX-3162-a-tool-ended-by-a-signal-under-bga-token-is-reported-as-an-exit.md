# UX-3162: a tool ended by a signal under `bga-token run` is reported as an ordinary exit

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2758`'s breaker, round 281, 2026-12-23, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — joined into UX-3767; the guard is that row's

## Motivation

`bga-token run` ends with 128+n where the tool it ran died of signal n. A ninja killed by its own rule, under `--jobserver 3`,
read as Python's `returncode`:

| signal | no capture | with the jobserver |
|---|---|---|
| SIGXFSZ | -25 | 153 |
| SIGSEGV | -11 | 139 |

A shell shows one number for both. A caller that reads the wait status, as Python does, sees another end. The same path and class
as round 245's Low (a token home before the sandbox has gone), and another defect.

## Decomposition

surfaces: `tools/jobserver/client/token.c`
input classes: `run`, `as`, `relay`; a signal that dumps core and one that does not; a signal ignored on entry
gap: a wrapper changes how the tool it stands for ends

## Required Fix

`tools/jobserver/client/token.c` returns its tokens, then ends by the signal that ended its tool, as `spine.c` does.

## Out of Scope

Round 245's Low.

## Acceptance Test

The wait status of each wrapped tool ended by a signal equals the bare tool's, in this container; a mutation that returns
128+n reddens it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
