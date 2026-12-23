# UX-2613: a cut ledger pays a living holder's tokens twice

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 248's seed search (seeds 850, 1961, 2346, 2767), 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
