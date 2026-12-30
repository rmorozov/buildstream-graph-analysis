# Round 351 - CPU time decides, the clock names

Run on 2026-12-29 on `claude/project-thread-o0j1bo`, base main `79eccb311`. The first of the five lanes of the batch that the owner chose that evening. It changes what a gate says of a build, so its merge waits for the owner.

```text
closed        UX-4221 (High), UX-4222 (Low); UX-4281 and UX-4282 (Medium), older faults that its CI runs turned red
filed, open   UX-4280 (Medium); UX-4283 to UX-4299 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The contradiction

Judging each element by its own history solved builds of different sizes (`UX-4143`) and met the next one: an element takes longer by the clock when others build beside it. It is a trip in traffic, and the clock cannot tell a slower car from a busier road.
CPU time is the fuel used: the same trip uses the same, however long it takes. It says nothing of standing still, and there the clock is right. So neither replaces the other, and each got the part that it can answer:

| | fails a review | names an element |
|---|---|---|
| CPU time | over x1.10 | at x1.25 and 5 s over |
| the clock | only where CPU times are missing, over x1.15 | at x1.75 and 5 s over |

## The reading

33 reviews of two series, by the kit's own command over the bundles that the kit had kept, with the history as it was built:

| | red by the clock | red by CPU time |
|---|---|---|
| nothing slowed | 2 of 24 | 0 of 24 |
| slowed by 50% or 100% | 9 of 9 | 9 of 9 |

Both limits were read off the 15 history builds of series 1. Series 2 and all reviews had no part in them, but their figures had been seen in round 348 before the limits were written down. Round 352 judges a series that nobody had seen.

## What stays open

- **Whether reviews may be enforced.** 0 of 24 is in keeping with one false alarm in ten; under one in 20 takes about 60 reviews without one. The guide says not yet.
- **An element whose CPU time the capture misses**, as Go's or `lld`'s. Round 353 adds the kernel's own count to the report; this gate reads it where it is there and leaves such an element to the clock.
- **An element that used to take under 2 s** is neither judged nor named (`UX-4280`).

## Checks

- **30 mutations red**, 27 of `UX-4221` and 3 of `UX-4222`.
- **The first draft judged nothing by CPU time**: the reader of kept bundles puts an empty file in the place of each Plane 2 report. The unit cases on a store passed; the kit's command over real bundles showed it. A case over bundles holds it now.
- **Codex on PR 601**, at `c073fae352`: one finding, that `UX-4222`'s Outcome had no pasted run. It has one now.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4221, UX-4222, UX-4281, UX-4282 | four closed, one filed | 331k | 59 | 19.1 m | $5.69 |
