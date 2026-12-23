# UX-2613: a cut ledger pays a living holder's tokens twice

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 248's seed search (seeds 850, 1961, 2346, 2767), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_cut_ledger_pays_no_token_it_cannot_name.py`

## Motivation

A ledger truncated or rotated mid-run starts the broker's tail over, and it forgets who holds what. On main `25f6d2875`,
the scripts in `/mnt/project-files/admission-removal-round-248/`, a pool of 3 under `--plan`:

| the ledger is cut, then | reading |
|---|---|
| the element exits while a host process holds 3 (`exit_pays_a_live_host_holder_after_a_ledger_cut.py truncate 3`) | 6 tokens in a pool of 3 |
| the same, `none 3` | 3 of 3 |
| a client gives back 3 after a decisions restart too (`surplus_after_two_cut_files.py truncate`) | surplus 3, none minted |
| the same, `none` | surplus 0 |

Nothing in bga cuts its own ledger; the walk draws it as a fault.

## Decomposition

surfaces: the exit's payment and the mint rule in `tools/jobserver/broker.py`
inputs: truncated, rotated; a holder that lives, dies, gives back; with and without a decisions restart
gap: after a cut the tail's silence about a holder reads as no holder
track: judgement

## Decision

`UX-2730`'s, one Decision for both.

## Required Fix

After a cut, a token the tail cannot account for is neither paid at an exit nor booked as a mint.

**Invariant:** V + P + H never passes the pool plus what a client minted, whatever is cut.

## Out of Scope

An outage that ends with the ledger whole (`UX-1831`, `UX-2730`).

## Acceptance Test

Both scripts exit 0 with `truncate` and `rotate`, and the four seeds stay green. Mutation: the exit pays on a cut tail
again (red).

## Outcome (round 261, 2026-12-23) — 🟢 Done

**Premise:** held. One change with `UX-2730`; its file has the Decision, the attacks and the residual.

### The gap and the close, measured

```text
exit_pays_a_live_host_holder... truncate, rotate   main 6 tokens in a pool of 3      here 3
surplus_after_two_cut_files truncate, rotate       main surplus 3, none minted       here 0
fuzz6.py 0 3000 cut, seeds past the pool           main 75                           here 3, all red on main
```

What it costs, in a fault nothing in bga makes: a dead client's token that an element had out at the cut waits for the
element's next sandbox or the stop (`known.py all_running`: 0 of 4 until then, main 4).

### Mutations verified red and reverted

No doubt at all (4 red), every element in doubt for good (2), the doubt noted late (2), kept once all is home (1), the
byte a mint (8), the proxy not drained again (2).

### Deviation from the Required Fix

None. `UX-2731`'s quiet walk, merged meanwhile, excuses an exited element the broker holds in doubt: what it still asks for falls
from over a third of the dead holders' tokens to 21% at least, and its bound from 1/3 to 1/6. Its four broken refunds still red.
`test_1663_a_give_back_after_a_tail_restart_is_surplus` and the last line of
`test_a_ledger_started_over_leaves_a_live_holder_its_token` asserted the old rule and now assert this one.
