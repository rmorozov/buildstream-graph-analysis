# Round 197 - the hook lane of the jobserver follow-ups: twelve rows closed, fifteen filed

Run on 2026-12-04 on `claude/project-thread-8fuq25` (base `main` at `02686548f`). The merge steward fixed the
round at 197 and the ids at UX-1740..UX-1749; UX-1740..UX-1742 and UX-1747 were used, then UX-1780..UX-1787 for the breaker on `5abfc2df` and UX-1788..UX-1789 for its run on `90910b1f`, UX-1749 and UX-1796 for its run on `f6b0dc76` caught up. The gate (`make push-check`) and the push are the
session's; the steward catches up and merges.

```text
closed        UX-1613 UX-1620 UX-1740 UX-1747 UX-1780..UX-1785 UX-1787 UX-1788 (twelve rows)
open          UX-1786 UX-1749 UX-1796 (pre-existing) UX-1789
filed         UX-1740 UX-1741 UX-1742 (the steward's deep breaker, pre-existing)
filed         UX-1780..UX-1787 (the steward's breaker on `5abfc2df`: six regressions, two pre-existing)
filed         UX-1788 UX-1789 (the steward's breaker on `90910b1f`: one closed, one what no answer can tell)
filed         UX-1749 UX-1796 (the steward's breaker on `f6b0dc76` caught up: pre-existing; its hangs fixed in UX-1788)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1613` - a fork child writes the window it copied under the copied (pid, img) at its first record, then takes
  its own; a WIPEONFORK page and the pid tell it, with no fork handler, so round 188's five constraints hold.
- `UX-1620` - the destructor writes END only in the process the constructor ran in.
- `UX-1747` - whether a process takes the window rests on the page its owner marked, `kcmp`, or else its own
  parent chain, never a thread state or a size another thread changes (the steward's red on PR 384).
- `UX-1780`..`UX-1785` - `5abfc2df`'s `statm` test's six regressions, gone with it; each repro is a guard, run 20
  times inside one test where it races, and 100 runs of the file held.
- `UX-1788` - the take is decided once per memory: one compare-and-swap on the page, under the parent's pid where
  `kcmp` says the taker shares its memory, handed back when the owner execs or exits; a taken window costs no
  syscall per open, which `90910b1f`'s per-open `getpid` and `kcmp` did inside a guard a vfork child shares.
- `UX-1740` - `_exit` and `_Exit` write the leaving owner's window; `UX-1788`'s hand-back needed the wrapper.
- `UX-1787` - the window's counters are one atomic add each, so sharing openers lose no count; `UX-1788`'s guards
  met the race twice in one run once the take waited for live takers.

## Breaker

One cheap pass on the lane's own diff, as the steward's rule asks. It reproduced two failures, both fixed in
`UX-1613`'s commit: a fork child that vforks first lost its window to the vfork child, and a failed write of the
copy showed through the child's `errno`.

The steward's deep breaker on `c68602f59` found that a vfork child took its threaded parent's window: Python 3.13's
`subprocess` lost START lines and 2.8% of opens. A vfork child never takes the window now (`UX-1747`), and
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
