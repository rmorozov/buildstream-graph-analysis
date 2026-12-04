# UX-1653: DTLTO is read against the static pin and no jobserver on a real ThinLTO element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1652` | **Found by:** Ruslan's DTLTO thread, 2026-12-04 (prototype and readings: /mnt/project-files/dtlto-2026-12-04/) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:a 16-core host with LLVM >= 21

**Guard:** none — a reading row

## Motivation

The prototype's 12-module fixture shows the mechanism, not the saving. The pin is static: beside two
burners it stayed at width 2 after they finished, where DTLTO grew to 4 (cores busy 3.22 vs 3.66).
Whether that matters depends on how long a real link's backends overlap other jobs.

## Decomposition

surfaces: `tools/check_jobserver_width.py`'s arms, a ThinLTO fixture element in `bst-examples`
guards: none — the inputs are three arms (off, pin, DTLTO) on two hosts (container, owner 16-core)
track: judgement — which real element's final link is long enough for the arms to differ

## Required Fix

Three arms in one capture each, off / pin / DTLTO, on an element whose final link is ThinLTO with lld >= 21:
the container fixture first, then LLVM built `-DLLVM_ENABLE_LTO=Thin` on the owner's host. Read peak width,
cores busy and the link's backend span; check fdsdk's LLVM version before using it.

## Out of Scope

Wall time as the verdict: the peak and cores busy are the signal.

## Acceptance Test

The three-arm table pasted with commands and hosts; DTLTO's peak <= -jN on every arm that runs it.

## Outcome
