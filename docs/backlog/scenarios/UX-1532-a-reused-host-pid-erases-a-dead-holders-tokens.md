# UX-1532: a reused host pid's `acquire` erases a dead holder's tokens from the books

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** `UX-1510` | **Found by:** the round-182 integrator's seed walk (seeds 0-2999) on the UX-1527 twins harness | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

`_HolderTail._apply` keys a holder `(pid, inv, pidns)` and an `acquire` overwrites the key. A host wrapper that
dies holding tokens is reaped; before the audit refunds it, the host hands its pid to the next wrapper, whose
`acquire` replaces the dead holder's entry and whose `release` then closes it. The dead holder's tokens leave
`outstanding` and `debt` with no refund and no row: walk seed 2264 (seed 94 on the merged tree) ends with a
controller `final` row that "names 0 of a 5 shortfall". Present at the base; the UX-1527 twins harness walk
reaches it.

## Decomposition

surfaces: `_HolderTail._apply` in `tools/jobserver/pool.py`; the harness's refund booking (`tests/jobserver_harness.py`)
guards: a dead host holder's tokens stay owed under a reused key until the audit refunds them; a sandbox key reused by another sandbox owes only its own
gap: no test reuses a holder's key before its refund
track: mechanical

## Required Fix

In `tools/jobserver/pool.py`'s `_HolderTail._apply`, an `acquire` under a host key (no `inv`) still outstanding
keeps the earlier holder's tokens owed under it; a `release` closes the newest `acquire` alone, and the audit
refunds the rest once the key is gone. A sandbox key is left as it is: its sandbox's exit refund repays its own
holders.

## Out of Scope

A vault-bound sandbox (no proxy) whose whole key - host pid and pid namespace - is reused by another sandbox
before its holder is refunded; `_HolderTail`'s failed read (`UX-1528`).

## Acceptance Test

A host holder dies with 2, its pid is reused by a wrapper that acquires and releases 1, the audit refunds 2 and
the vault is whole; a sandbox key reused by another sandbox is not refunded twice
(`tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`). Mutations: the acquire overwrites (red); the
release closes the key whole (red); the merge applies to a sandbox key too (red).

## Outcome

### The gap, measured

```text
$ python3 seeds.py 2264   # scratchpad (the integrator's); at 35f326dc8, the walk's twins
2264 Violation a controller final row names 0 of a 5 shortfall
$ python3 -m pytest -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k reused_before
# at 35f326dc8's `_apply` (Q1 and Q2 below): the release pops the key, the audit refunds nothing, vault 1 of 3
```

### The close, measured

```text
$ python3 seeds.py 2264 94 2411 2443
2264 ok / 94 ok / 2411 ok / 2443 ok
$ python3 -m pytest -q <the pool, replay and fallback files>
65 passed
$ python3 walkrange.py 0 3000   # scratchpad; seeds 0-2999, 300 steps
seeds 0-2999: 37 failed   # each "judged nothing": every final row refused ENOSPC, the same 37 at 35f326dc8; no Violation
```

`_HolderTail._prior` keeps, per host key, what its earlier unclosed holders owe; a `release` restores it, a
`leaked` or `closed` row closes the key whole. 2411 and 2443 were the first cut's (a merge on every key):
a sandbox key reused by another sandbox was refunded by the audit after the first sandbox's exit refund had
paid it. The harness splits an audit refund over the key's acquirers, newest first, each up to the loss it
has left (`Harness.acquirers`): one refund of 3 for two dead holders of one pid read as a false `Violation`.

Opus verifier's hold on 4b04b7ba6 (probes P1-P12, scratchpad `v1532_probe/`): Q1x and H3x survived the 65
tests; `test_two_dead_holders_of_one_host_pid_are_refunded_together` (no release: the refund is 3) and
`test_a_leaked_row_closes_a_reused_host_key_whole` (kills Q2x: another auditor's `leaked` row) close them.
P1 P2 P3 P7 P10 P11 P2b P12 now pass with the harness's checks on. Filed, each pinned on its `Violation`:
P5 as `UX-1533`, P9 as `UX-1534`. P4 (a `release` with no `acquire`) is unreachable: `_common.sh` writes
`release` only after its `acquire` landed. P8 (both audit reads fail after the reuse) reads vault 2 at
32d39b220 too: `UX-1528`'s.

### Mutations verified red and reverted

| # | mutation | red | count |
|---|---|---|---|
| Q1 | the acquire overwrites (`_prior[key] = 0`) | `test_a_dead_holders_key_reused_before_its_refund_keeps_its_tokens_owed` | 1 failed, 64 passed |
| Q2 | a release closes the key whole | the same test | 1 failed, 64 passed |
| Q3 | merge a sandbox key too | `test_a_sandbox_holders_key_reused_by_another_sandbox_is_repaid_by_its_exit_alone`, on the harness's double-refund `Violation`; walk seeds 2411 2443 | 1 failed, 64 passed |
| H3 | the harness books the newest acquirer only | the host-pid test | 1 failed, 64 passed |
| Q1x | the acquire adds no prior (`tokens = int(row["tokens"])`) | `test_two_dead_holders_...` | 1 failed, 68 passed |
| Q2x | any closing row restores the prior (`event == "release"` dropped) | `test_a_leaked_row_closes_a_reused_host_key_whole` | 1 failed, 68 passed |
| H4 | the harness books the refund to the newest acquirer alone | `..._keeps_its_tokens_owed`, `test_two_dead_holders_...` | 2 failed, 67 passed |
| H3x | the whole refund to the first acquirer with any loss left | `test_two_dead_holders_...` | 1 failed, 68 passed |

Q1-H3 over the pool, replay and fallback files (65 tests); Q1x-H3x over those and the ranking file (69).
The pins flip when their defect goes: merging sandbox keys (Q3) reddens the `UX-1534` pin, a `leaked` row
that closes nothing the `UX-1533` pin.
