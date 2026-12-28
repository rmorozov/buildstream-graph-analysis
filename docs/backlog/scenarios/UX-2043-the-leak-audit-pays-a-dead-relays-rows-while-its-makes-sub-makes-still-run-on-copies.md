# UX-2043: the leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** breaker, round 213 lane B | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py`

## Motivation

The leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies: J1 reads 7 where the
pool holds 4. Also unguarded: a holder killed after acquire, and relay_main killed before its release.

## Decomposition

surfaces: the leak audit (tools/jobserver)
guards: chain and chain-wrap cells with a relay killed while its sub-makes run on copies
gap: the audit's rows for a dead relay are paid while its copies still hold tokens
track: judgement - breaker's finding, the architect shapes the fix

## Required Fix

The leak audit stops paying a dead relay's rows while its make's `+` sub-makes still run on copies. Each of: a
holder killed after acquire, and relay_main killed before release, is a cell.

## Out of Scope

Out of scope: the fold of the relay's rows (UX-1910).

## Acceptance Test

`python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k chain -q` passes with the two
new cells. Mutation: the audit pays the dead relay's rows again (red on J1 peak 7).

## Decision

The session's, 2026-12-22 (lane J; its Invariant is UX-1831's).

```text
Route:     A `make-relay` row's tokens run on as copies in the pool the relay fed, so its process's death frees nothing.
           `_tokens_are_free` judges such a key by its sandbox invocation alone (`inv`, the shim's host pid): the leak
           audit, the controller's and the broker's, pays it once the sandbox is gone, and the controller's final row
           judges it so. A relay with no numeric `inv` (no sandbox) is judged by its pid, as before; one alive in this pid namespace holds them. Lose, never mint:
           a dead relay's tokens stay out until its sandbox exits.
Rejected:  - the make its `attached` row names, dead: its orphans run on (UX-1910), and relay_main names none;
           - the lifeline's or the sub-pool's inode in /proc/*/fd: a plain recipe holds no pool fd, no row names L, and
             another euid's fds are refused;
           - a detached guardian per relay: it is the relay again, killed by the same OOM.
Files:     tools/jobserver/audit.py (`_tokens_are_free`, `_gone_holders`, `_judged_at_read`);
           tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (the simulated audit replaced by the real
           `PoolController.audit_leaks`; two chain cells); docs/design/jobserver-protocol.md
Size:      60
Guard:     chain and chain-wrap with a relay SIGKILLed while the inner make's jobs run, audited: running + free <= 4 at
           every sample; UX-1910's three J1-exempt hand-off cells hold J1; after the sandbox is gone, vault = seed.
Mutation:  the audit pays a dead relay by its pid again (red, J1); a relay's sandbox dead, itself alive here, paid (red).
Class:     product (R4)
Invariant: UX-1831's, and J1: running + free <= pool at every instant. Residuals: a relay outside a sandbox;
           the element runs a dead relay's tokens short until it exits, and those of a relay whose release row the disk
           refused; a reused `inv` holds its relay's tokens until that process ends.
Proof:     "Can any process still hold a copy?" - the sandbox's own life: bwrap's pid namespace dies with it, and every
           copy with that. `inv` is the shim's pid, read by `kill(pid, 0)`: exec'd into bwrap, or bwrap's parent
           (a proxied or admitted element, `--diagnose`), which ends with it by `--die-with-parent`.
Split:     apart from the other two: audit.py's predicate only.
Question:  none
```

## Attacks

Breaker design pass 1 (2026-12-22, **new Highs: 2**, neither this row's) is pasted whole in UX-1831's `## Attacks`. This
row's finding is 5 (a refused release row waits for the sandbox: accepted) and the `--diagnose` suspect
(closed by `--die-with-parent`); both are in the Decision. A real `bga-token relay` SIGKILLed under the controller's audit left the vault at 2 of 4 until its
sandbox went, where the base paid 4 of 4 at once.

## Outcome (round 254, 2026-12-22) — 🟢 Done

**Premise:** held: J1 reads 7 under 4 on chain and chain-wrap once the audit pays a dead relay by its pid.

### The close, measured

```text
$ python3 -m pytest tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k chain -q -n 4
15 passed in 13.19s
the audit judging a relay by its pid again:
2 failed, 13 passed   chain, chain-wrap: J1, running + free reached 7 under 4
```

The file's audit was a simulation; it is `PoolController.audit_leaks` now. Three hand-off cells that `UX-1910` had exempted
from J1 hold it. A real `bga-token relay`, SIGKILLed: the vault reads 2 of 4 until its sandbox ends, then 4 of 4; main paid 4
at once, over the running copies.

### Mutations verified red and reverted

| mutation | reddened |
|---|---|
| the audit pays a dead relay by its pid | the 2 above |
| a relay with no numeric `inv` judged by it | 3 |
| a relay alive here paid because its sandbox's pid is gone | 1 |
| the controller's final row judges a relay by its pid | 1 |

### Deviation from the Required Fix

None. The price is in the Decision: an element runs its dead relays' tokens short until it exits.
