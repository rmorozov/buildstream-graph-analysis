# Round 197 - the hook lane of the jobserver follow-ups: three rows closed, three filed

Run on 2026-12-04 on `claude/project-thread-8fuq25` (base `main` at `02686548f`). The merge steward fixed the
round at 197 and the ids at UX-1740..UX-1749; UX-1740..UX-1742 and UX-1747 were used. The gate (`make push-check`) and the push are the
session's; the steward catches up and merges.

```text
closed        UX-1613 UX-1620 UX-1747 (three rows)
open          none of this lane's
filed         UX-1740 UX-1741 UX-1742 (the steward's deep breaker, pre-existing)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1613` - a fork child writes the window it copied under the copied (pid, img) at its first record, then takes
  its own; a WIPEONFORK page and the pid tell it, with no fork handler, so round 188's five constraints hold.
- `UX-1620` - the destructor writes END only in the process the constructor ran in.
- `UX-1747` - without `kcmp`, a child reads a shared address space from its parent's `statm` around a 64 GiB
  reservation, not from a thread state that lags the vfork (the steward's intermittent red on PR 384).

## Breaker

One cheap pass on the lane's own diff, as the steward's rule asks. It reproduced two failures, both fixed in
`UX-1613`'s commit: a fork child that vforks first lost its window to the vfork child, and a failed write of the
copy showed through the child's `errno`.

The steward's deep breaker on `c68602f59` found that a vfork child took its threaded parent's window: Python 3.13's
`subprocess` lost START lines and 2.8% of opens. A vfork child never takes the window now (`kcmp(KCMP_VM)`), and
a guard loops 300 vfork children against a thread opening nonstop. Its three pre-existing finds are `UX-1740`
(`_exit` loses the last window, Medium), `UX-1741` (a signal-handler fork inherits `g_in_hook`) and `UX-1742`
(the pid-only build's END for a pid-1 child).

## Agents

`docs/audits/agent-runs.md`: one row for round 197. The session's own work is not a row. Round 192 (architecture
review 44, a ledger row on `main` with no document) is waived in `test_a_run_is_priced.py`, since a newer round
makes it owed.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| breaker | opus | medium | the lane's own diff, one cheap pass | 2 failures reproduced, both fixed and guarded | unknown |
