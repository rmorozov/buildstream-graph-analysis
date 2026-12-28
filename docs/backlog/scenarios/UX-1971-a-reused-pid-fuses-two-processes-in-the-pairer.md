# UX-1971: the pairer fuses a START with no END into its pid's next START, so a reused pid joins two processes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's design pass on UX-1808, 2026-12-06 (attack 4) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — read again on `e9256cf33` and gone; no code changed here

## Motivation

`load_records` treats a START with no END as an exec and fuses it into the next START of the same (invocation,
pid). A recc at pid 50 killed at t=1 and an unrelated `sh` at pid 50 at t=100-110 read as one record [1, 110], cmd
`sh`, and the recc is lost; in the other order the recc spans a foreign shell's children. Records with no END are
common (`_exit` wrappers); reuse needs a sandbox to pass pid_max (32,768 on the dev container). Reproduced with a
7-line hook log through `load_records`.

## Decomposition

Surfaces: the hook's START record; `load_records`' pairer. Input classes: a killed process and a reused pid in
both orders; an exec chain with no END.

## Required Fix

Key a process on (sandbox, pid, starttime), `/proc/self/stat` field 22, which is constant across exec and differs
across reuse; the hook writes it on START.

## Out of Scope

UX-1808's own stopgap (an open recc ends at its pid's next START).

## Acceptance Test

The 7-line log through `load_records` reads two records, recc [1, -] and `sh` [100, 110]; an exec chain with no
END still fuses. A mutation keying on pid alone reddens the first.

## Outcome (round 325, 2026-12-26) — 🟢 Done

No longer happens on main. No code changed in this round, so no mutation.

Read again on `e9256cf33` (gone): `load_records` on recc(50,start=111, no END) then sh(50,start=999): two records (hook writes start=, UX-1864).

```text
[('recc gcc -c a.c', 1.0, None, 1, 'end-lost-pid-reused'), ('sh', 100.0, 110.0, 1, None)]
```

Control: same log without start= and same ppid fuses: [('sh', 1.0, 110.0, 2, None)].
