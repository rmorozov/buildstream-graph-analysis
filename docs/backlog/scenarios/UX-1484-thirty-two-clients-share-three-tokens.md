# UX-1484: 32 clients share three tokens: peak holders at or under the ceiling; every client finishes

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-846, UX-1456 | **Blocks:** — | **Found by:** the jobserver corner-case scenario doc, 2026-12-01 (Ruslan's thread) | **Serves:** every jobserver capture with token-holding wrappers | **Topic:** guards | **Area:** tests | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_thirty_two_clients_share_three_tokens.py`

## Motivation

UX-1456 runs at most 40 recipes under `-j16`; nothing puts many more
clients than tokens on a pool of three, where an over-claim or a lost
release shows as a peak past the ceiling or a pool that reads short.

## Required Fix

(a) `make -j3` (host 4.3 pipe, pinned 4.4.1 fifo), 32 `+` recipes each a
wrapped fake `ld.lld`: peak of summed widths <= 3, 32 starts, balance 0,
no `jobserver tokens` line, wall under a 60 s hang guard. (b) The pool's
own vault (`pool.open_jobserver`, three tokens, `PoolController` built
first): 32 `sh` clients run the real wrapper at `BST_TRACE_WRAPPER_CAP=3`;
peak of tokens held (width - 1) in 1..3, every client exits 0, vault
reads three, a controller tick logs no `surplus`.

## Out of Scope

`pool.py` and `_common.sh`. Tokens are never waited for (the wrapper's
read is non-blocking), so a starved client runs at width 1.

## Acceptance Test

Three tests pass; an over-claiming wrapper and a release that writes
nothing back redden them.

## Outcome (round 181, 2026-12-01) — 🟢 Done

**Premise:** held.

### After

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_thirty_two_clients_share_three_tokens.py
3 passed in 3.35s
```

### Mutations verified red and reverted (2), on a scratch copy of the wrappers

| # | mutation | reddened |
|---|---|---|
| A1 | `bga_held=$cap` | 3 of 3: make "Exiting with 84 jobserver tokens", vault arm "96 tokens held at once from a pool of 3" |
| A2 | `bga_release` writes nothing back | 3 of 3: make 4.3 and 4.4.1 both print `Exiting with 2 jobserver tokens available; should be 3!`; vault reads 0. No hang: reads never block. (The author first read 4.4 green; both verifiers reddened it - the scratch mutation had not reached it.) |

### Deviation from the Required Fix

None.

### Review answered (PR #361)

Finding 4: the `host` arm ran whichever make the machine had. The arm is now the pinned make 4.4 on `pipe` and on `fifo`.
Checked for the same dependence in UX-1456's and UX-1480's guards (fixed in their rows); the vault arm uses no make. The arm now reads the auth style the fake linker saw. Mutation: drop the style flag from
the argv -> `1 failed, 2 passed`.
