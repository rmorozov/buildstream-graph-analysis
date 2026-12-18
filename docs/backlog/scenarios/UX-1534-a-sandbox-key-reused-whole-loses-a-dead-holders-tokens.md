# UX-1534: a vault-bound sandbox's holder key reused whole loses the dead holder's tokens

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1532` | **Found by:** the round-182 opus verifier of UX-1532 (probe P9; walk seed 94 merged with 24d9cc3ad) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py`

## Motivation

A holder is keyed `(pid, inv, pidns)`. A sandbox that binds the vault (no proxy) exits with a wrapper holding 2;
the next sandbox gets the same host pid (`inv`) and the same recycled pid-namespace inode, and its first wrapper the
same pid, so the key repeats. Its `acquire` overwrites the dead holder and its `release` closes the key: the 2
leave the books with no refund and no row. The broker's `final` row reads `balanced: false`, `vault 1`, `pool 3`,
`debt 0`, `outstanding 0`; the walk reaches it (seed 94 on a merge with 24d9cc3ad: "a controller final row names
0 of a 6 shortfall"). `UX-1532` keeps a reused *host* key's tokens owed and leaves sandbox keys out, because a
proxied sandbox's exit refund repays its own holders and a merge there refunds twice.

## Decomposition

surfaces: the holder key: `_HolderTail` in `tools/jobserver/pool.py`, the `acquire`/`release` rows of
`tools/native_trace/wrappers/_common.sh`, the protocol page's holder paragraph
guards: `test_1534_a_vault_bound_sandbox_key_reused_whole_loses_the_dead_holder` asserts the harness's
`Violation` today; it turns red once fixed and becomes the guard
gap: no part of the key survives a host pid and a namespace inode both recycled
track: bounded; the architect chooses the key from the Required Fix's starting point

## Required Fix

Key a holder by something reuse-proof. The architect's starting point: the process start time
(`/proc/<pid>/stat` field 22) written by the C helper (`UX-1512`) into the `acquire` row and repeated on
`release`, so `tools/jobserver/pool.py`'s `_HolderTail` keys `(pid, inv, pidns, start)` and the liveness test
compares the start time too. A protocol change: `docs/design/jobserver-protocol.md` bumps its version.

## Out of Scope

The host-key merge (`UX-1532`); a `leaked` row closing a later acquire (`UX-1533`).

## Acceptance Test

The schedule in `test_1534_...` (a.bst and b.bst bind the vault; b.bst's sandbox reuses a.bst's host pid and
namespace) refunds the dead holder's 2 and the broker's final row reads balanced; the test flips from expecting
the `Violation` to asserting vault 3. Mutation: drop the start time from the key (red).

## Outcome (round 185, 2026-12-04) — 🟢 Done

**Premise:** held — a vault-bound sandbox's reused `(pid, inv, pidns)` closed the dead holder's 2 with no refund.

### The gap, measured

```text
# at f1796f88f (UX-1533), the pin with its `pytest.raises` dropped
$ python3 -m pytest -n 1 -q tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py -k test_1534
E   tests.jobserver_harness.Violation: a broker final row names 0 of a 2 shortfall; ...
```

### After (the walks and test counts are the review's, below)

`_common.sh` reads `/proc/$$/stat` field 22 with builtins and exports `BGA_TOKEN_START=<pid>:<start>`;
`token.c` writes `start` only when the pid is its own and the start has no leading zero (9 lines).
`audit._row_key` and `ledger._holder_key` key `(pid, inv, pidns, start)`, or the old three without one;
`_holder_fields` repeats it; `_gone_holders` also judges a host holder gone when its pid answers with another
start (`_restarted`). The harness client writes its start (`stamped`; the walk's odd seeds
write none); the UX-1532/1533 schedules run `stamped=False`. Protocol version 5; `BGA_TOKEN_START` has its row
in `docs/guides/cli.md`.

### Review hold (verifier F3, F4; re-measured after merging track B, 121 tests in the two files)

```text
# F4 at 599318655, scratchpad p/: r3.py (inherited start) `judged gone while alive: [((2201, ...73067), ...)]`;
# r7.py (`0123`) `start fields ['BAD JSON: ,"start":0123,...']`. After: r3 `[]`; r7 every start `absent`
$ python3 -m tests.jobserver_harness 0 4500; python3 -m tests.jobserver_harness 4500 9000   # 0 red of 4500, twice
```

F3: after `UX-1552`, a start-less reused sandbox key keeps the dead hold too, so `stamped=False` alone no longer
reddens this file's pin or `UX-1544`'s replays; the start alone separates the host shape whose pid a live
process holds (A1). The sandbox pins redden with both separators gone (A1b).

| # | mutation | reddened |
|---|---|---|
| A1 | no client writes a start (`self.stamped = False`) | `test_a_dead_host_holders_pid_held_by_a_live_process_is_refunded`; 1 failed, 120 passed |
| A1b | A1, and a sandbox acquire overwrites its key (`UX-1532`'s rule) | the pin, both `UX-1544` replays (`0 of a 2`, `0 of a 3`); 12 failed, 109 passed |
| A2 | liveness ignores the start (`_restarted` returns False) | the live-pid test; 1 failed, 120 passed |
| A3 | `ledger._holder_key` drops the start | `test_a_reused_pids_release_closes_its_own_hold_in_both_readers`; 1 failed, 120 passed |
| A4 | `_common.sh` sets no start (the ancestor's `pid:start` stays) | `test_the_real_helper_writes_its_own_start_time_on_both_rows`; 1 failed, 120 passed |
| A5 | `token.c` writes no start | the same test; 1 failed, 120 passed |
| A6 | `token.c` takes any pid's start | `test_the_real_helper_writes_no_start_it_cannot_vouch_for[:]`; 1 failed, 120 passed |
| A7 | `token.c` takes a leading zero | `..._cannot_vouch_for[export BGA_TOKEN_START=$$:0123]`; 1 failed, 120 passed |

### Breakers (round 185): every start on the initial time namespace's clock

`/proc/<pid>/stat` reads a start on its *reader's* boottime clock. `_common.sh` and `audit._restarted` each
subtract their own `/proc/self/timens_offsets` boottime offset (no file: 0; part of a tick: no start / "cannot
tell"). CLK_TCK: the auditor reads `os.sysconf("SC_CLK_TCK")` (`getconf CLK_TCK`: 100); the shell has no sysconf
and takes USER_HZ, 100 on every Linux userland. `token.c`'s `<getpid()>:<digits, no leading zero>` check is
unchanged: the shifted start is still the writer's pid and digits.

```text
$ python3 clock.py fpos|fneg|nobody    # brk185b/: live holder timens->host, pid reused in a timens, uid 65534
               at d792eb0a4                          after
fpos    vault 5 -> 7 after give-back (ceiling-1 5)   leaked [], alive True, vault 5 after give-back
fneg    leaked [], vault 3 (want 5)                   leaked [[17290, 2]], vault 5
nobody  leaked [], vault 3 (want 5)                   leaked [[17296, 2]], vault 5
$ python3 -m tests.jobserver_harness 0 3000
0 red of 3000
```

Pinned: `test_an_auditor_in_its_own_time_namespace_reads_starts_on_the_initial_clock` (`Harness.boottime`),
`..._pid_reused_by_a_process_the_audit_cannot_inspect_is_refunded[another euid|its own time namespace|non-dumpable]`
(the harness's `ns/time` readlink is EACCES for a foreign or non-dumpable pid), and
`test_a_wrapper_in_a_time_namespace_writes_its_start_on_the_initial_clock[stays|nsenter-to-the-host-clock]`
(real `unshare --time`; skipped without CAP_SYS_ADMIN).

| # | mutation | reddened |
|---|---|---|
| A8 | `_common.sh` drops its offset subtraction | both `..._writes_its_start_on_the_initial_clock`; 2 failed, 126 passed |
| A9 | `_restarted` drops the auditor's (`start != key[3]`) | the auditor test, `refunded 1 for ('c', 0), which lost 0`; 1 failed, 127 passed |

### Deviation from the Required Fix

The start is read by `_common.sh`, not by `token.c`: a `/proc/self/stat` read in the helper is a `read other`
the relay's SIGKILL-window test (`test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`) counts as a step.
A sandbox holder's liveness still reads the namespace scan, which carries no start.

