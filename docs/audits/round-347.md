# Round 347 - a review is judged by what it built

Run on 2026-12-29 on `claude/project-thread-8pbesl`, base main `889c09d18`. The first thread of the batch the owner chose that day. It changes what a gate says of a build, so its merge waits for the owner.

```text
closed        UX-4142, UX-4143 (High); UX-4144 (Medium)
filed         UX-4200 (Medium), from one red of CI on this PR; UX-4201 to UX-4219 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The contradiction

A band knows totals, and a review builds only what its change re-keyed: the better BuildStream reuses, the less a total says. Each element against its own earlier times says the same of a build of four elements and of ninety.

```text
23 reviews of round 344, the pilot kit's command     before   now
nothing slowed (16)                         red           8     0   one not judged
slowed by 50% or 100% (6)                   red           3     6
```

## The limit

It was set before the reviews were judged by it, and from the 15 builds before them alone: the worst of them, judged by the other 14, took x1.133 what those predict, so the limit is x1.15.
With 3 earlier builds one normal build in eight is over it, with 10 one in eighteen, so 10 are needed. `python3 docs/audits/data/round-347/limit.py` prints all of it from `element_times.json`, which holds the element times of the 38 builds.

These are builds of one project in one week. A second series, which did not set the limit, is judged in round 348.

## What it does not see

- **Half the elements or more slower at once** reads as a slower machine: 0 of 16 fail with every element at twice the time. The total sees it, where at least 3 earlier builds built the same elements on this kind of machine.
- **One small element** is named where it is far over its usual time, 170 of 284 planted at twice the time, and never fails the build: 3 of 15 history builds hold one with nothing wrong.
- **A build of one or two known elements** is not judged, and the comment says so.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4142, UX-4143, UX-4144 | three rows closed | 496k | 79 | 26.9 m | $6.90 |

No verifier ran and `dev_breaker_due.py` says not due.

## Checks

Thirty-six mutations red over two test files; one was green at first and its guard gained a case (`UX-4143`).
The outside review of `3e3879185` found two faults, both fixed: a pass claimed for a build whose total failed, and a total judged by builds of other elements that the caller had picked (`UX-4143`).
The review of the joined `3f5c54695` found two more, both fixed: the text report kept the total's verdict where the total was not judged, and a line said of all elements what is true of their median (`UX-4143`).
CI on `58051a883` was red on two tests that the push gate had left to it: four schema descriptions named a key, and the architecture page's log was older than the join. Both are fixed, and the gate's gap is filed (`UX-4200`).
