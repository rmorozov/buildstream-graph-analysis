# Round 338 - which past builds a build is judged by

Run on 2026-12-27 on `claude/project-thread-fagr18`, base main `0d14e8ad7`. Ruslan asked for the slowdown gate in the batch of 2026-12-27; this is its first lane.

```text
closed        UX-4000 (High), UX-4004 (Medium), UX-4020 (High)
filed         UX-4020 (High), UX-4021 (Medium); UX-4022 to UX-4039 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

- **Two readers chose past builds, and neither asked whether they finished**: the band took the last ten of the class, and the pilot kit took the newest bundle as the baseline.
- **So the gate was off exactly when builds were red.** On 19 real BuildStream builds, one of them 1.5 times slower, `main`'s job went red in one of the four histories that end in the slower build.

## What changed

- **One rule**, `bga/counted.py`: an earlier build counts when it finished, built something, and is of the candidate's class, host and kind. The band, the baseline (`bga compare @class`), the page, the
  trend and an element's history ask it, and the answer says how many were passed over and why.
- **The job goes red in all four** histories, and stays green for the unchanged build in both of its own. The table is in [`UX-4020`](../backlog/scenarios/UX-4020-a-review-after-a-failed-build-is-not-judged.md), its script
  in [`data/round-338`](data/round-338).

This changes what the gate decides, so the merge waits for the owner's yes.

## Checks

- **28 mutations**, all red. **The verifier** reproduced seven findings: six fixed here, one filed (`UX-4021`).
- **Not read**: the width of a band of few runs, and the page's whole-store read (`UX-4005`).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4000, UX-4004, UX-4020 | three rows closed, UX-4021 filed | 534k | 106 | 78.9 m | $9.09 |
| verifier | sonnet-5-6 | high | UX-4000, UX-4004, UX-4020 | 7 findings, all reproduced | 492k | 48 | 36.7 m | $2.06 |
