# Round 204 - DTLTO lane: UX-1658 closed, UX-1653's bst arm read; UX-1860, UX-1861, UX-1862 filed

Run on 2026-12-05 on `claude/project-thread-08x101`, base `main` 973fd4d6. One lane of the steward's jobserver
follow-ups (pool 202, wrappers 203, DTLTO 204, harness 205); the steward catches up and merges. `hook.c` is untouched:
#380 rewrites it. The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1658
progressed    UX-1653 (bst capture arm read; the owner's 16-core LLVM arm prepared, not run)
filed         UX-1860 UX-1861 (from UX-1658) UX-1862 (from UX-1653)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1658`: `bga-token` writes a `src=reap` END for each child it reaps, which closes a record still open (lld leaves
  by `_exit`) and is dropped beside the child's own END; a ThinLTO backend whose distributor wrote no record is walked
  from the link pid its output names. On a committed hooked capture (`tests/fixtures/dtlto_link/`, 12 modules, lld
  22.1.8, make -j4) the link closes and is the serial owner, and peak work is the backend width 4.

## Read

- `UX-1653`: three arms through `bga capture run ... -- bst build` (BuildStream 2.8.2, 4 vCPU, quiet): the pin holds
  the link at 1 (37-39 s, 2.4 cores busy), DTLTO spreads it to 3 backends (15-18 s, 3.2 busy), off oversubscribes
  (11 s, 4.0). fdsdk's LLVM is 22.1.8 but not ThinLTO-linked.

## Filed

- `UX-1860`: a process that `_exit`s outside a bga wrapper writes no END (after #380's hook).
- `UX-1861`: the wrapper `sh` that execs the static token never closes.
- `UX-1862` (High): under the default `fd` auth make 4.4 gives a non-`+` link recipe `-2,-2`, so the wrapped link
  runs on the implicit token and DTLTO on 1 slot (link 37.3 s, busy 1.59).

## Breaker

One pass on the lane's systems diff (`token.c`, the tracer's pairing and walk) reproduced 7. Fixed 2 classes: a reap
END closed a reused pid's record (F1, F2 - now only a START whose ppid is the reaper), and an empty element or
invocation keyed apart from the hook's (F4). Left 4 the hook shares or no capture writes (F3, F5, F6, F7); the table is
in `UX-1658`'s Outcome.

## After the merge

The steward's breaker on the stacked head (`fb13c96b`) reproduced 3: `UX-1863` (a reaper's status made a hook-only
capture claim "none killed", closed here), `UX-1864` (a reused reaper pid merges two processes) and `UX-1865` (a reap
line past `ROW_MAX`), filed.

## Deviations

- `UX-1658`: the Required Fix's container fixture is a committed capture plus `capture.py` to re-record it, so the
  guard runs on hosts without the pinned toolchain.
- `UX-1653`: the bst arm used `--jobserver-auth fifo`, because the default reads `UX-1862`, not DTLTO.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| breaker pass 1 | opus | high | `UX-1658` (`token.c`, pairing, named-pid walk) | 7 found, 2 classes fixed, 4 left | 108k | 44 | 650 s |
