# Round 266 - the view design review, on three real captures and a core-bound build

Run on 2026-12-23 on `claude/project-thread-hs81ai`. Ruslan asked for the two-plane `bga view` review to be repeated in a
browser. Nothing is fixed in this round.

```text
closed        none
filed         UX-2920..UX-2935: 1 High, 12 Medium, 3 Low
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The review

Page code: pull request 470 as it stood that morning, so that the outsider walk's fixes are not filed again. Its later commits change
`bga/slot_saving.py` and `bga/edge_whatif.py` for a run with no recorded builders, which none of these pages is.

```text
design review   `bga view`, served, at 1440x900 and 390x844, on five two-plane runs:
                F, L, D  freedesktop-sdk captures 50603910266, 47211049173 (LLVM), 46757126385 (cold)
                S        `bga gen-synthetic --store --seed 1 --layers 40 --width 60 --workload binaries`, 2,402 elements
                N        a generated 300-element C++ project, 4 builders x 4 jobs on 4 cores, 330 s
controls        11 classes, 1 differs from its label (copy finding, UX-2929)
filed           UX-2920, UX-2921, UX-2922, UX-2923, UX-2924, UX-2925, UX-2926, UX-2927,
                UX-2928, UX-2929, UX-2930, UX-2931, UX-2932, UX-2933, UX-2934, UX-2935
script errors   none on any page
overflow        no page is wider than its window at either width; nested tables are clipped (UX-2925)
type sizes      21, 17, 15 and 13 px
not judged      contrast was not measured; ui.perfetto.dev is refused by this network, so the handoff was not opened
```

Already owned and seen again, so not filed: `UX-2845`, `UX-2848`, `UX-2849`, `UX-2853`, `UX-2854`, `UX-2000`, `UX-1268`.

## What the findings share

The verdict follows the run's regime since `UX-2841`. What is built around it does not yet: the first action's sentence
(`UX-2920`), the runbook's order (`UX-2921`), the what-if's list (`UX-2931`) and the CPU labels (`UX-2932`) still come from
the chain or from the slots. Real captures also showed what the generated page cannot: a date in the header (`UX-2927`), a
chain with cached elements (`UX-2924`) and durations over 90 minutes (`UX-2928`).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | the view design review | 16 rows filed | 404k | 86 | 13.6 m | $5.79 |
