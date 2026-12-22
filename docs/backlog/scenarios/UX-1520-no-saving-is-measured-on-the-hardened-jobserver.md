# UX-1520: no saving or overhead is measured on the hardened jobserver

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1280` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:an x86 16-core host

**Guard:** none — open, no guard named yet

## Motivation

The only measured saving is from 2026-09-25 on CodSpeed Graviton (`11-serial-giant`: auto
-19.2%, cap3 -57%), before rounds 179-181 added work to the hot path: 2 `dd` per acquire, ledger
rows, audit tails, `/proc` scans. UX-1280 (x86 16-core) and UX-1014 are not started; open PR #346
offers a Ryzen 9950X runner.

## Decomposition

surfaces: `graviton_arms.sh` legs; `docs/guides/real-project.md`
guards: each reading pasted with its run id
gap: the per-token cost of the client and audit
track: judgement

## Required Fix

Off/auto pairs on the hardened head on a 16-core x86 host, plus the jobserver's own cost per
token (client operations and audit time per acquire).

## Out of Scope

Changing the default.

## Acceptance Test

A table of off/auto walls and per-token cost with run ids. Mutation: none (a reading).

## Decision

## Outcome (round 240, 2026-12-22)

Same host and run as `UX-1280`, whose table carries the off/auto walls. The two costs this row asks for, medians of three:

```text
token      bare exec 2.86 ms   through the client 6.35 ms   3.5 ms a token (1000 acquires, vault 15/15)
capture    none 77.3 s   capture 82.1 s (+6.2%)   spine 80.5 s (+4.2%)   trace 83.6 s (+8.1%)   all 82.3 s (+6.5%)
```

The saving, re-read on `UX-2501`'s generator (`UX-1280`'s second table, `de1e8de2d` plus that fix, 2026-12-22 12:29Z):
`heavy` 135.4 -> 80.3 s (-41%), `pairs` 26.2 -> 24.5 s (-7%, ranges touch). Raw text: the owner's `reading2.json`.
No mutation: a reading.
