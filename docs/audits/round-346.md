# Round 346 - keeping main green

Run on 2026-12-28 on `claude/project-thread-s1ayql`, base main `acd1462e9`. Ruslan chose the four threads of the pilot batch; this is the bookkeeping one. One change reaches a user: a Ctrl-C is never a quarter of a second late.

```text
closed        UX-2412, UX-4040, UX-4101; UX-4180, UX-4181, UX-4183 and UX-4185 (filed here, Medium); UX-4184 (filed here, High)
filed, open   UX-4182 (Medium); UX-4186 to UX-4199 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## Four reds explained

- **Make aborts by itself** when a signal comes as it starts a job: 88 of 9,000 with none of our code. The test now signals a make that waits, and none of 9,000 aborts (`UX-4180`).
- **A signal just before a capture's wait** was heard at the wait's end. It now ends the wait, in 0.3 ms (`UX-4040`).
- **A token waited for the disk** on main's run after the merge. The test's FIFOs are now in memory: a FIFO's write waited 136 ms for a stalled ext4's journal, and the test allows 10 ms (`UX-4183`).
- **A job ran its suite without the records**, since its runner could not reach GitHub: 42 reds. The fetch is tried again, then the checkout's own copy is read, and a job without either stops there (`UX-4185`).

## What is written down without a person

- **The red ledger recorded nothing**, since it read the pull request's last head, which is always green. It reads every head (`UX-4101`).
- **A red on main that the same code did not have is filed as unstable**, with its run. Each report now names the tree it tested. An equal tree is not enough for that: the pull request runs one Python of four, so the same job must have been green,
  on the pull request or run again (`UX-4181`). The job that writes it still runs on a green main alone, and looks back. `python3 tools/dev_red_ledger.py --unstable` lists them, and which have no open row.
- **The ledger's first copy turned every run red**: the context map had no line for it, and its test read the disk, where the file had never been. The test now reads the declared records (`UX-4184`).

## What a pull request runs

`bst-tests` takes 6 minutes on a pull request where the whole suite takes 102, and by id nothing that needs bst is lost. Eleven tests that need a host gold linker were: only the 24.04 image has one, and they ran there on main alone.
They run on every pull request now (`UX-2412`).

## Found on the way

A dispatched CI run, which checks dependabot's lock commits, runs no test on Python 3.13 and says it passed ([`UX-4182`](../backlog/scenarios/UX-4182-a-dispatched-run-tests-nothing-on-3-13.md)).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2412, UX-4040, UX-4101, UX-4180, UX-4181, UX-4183 | six rows closed, three of them filed here | 753k | 310 | 305.4 m | $18.65 |

No verifier ran and `dev_breaker_due.py` says not due.

## Checks

Fifty-seven mutations red over nine test files; three guards passed a mutation at first and were repaired (`UX-4101`, L1; `UX-4183`, the held vault; `UX-4185`, `--at`).
The outside review of `b72d657d8` found two faults, both in `dev_red_ledger.py` and both fixed: a fork's branch of the same name (`UX-4101`), and a green run of another tree (`UX-4181`).
The review of `9e9dceb2b` found a third there, fixed: runs of the same branch after the merge (`UX-4101`).
The review of `bd3b8afee` found a fourth in `ci.yml`, fixed: the pinned bst tier's report was written over (`UX-4181`).
The review of `4faa25dd7` found the fifth, of the same kind, fixed: the root cells' report was not kept (`UX-4181`).
On the pull request after it, the review of `d9f10891f` found one, in the record: how the stalled disk is made (`UX-4183`).
The review of `714c601b9` was clean; that of `6bd3ae46f` found one, in the record: the acceptance run was not pasted (`UX-4185`).
