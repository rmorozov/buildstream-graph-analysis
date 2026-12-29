# Round 350 - bookkeeping and wrong words

Run on 2026-12-29 on `claude/project-thread-bk4eel`, base main `889c09d18`. The bookkeeping lane of a batch of four that the owner chose, with one row added for that day's red Timing run.

```text
closed        UX-4182 (Medium); UX-3747, UX-4161 and UX-4162 (Low); UX-4260 and UX-4261 (filed here, Medium)
filed, open   none; UX-4262 to UX-4279 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a user reads now

- **An element that keeps one core busy computes.** From 0.8 to 1.25 cores busy it was called "waiting, not computing". `bga correlate` now says it computes serially and names the binary that took most of its CPU; `bga analyze` counts such elements by themselves (`UX-4161`).
- **Seven messages of the 0.10.0 walk say what is so**: the exit code of the build-failure gate, the reason a prune kept a snapshot, the commands that did not run as pasted, and an error that was on stderr twice (`UX-4162`).
- **The warning that a compile waits for a full cache could stay silent.** A process has its new name before its environment, and the answer read from the empty file was kept for good (`UX-4260`).

## What the checks run now

- **A dependency update's CI run takes the suite on four Pythons**, where it took three and left 3.13 out without saying so (`UX-4182`).
- **`make lint` reads the shell bga ships.** It found two faults: the wrappers split `PATH` with patterns on, so a directory named `[ab]` was read as `a`; and the pilot kit's `marked | grep -q` under `pipefail` could read a match as none. Both are fixed (`UX-3747`).

## After the merge

One test was red on main, in one job of the matrix: it compared real sleeps for equality, and by its numbers one ended 50 ms late. It has its own clock now (`UX-4261`), in a second pull request.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4182, UX-3747, UX-4161, UX-4162, UX-4260 | five rows closed, one of them filed here | 411k | 76 | 27 m | $7.16 |

No verifier ran and `dev_breaker_due.py` says not due.

## Checks

Twenty-eight mutation rows red, over the five rows' own tests. A real capture under BuildStream 2.8.2 was read by main and by the branch (`UX-4161`), and the real recc's test was run with its first read forced empty (`UX-4260`).
The outside review of `e3796c385` found one, in the record: the acceptance runs were not pasted. They are now, in all five.
