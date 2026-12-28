# UX-2666: a memory withdraw waits for a make's returned token

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2660 | **Found by:** the architect, on `UX-2610`'s v4 (round 249) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_fits_the_memory.py

## Motivation

Under the patch a due withdraw with an empty vault posts a ticket, which the scheduler spends when a build ends. A make
returns a token at the end of every job, and another make reads it before a tick can: four real makes on one FIFO, a read
every 0.25 s took 0 tokens in 80 tries. So while long builds run, a pool over its memory does not shrink. `makes.py`, the
real `PoolController` with no build ending, over its memory until pool 4, 15 s:

```text
ticket only          12 -> 12, 12 -> 12
with the wait        12 -> 5, 12 -> 6      (over by size)
with the wait        12 -> 3, 12 -> 6      (over by pressure, PSI=24: over till 0)
```

## Decomposition

surfaces: `tools/jobserver/controller.py` (`_withdraw_over_width`, `_handle_overload`)
guards: a token returned inside the wait, for each cause; the ticket that stayed out books nothing more
gap: the controller looks at the vault at an instant, a make sleeps on it
track: after `UX-2660`, in its lane

## Required Fix

A due memory withdraw, by size or by pressure, waits up to 0.1 s of its tick for the vault to have a token and takes it.

## Out of Scope

The CPU withdraws, which cost no build when late. A stock run, which has no ticket.

## Acceptance Test

`makes.py` shrinks; a token returned 30 ms into the wait is taken, on both causes; mutations: no wait; no wait on
pressure (container).

## Outcome (round 249, 2026-12-22) — 🟢 Done

**Premise:** held: 0 tokens in 80 instant reads beside four real makes.

### The gap and the close, measured

```text
makes.py, pool 12, over until 4, 15 s, no build ending
ticket only     12 -> 12, 12 -> 12
with the wait   12 -> 5, 12 -> 6 (size); 12 -> 3, 12 -> 6 (pressure, over till 0)
```

The wait takes 0.1 s of a tick, only when a memory withdraw is due and the vault is empty. The two real builds never met the case: their 52 held ticks caught no returned token, so the evidence is `makes.py`'s real makes and the unit guard.

### Mutations verified red and reverted (4)

| # | mutation | reddened |
|---|---|---|
| W | no wait | `test_a_makes_returned_token_is_waited_for[rss]` and 2 more |
| X | no wait on pressure | `test_a_makes_returned_token_is_waited_for[psi]` and 1 more |
| P7f | a CPU withdraw waits too | `test_only_a_memory_withdraw_waits_and_not_for_long` |
| P7g | a long wait | `test_only_a_memory_withdraw_waits_and_not_for_long` |

### Deviation from the Required Fix

None.
