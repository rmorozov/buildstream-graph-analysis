# Round 264 - the outsider walk's other eleven findings

Run on 2026-12-23 on `claude/project-thread-wbrf82`, base main `a3c2c979e`. Eight of the eleven rows change what a
command or the page tells a reader; Ruslan approved the merge the same day. A twelfth, `UX-2938`, came from the review of round 266.

```text
closed        UX-2845 .. UX-2855, UX-2938
filed         none
review        61 (`architecture-review.md`): five stale statements fixed, none filed
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## Before and after

On round 262's captures: E, F, C and D are freedesktop-sdk, L is LLVM, N is 300 elements at 4 builders x 4 jobs on 4 cores.

```text
                                     before                               after
bga blast include/x.yml              rebuilds nothing                     names what it rebuilds, or why it cannot
violations on N                      4                                    0
arrows that say why now, N           301 of 1,140                         1,135 of 1,140
first screen, E                      14.2, 2.0, 7.8 min                   14.2, 7.8, 2.5 min, and an edge worth 42.3 min asked
shared source headline, LLVM         142 of 161                           130 of 161
bga compare F E, one host            REGRESSED +6.0%                      REGRESSED, 5.4 of it shared; --discount-shift settles it
baseline after a build of nothing    that build                           the last one that built
bga churn, first row                 bpf.bst                              bpf.bst, 48 of them in elements/include/linux.yml
page fold label                      20010424                             20.0 s
exported page's command              bga blast X capture/run              bga blast X RUN
bga whatif with nothing selected     a refusal                            a refusal and two commands that run
```

## What is left

An exported page of a store run keeps `@<stamp>`, which resolves only in the project that took it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | unknown | the eleven walk rows | 11 rows closed | 836k | 317 | 114.4 m | $21.70 |
