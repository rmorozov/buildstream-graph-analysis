# UX-1612: an OPENS record is not written for a long element name

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1564` | **Found by:** the round 188 breaker on da2526ea2, 2026-12-04 (F4) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

The OPENS header is composed into `header[256]` (`tools/native_trace/hook.c:951-960` at da2526ea2) and
`n >= sizeof(header)` skips the writev, while the window is still emptied, so the process's read set is lost.
`BST_TRACE_ELEMENT` of 100 characters gives START=1 END=1 OPENS=1; 180 or 250 give OPENS=0 (repro in the round-188
breaker report, `/mnt/project-files/round-188-breaker/`). Pre-existing; `UX-1564` closed the same invariant for
START and END by cutting the element.

## Decomposition

surfaces: the OPENS header writer in `tools/native_trace/hook.c`
guards: an OPENS record is written for any element and invocation length
gap: no test past 160 characters
track: judgement (cut the element as the START head does, or size the header from the inputs)

## Required Fix

An OPENS record is written whatever the element and invocation lengths, its header cut and marked as cut when it
cannot fit.

## Out of Scope

The START and END head (`UX-1564`).

## Acceptance Test

Elements of 180, 250 and 9000 characters each write one OPENS record with its paths. Mutation: the
`n >= sizeof(header)` skip restored (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): `cat r1` under the page hook, element of 20..9000 and 70000 chars: one OPENS with its path every time.

```text
9000 START 1 END 1 OPENS 1 hdrlen [9121] path 1
70000 START 1 END 1 OPENS 1 hdrlen [70121] path 1
```

Control: hook built at da2526ea2: element of 180 and 9000 chars gives OPENS=0 (100 gives 1).
