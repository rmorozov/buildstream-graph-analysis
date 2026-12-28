# UX-1924: an owner whose /proc went unreadable rewrites its whole window at every leave

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's breaker on `#380` at `ed19bbc7` (brk380h, `/mnt/project-files/steward-breaker-2026-12-04/brk380g/REPORT.md`), 2026-12-06, a regression against main | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1920; the guard is that row's

## Motivation

The owner it cannot confirm (its pid namespace unread on one side) writes a snapshot and empties nothing, so every
leave writes the whole window again: each failed exec of a PATH search, then the last. Paths are kept (union); the
log and the `windows` count grow as leaves times window.

```text
procsnap.sh HOOK 3 2000 100   head 101 blocks, 5.36 MB; main 53.5 KB
unshare -m dash -c "read x < r1; mount -t tmpfs none /proc; PATH=/n1:..:/n8:/usr/bin:/bin exec true"   r1 x9
```

## Decomposition

surfaces: `leave_window`, `pidns_of` in `tools/native_trace/hook.c`
guards: the brk380h cell named below
gap: a pid namespace unread on one side, at the owner's leave
track: judgement

## Required Fix

A process that can no longer read its namespace but is the window's owner writes each path once.

## Out of Scope

Losing a path to save a duplicate: the snapshot stays the fallback.

## Acceptance Test

`procsnap.sh` at main's size, 3/3. Mutation: the fix removed (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1920`](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands): brk380h `procsnap.sh HOOK 3 2000 100`, page and pid-only.

```text
main:     3 bytes=22332561 blocks=101 lost=0 maxwrites=101
efdcc922: 3 bytes=221627 blocks=1 lost=0 maxwrites=1
```
