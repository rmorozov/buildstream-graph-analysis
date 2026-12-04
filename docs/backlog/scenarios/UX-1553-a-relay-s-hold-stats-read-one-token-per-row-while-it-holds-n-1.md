# UX-1553: a relay's hold stats read one token per row while it holds N-1

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** `UX-1543`, `UX-1524` | **Found by:** the round-184 breaker pass 2 (suspect S3, read only) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_relays_token_stats_read_what_it_holds.py`

## Motivation

For a relay, `tokens_held_max` and `p50` read 1 per acquire row and `tokens_series_open` counts 1 for a relay
holding 3, while the width series peaks at N-1 (commit `79caf2d22`). Read from the code, not reproduced.

## Decomposition

surfaces: the plane2/v4 hold reductions in `tools/jobserver/ledger.py`
guards: a `-j4` relay holding 3 reads `tokens_held_max` 3
gap: per-row stats under a holder with several rows
track: judgement

## Required Fix

Sum a holder's open rows before taking per-holder stats, as the width series does.

## Out of Scope

The width series itself (fixed in round 184).

## Acceptance Test

A relay of 4 with 3 parent tokens held: `tokens_held_max` 3, `tokens_series_open` 3. Mutation: per-row stats (red).

## Outcome

**Gap measured.** Reproduced at `096c0fd03`: three 1-token `make-relay` acquire rows under one `subpool`, never
released (the guard's `_row`, the shape `pool._HolderTail` reads):

```text
$ python3 -m pytest -q tests/unit/test_a_relays_token_stats_read_what_it_holds.py
{'tokens_held_max': 1, 'tokens_held_p50': 1, 'tokens_series_open': 1}  series [[10000000, 1], [11000000, 2], [12000000, 3]]
3 failed, 1 passed        (streamed, rebuilt, gave-back; the wrapper case passes)
```

**Close measured.** `_token_states` sums a relay's rows per holder into `[held, peak]` and books one hold at its
peak when its rows are all released, or at the end while still open; a wrapper's `acquire` is one hold, as before.
`tokens_series_open` counts open rows - a relay's held tokens, a wrapper's one - in `_Width.finish` and
`_width_series` alike. Decision taken: a relay's p50 is over its holds (peaks), not its rows' running sums.

```text
$ python3 -m pytest -q tests/unit/test_a_relays_token_stats_read_what_it_holds.py
4 passed
```

| A mutation | reddened | count |
|---|---|---|
| per-row stats (a relay's acquire booked like a wrapper's) | streamed, rebuilt, gave-back | 3 failed, 1 passed |
| `_Width.finish` open = `len(held)` | streamed | 1 failed, 3 passed |
| `_width_series` open = `len(held)` | rebuilt | 1 failed, 3 passed |
| an open relay hold never booked | streamed, rebuilt | 2 failed, 2 passed |

**Review (verifier).** `_relay_hold` summed in file order: acquire 10, release 12, acquire 11, release 13 read
`tokens_held_max` 1 while the series peaked 2. A relay hold is now booked by `_RelayPeaks` where the width series
applies its rows - `_Width._apply` and `_width_series` - so in `t` order, streamed or rebuilt.

```text
$ python3 -m pytest -q tests/unit/test_a_relays_token_stats_read_what_it_holds.py
591f33a95: 2 failed, 6 passed (acq-rel-acq-rel, streamed and rebuilt)     now: 8 passed
```

| A mutation | reddened | count |
|---|---|---|
| `_width_series` books no relay | rebuilt x3 | 3 failed, 5 passed |
| `_Width._apply` books no relay | streamed x3, gave-back | 4 failed, 4 passed |
| an open relay hold never booked | holding three, both | 2 failed, 6 passed |
