# UX-2730: a close left pending by an outage takes the next sandbox's live hold

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 254's breaker, pass 4 #4 (`q2.py`) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_pending_close_takes_only_its_own_exits_holds.py`

## Motivation

An exit whose ledger read fails leaves its element in `_unclosed`, and the first good read closes every hold tagged with it.
When the outage lasts until the element's next sandbox has taken a token, that live hold is closed as paid. `python3 q2.py
<tree>` in `/mnt/project-files/laneJ-round-254/breaker-4/`, six failed reads, on main and on round 254's head alike:

| the holder | reading |
|---|---|
| lives through the second exit | vault 4 and 1 still held, 5 of 4; then a false surplus of 1 |
| dies in the second sandbox | 3 of 4 for 50 polls, until the second exit |

Outages of two to four failed reads are clean.

## Decomposition

surfaces: `_unclosed`, `_closed_tail`, `_claim` in `tools/jobserver/broker.py`
inputs: an outage from the exit to the next sandbox's first take; a holder that lives, one that dies; tagged, untagged
gap: the pending close names an element, not the sandbox it ended
track: judgement

## Decision

One Decision for `UX-2730` and `UX-2613`: both are the exit deciding a token on a ledger it could not read, or not all of.

```text
Route:     UX-2730: an exit whose ledger read fails keeps the ledger's size with its element. The close then takes only
           holds whose acquire row ends by that size, which the tail notes as it reads past it. A size that cannot be
           read covers the rows the tail had read by then; a tail that started over since covers none.
           UX-2613: an element with tokens out when the tail started over is in doubt until each is home. In doubt, an
           exit pays nothing before the stop, as after a restarted decisions file (`UX-1656`); the element's next sandbox
           is lent what is out. A sandbox started after the cut has every row read: paid as ever. A byte read back
           from its proxy retires what it owes, whoever wrote it; only one past all of that is a mint. A proxy with a byte
           in it is drained again, since no row will name the giver.
Rejected:  the row's time: two clocks. The sandbox's pid: a host client has none. Dropping the pending close: a client
           whose release row the disk refused has its byte home and its hold open, and the audit would pay it again.
           Paying what the last read before the cut said, all of it or as each holder it named dies: a row between it
           and the cut is lost, and the dead one may have handed its token on (`known.py handover`, pass 2).
Files:     tools/jobserver/broker.py tools/jobserver/audit.py docs/design/jobserver-protocol.md
           tests/unit/test_a_pending_close_takes_only_its_own_exits_holds.py
           tests/unit/test_a_cut_ledger_pays_no_token_it_cannot_name.py
Guard:     both files, and the seeded walk
Mutation:  the pending close names the element alone; the size not read; an unread size covers all, or none; the mark kept over a
           restart; the exit pays on a cut tail; the byte is a mint; the proxy is not drained again; every element
           in doubt for good, a doubt noted late, or kept once all is home
Class:     product (R4)
Invariant: V + P + H never passes the pool plus what a client minted, whatever is unread, or cut in a way the tail can see (a row that lands after the last read, at an exit whose
           ledger cannot even be sized, excepted); no exit closes a hold
           taken after it. Walk: `tests/jobserver_harness.py`, seeds 0 to 1599.
Proof:     1. "Which holds did the exit stand for?" those with a row in the file when the exit came: the sandbox's processes
           had ended, and its proxy gave back every token it was lent, or the exit would owe and not close. Nothing is lent
           to the next one before the broker's own next step. 2. "Is this the file the size was read of?" the tail's own
           test, inode, length and last row; a restart zeroes every size. 3. "Who holds a token a cut ledger does not
           name?" nobody can say, so it waits.
Modes:     --plan (a broker). The controller's audit pays only rows it read.
Question:  none
Model:     opus medium
Residual:  tokens an element has out at the cut and that no byte brings home, a dead client's with its row in the new
           file too, stay out until the element runs again or the build stops: main pays them, and a live holder's as
           well. A cut the tail cannot see (back to the size it had read, or before its first read) still pays twice,
           as on main (`unseen_cut.py`). Nothing in bga cuts its own ledger. The doubt covers every element running at the
           cut, one with nothing out too, so a token lent after it waits as well. Rows that landed after the tail's last
           read, in a ledger whose size then cannot be read, are another sandbox's: 5 of 4 (`mark.py`; main 4 of 4).
```

### Reproduce

```text
q2.py, six failed reads, on main 5 of 4 (lives) and 3 of 4 for 50 polls (dies); on the route 4 of 4 and surplus 0 in both
```

## Attacks

Round 261, two passes, both rows. Drivers: `/mnt/project-files/lane-p-round-261/books/`.

| # | finding | answer |
|---|---|---|
| 1 High | after one cut no dead holder is ever paid again: the vault goes 3, 2, 1, 0 of 4 over four elements (`post_cut.py`) | the doubt is per element, and ends |
| 3 Medium | a size that cannot be read covers no row, even one read before: 6 of 4 (`mark.py`) | it covers what was read |
| 2.1 High | a holder known before the cut, paid as it died, had handed its token on: 5 of 4 (`known.py handover`) | the clause is gone: in doubt, nothing is paid before the stop |
| 2.2, 2.3 Medium | an element running at the cut loses its dead clients' tokens (`all_running`: 0 of 4; main 4) | residual: lost until it runs again or the stop, never twice |
| Codex P2 | a row down through its `}` at the exit, its newline a later write's, is left to the next sandbox: 4 of 3 | a row ends at its `}`, each of a glued line its own |
| 6 Medium | a cut the tail cannot see pays twice, on main too (`unseen_cut.py`) | residual, above |

## Required Fix

A pending close takes only holds the exit it stands for paid.

## Out of Scope

A row that lands after its token was paid (`UX-2083`'s residual).

## Acceptance Test

Both readings above are 4 of 4 with surplus 0. Mutation: the pending close names the element alone again (red).

## Outcome (round 261, 2026-12-23) — 🟢 Done

**Premise:** held, with one more input: a size that cannot be read. `UX-2613` closes with it.

### The gap and the close, measured

```text
six failed reads (q2.py)                         main                      here
the holder lives through the second exit         5 of 4, surplus 1         4 of 4, surplus 0
it dies in the second sandbox                    3 of 4 for 50 polls       4 of 4
a ledger cut at a random refresh (fuzz7.py 0 1500 cut mid)
seeds past the pool                              65                        2, both red on main
```

### Mutations verified red and reverted (17, with `UX-2613`'s)

| mutation | reddened |
|---|---|
| the pending close names the element alone | 12 |
| the tagged, or the untagged, holds unfiltered | 7, 7 |
| the marks kept over a restart; no row moves a mark | 4, 4 |
| an unread size covers nothing; everything | 1, 4 |
| a row ends at its line's end; at the line's last `}` | 4, 2 |

Two guards moved: walk seed 476 no longer meets "the exit pays a live holder", 546 does; seed 187's schedule is pinned again.

### Deviation from the Required Fix

None.
