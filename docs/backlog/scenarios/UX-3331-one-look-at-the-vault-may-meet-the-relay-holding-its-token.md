# UX-3331: one look at the vault may meet the relay holding its token

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `3958633f6`, bst-tests (ubuntu-24.04), job 159252772934, 2026-12-24 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py`

## Motivation

`test_a_relay_whose_acquire_row_is_refused_looks_once_a_tick` redded on a merge of documents alone, 1 failed of 24,967:

```text
AssertionError: 0.00 s of CPU in 1 s       (assert b'' == b'+')
```

The relay takes the token, has its row refused and puts it back, once a tick. The test read the vault once.
[`probe.py`](../../audits/data/round-290-vault-look/probe.py) looks for 20 s, on a container of 4 cores:

```text
$ python3 -m pytest -p no:xdist -s docs/audits/data/round-290-vault-look/probe.py
86441 of 28119096 looks found the vault empty
the same beside 8 busy processes        7179 of 12266739 looks found the vault empty
```

## Decomposition

surfaces: the test's one read of the vault
input classes: a look between two of the relay's; a look inside one; a token that never comes back
gap: none in `token.c`: the token is home after each look
track: mechanical

## Required Fix

The test reads until the token is there, within 10 s, and takes the relay's CPU time before that.

## Out of Scope

The relay's look once a tick.

## Acceptance Test

A relay that keeps the refused token reddens it, and so does one that watches the vault while its row is refused.

## Outcome

The test reads the vault until it has the token, for 10 s at most. `token.c` is as it was.

| mutation in `token.c` | reddened |
|---|---|
| the watch goes on after a refused row | `b'+' in the vault, 0.99 s of CPU in 1 s` |
| the refused token is not put back | `b'' in the vault, 0.00 s of CPU in 1 s` |
