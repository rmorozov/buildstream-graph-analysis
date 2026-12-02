# UX-1541: the holder tail is quadratic on a newline-free run

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** `UX-1528` | **Found by:** the round-182 review of `UX-1512`'s fourth fix (the fifth breaker brief) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`_HolderTail.refresh` reads the ledger in `_TAIL_CHUNK` pieces and hands `_take` the carry plus the chunk; with no
`\n` in the run, `_take` keeps all of it, so every chunk copies (`carry + chunk`) and rescans (`rfind`) everything
before it. `_TAIL_MAX` (1 GiB, `UX-1528`) bounds the bytes one refresh reads, not its time. The brief's figures:

```text
32 MiB 1.20 s    64 MiB 6.12 s    128 MiB 24.35 s    ~26 min per refresh extrapolated to the 1 GiB cap
```

Re-measured on this tree (a file of `b"x"`, one `pool._HolderTail(path).refresh()`, scratch `p5/quad.py`):

```text
8 MiB newline-free: refresh 0.04 s
16 MiB newline-free: refresh 0.12 s
32 MiB newline-free: refresh 1.19 s
```

A writer that never writes `\n` (a raw blob, a torn stream) stalls the broker's and the controller's poll for as long.

## Decomposition

surfaces: `_HolderTail.refresh` and `_take` in `tools/jobserver/pool.py`
guards: a refresh over a newline-free run linear in its size
gap: a newline-free run of the ledger
track: bounded

## Required Fix

In `tools/jobserver/pool.py`, keep a refresh linear in the bytes it reads: search for `\n` only in the new chunk and
join the carry once a line completes (or cap the carry, a line past the cap read as malformed, `UX-1531`'s count).

## Out of Scope

`_TAIL_MAX` itself; resynchronising inside a malformed line (`UX-1536`).

## Acceptance Test

A refresh over a 64 MiB newline-free run takes under 8x one over 16 MiB (linear is 4x; the brief's 6.12 s against
this tree's 0.12 s is 51x), then reads the next framed row. Mutation: restore `carry + chunk` with the whole-carry
`rfind` (red).

## Outcome
