# Round 380 - three faults fixed before the next release

Run on 2027-01-01 on `claude/project-thread-vb9zxz`, base main `2597e6e99`. The owner asked which open faults to fix before the next release, and chose all three that the answer named.

```text
closed        UX-4561 (Medium, open since round 366), UX-4525 (Medium, open since round 370), UX-4670 (filed here, High)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

The pages of eight real captures were exported at 1,440 and 390 px and every button pressed: no script error and nothing wider than the window. Reading them found one fault that no row had. Where the builders set a build's length, the first screen's first fix said on its own page that making it faster saves nothing.

- **What a dependency needs to run** is now in the critical path where the dependency was built too. Three of ten real paths are 2%, 3% and 5% longer, and no wait that the change adds is denied by a trace.
- **One saving for one fix**: an element's card and its recipe's page say the first screen's figure, or that none was priced.
- **The pool on 8 cores** is proposed where two or more elements crowd cores that the critical path alone can fill.

## Checks

- **16 of 16 mutations red**, in the tasks' Outcomes.
- The first change moved the advice on unread dependencies: one that holds the path back through a runtime need was no longer looked at. Found by an older test, and given two guards.
- **Not shown:** the pool at 3 builders on 8 cores, which the line now proposes for two of the three changes; the readings are at 4. Nothing was read at 5 to 7 cores.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4561, UX-4525, UX-4670 | one row filed, three closed | 569k | 99 | 43.1 m | $8.98 |
