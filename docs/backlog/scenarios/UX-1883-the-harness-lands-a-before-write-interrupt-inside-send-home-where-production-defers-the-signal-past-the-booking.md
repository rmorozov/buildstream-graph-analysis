# UX-1883: the harness lands a before-write interrupt inside `_send_home`, where production defers the signal past the booking

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** `UX-1644` | **Found by:** the round-205 breaker on 108da316c (`probe.py` over `Harness._placed`) | **Serves:** R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3763; the guard is that row's

## Motivation

`UX-1644` keeps its after-interrupt out of `_send_home`, because on the main thread `_signals_held`
(`tools/jobserver/_io.py`) holds a real SIGINT until the write and its booking are done. The plain before-interrupt is
not kept out, so the walk raises at the `os.write` in `_put_tokens` inside that block - a point production never
interrupts:

```text
# round-205 breaker, seeds 1000-1399 at 108da316c
Counter({('write', 'interrupt', '_put_tokens'): 5})
```

The state it leaves (tokens still in `owner.unsent`) is one a SIGINT just before `_send_home` also reaches, so no
coverage is lost; but a fix that relies on `_signals_held` would read red in the walk.

## Decomposition

surfaces: `tests/jobserver_harness.py` (`_placed`, `_interruptible`)
guards: a schedule that parks the stop thread at `_put_tokens` inside `_send_home`
gap: the held region excludes the after-placement only
track: bounded

## Required Fix

Deliver an interrupt drawn inside `_send_home`'s held region at its end, as `_signals_held` does, rather than at the
write.

## Out of Scope

`_signals_held` itself.

## Acceptance Test

A pinned schedule with an interrupt drawn at `_put_tokens` inside `_send_home` books the write before it raises; the
old placement reds it.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3763`](UX-3763-guards-of-the-pool-and-the-process-that-cannot-fail-on-what-they-name.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (stands-read): read Harness._placed; 361 walk seeds (1000-1360) landed no case here, so not seen at run time.

```text
if actor.site not in ("read", "write") or ... or any(map(actor.inside, HELD)):
    return "interrupt"      # HELD = ("_send_home", "Broker._repay"): a before-interrupt, raised at the write
_io.py:347  with _signals_held():  # the write and its booking are one step
```
