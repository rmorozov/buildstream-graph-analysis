# UX-1451: the leak audit judges a wrapper's namespaced pid against the host's process table, so it refills a live holder

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-852, UX-854 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread) | **Serves:** every jobserver capture with a token-holding wrapper | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py`

## Motivation

A wrapper writes `$$` into the ledger from inside `bwrap --unshare-pid`,
and `_holder_is_gone` asks `kill(pid, 0)` on the host. The pid names a
different process, or none. Wrapper inside `unshare -p -f` after 400
burned pids, pool of 4 (3 tokens), all three held:

```text
wrapper ns pid 402 host has that pid: False pool readable 0
audit: [{'event': 'leaked', 'tool': 'ninja', 'pid': 402, 'tokens': 3, ...}]
pool readable after audit while holder ALIVE: 3
after holder exits: readable 6 ceiling-1 = 3
```

Where the host does have that pid, the opposite: a SIGKILLed holder is
never refilled. Every BuildStream sandbox is `--unshare-pid`. UX-1454's
`surplus` row now names the inflation; nothing prevents it.

## Decomposition

Input classes: a live holder whose ns pid is absent on the host; a live
holder whose ns pid is present; a dead holder either way; pid reuse
inside one sandbox; `Broker`'s audit and `PoolController`'s.

## Required Fix

The owner chose (b) on 2026-12-01: each wrapper row carries `inv`
(`BST_TRACE_INVOCATION`, the shim's pid, which execs into bwrap and so
lives as long as the sandbox) and `pidns` (`readlink /proc/self/ns/pid`).
The holder key is `(pid, inv, pidns)`. A holder outside the host's
namespace is gone when its invocation is, or when its namespace has
readable members in /proc and none has that innermost `NSpid`. A row
with `inv` and no `pidns` (a staged sandbox without coreutils) is judged
by the invocation alone. Host rows keep `kill(pid, 0)`.

## Out of Scope

The trace log's own pid namespacing, which the tracer already keys by
invocation.

## Acceptance Test

Under `unshare -p -f`, a live holder is never refilled whether or not
its ns pid exists on the host, and a SIGKILLed one is refilled exactly
once.

## Outcome

## Outcome (round 179, 2026-12-01) — 🟢 Done

**Premise:** held — the Motivation's reproduction: a live holder refilled, pool 6 of 3.

### The gap, measured

```text
$ git stash -- tools/jobserver/pool.py tools/native_trace/wrappers/_common.sh
$ python3 -m pytest -q tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py
10 failed in 0.79s
```

The pre-fix wrapper writes neither field, so the four live cases stop at
that assertion; M1 below reds them on the fields alone.

### After

```text
$ python3 -m pytest -q tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py
10 passed in 4.72s  (4.70, 4.70)
```

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| M1 | namespaced rows judged by host `kill(pid, 0)` again | 2 of 10: the live holder whose ns pid is off the host |
| M2 | no /proc scan: a running sandbox's holder never gone | 2 of 10: killed inside a running sandbox |
| M3 | the invocation ignored for a namespaced row | 2 of 10: a killed sandbox whose namespace has emptied |
| M4 | key by `pid` alone | 3 of 10: two sandboxes' pid 5; the leaked rows close nothing |
| M5 | no invocation branch for a row without `pidns` | 1 of 10 |
| M6 | wrapper writes an empty `pidns` | 2 of 10 |
| M7 | `leaked` rows without `inv`/`pidns` | 2 of 10: a second refill of the same holder |

M3 survived until the guard waited for the namespace to empty: a zombie
left in it let the /proc scan decide first.

### Owner review of `0ced0dea` (2026-12-01)

Held twice. (1) Partial /proc visibility read as death: a member the scan could not read now marks its namespace
unknown, and unknown is "cannot tell". The scan skips processes at this namespace's depth or above, another
uid's (non-root) and zombies, so the container's unreadable pid 1 marks nothing. (2) The refund went to
`pid_to_element[pid]`, another sandbox's pid 5. Rows now carry `element` (`BST_TRACE_ELEMENT`); a namespaced
holder without one is not refunded by the audit, its sandbox's exit refund pays it.

| mutation | reddened |
|---|---|
| unknown namespaces ignored | `test_a_namespace_seen_in_part_cannot_prove_a_holder_dead[holder-unreadable]` |
| a namespaced pid looked up in the pid map | `[row-names-nothing]` |
| the row's own `element` ignored | 4 of 14 |

The killed-sandbox wait read the new `(members, unknown)` pair as a dict and stopped waiting; round 180's merge
found it. Fixed: it reads `[0]`; M3 reds 3 of 14 again.

### Owner review of `8e7c1ce3` (2026-12-01)

Held twice more. (1) A row with a numeric `inv` and no `pidns` (no `readlink`) was joined on the pid map:
`_namespace_unsure` now covers it, so the audit defers it to the exit refund. (2) The report's per-element
table joined on the bare pid: two sandboxes' pid 5 became one element and one release closed the other's
interval. `tokens_by_element` takes the row's `element`, keys intervals by `(pid, inv, pidns)`, and joins the
pid map only for a row with no `inv`. At `8e7c1ce3` the new report guard reds 3 of 4.

| mutation | reddened |
|---|---|
| `inv` without `pidns` not unsure | `test_a_dead_holder_is_refunded_..._at_all[row-names-nothing-no-readlink]` |
| report ignores the row's `element` | 2 of 4, `test_two_sandboxes_with_one_pid_report_their_own_tokens.py` |
| report keys intervals by pid alone | `test_one_release_closes_only_its_own_holder` |
| report joins the pid map for a sandboxed row | `test_a_sandboxed_row_naming_no_element_is_unmapped_not_the_maps` |

### Deviation from the Required Fix

The namespace scan is added to option (b): the invocation alone would
hold a holder killed mid-build until its sandbox exits. Without
privilege for `unshare -p` the eight namespace cases skip.
