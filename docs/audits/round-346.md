# Round 346 - keeping main green

Run on 2026-12-28 on `claude/project-thread-s1ayql`, base main `acd1462e9`. Ruslan chose the four threads of the pilot batch; this is the bookkeeping one. One change reaches a user: a Ctrl-C is never a quarter of a second late.

```text
closed        UX-2412, UX-4040, UX-4101; UX-4180 and UX-4181 (filed here, Medium)
filed, open   UX-4182 (Medium); UX-4183 to UX-4199 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## Two reds explained

- **Make aborts by itself** when a signal comes as it starts a job: 88 of 9,000 with none of our code. The test now signals a make that waits, and none of 9,000 aborts (`UX-4180`).
- **A signal just before a capture's wait** was heard at the wait's end. It now ends the wait, in 0.3 ms (`UX-4040`).

## What is written down without a person

- **The red ledger recorded nothing**, since it read the pull request's last head, which is always green. It reads every head (`UX-4101`).
- **A red on main that the same code did not have is filed as unstable**, with its run. Each report now names the tree it tested. An equal tree is not enough for that: the pull request runs one Python of four, so the same job must have been green,
  on the pull request or run again (`UX-4181`). The job that writes it still runs on a green main alone, and looks back. `python3 tools/dev_red_ledger.py --unstable` lists them, and which have no open row.

## What a pull request runs

`bst-tests` takes 6 minutes on a pull request where the whole suite takes 102, and by id nothing that needs bst is lost. Eleven tests that need a host gold linker were: only the 24.04 image has one, and they ran there on main alone.
They run on every pull request now (`UX-2412`).

## Found on the way

A dispatched CI run, which checks dependabot's lock commits, runs no test on Python 3.13 and says it passed ([`UX-4182`](../backlog/scenarios/UX-4182-a-dispatched-run-tests-nothing-on-3-13.md)).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-2412, UX-4040, UX-4101, UX-4180, UX-4181 | five rows closed, two of them filed here | 505k | 171 | 146.7 m | $10.97 |

No verifier ran and `dev_breaker_due.py` says not due.

## Checks

Thirty-five mutations red over five test files; one guard passed its mutation at first and was repaired (`UX-4101`, L1).
The outside review of `b72d657d8` found two faults, both in `dev_red_ledger.py` and both fixed: a fork's branch of the same name (`UX-4101`), and a green run of another tree (`UX-4181`).
The review of `9e9dceb2b` found a third there, fixed: runs of the same branch after the merge (`UX-4101`).
The review of `bd3b8afee` found a fourth in `ci.yml`, fixed: the pinned bst tier's report was written over (`UX-4181`).
The review of `4faa25dd7` found the fifth, of the same kind, fixed: the root cells' report was not kept (`UX-4181`).
