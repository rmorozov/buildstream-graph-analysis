# Round 277 - the third steward merges the evening of 2026-12-23

Run on 2026-12-23 on `claude/project-thread-8bja2g` and the lanes' own branches, from main `f4a5e43c7`. The steward's role rotates
(Ruslan, 2026-12-22): this thread orders the open pull requests, merges them once CI and review are clean, and watches main.

```text
closed        UX-3080 (the doctor's gate is written while the doctor starts), UX-3085 (a slow
              daemon stop no longer refuses the export)
filed         UX-3080, UX-3081, UX-3082, UX-3083 (a Low, second sighting of its file and class),
              UX-3084, UX-3085, UX-3086, UX-3087, UX-3088 (a Low, second sighting),
              UX-3089, UX-2965 (lane S)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Merged, each at the head its CI and Codex had read: 488, 491, 485, 484, 497, 495, 498, 493, 489, 501, 494, 496, 503, 500, 502, 505, 499 and 492.
484, 485, 489, 491, 496, 497, 500, 502, 499 and 492 had Ruslan's yes. 485's one red was `UX-3080`; the job passed on a second run of the same head. 485, 491, 484 and 489's head of that
hour were joined here first: the 17 test files they touch passed.

Reds of the evening, none a fault of the merged code: two signal tests that measured their own clock (501); `UX-3085`, an allowlist
that lacked a phase; and two tests put right here. `UX-2760`'s ten seconds (`suite (4)` on 496 and on 500) read a token that a stalled
host let rest as the end of them; such a try is now told by the byte it lowers, and made again. `UX-2354`'s seeded walk sent its Ctrl-C
by a timer, which a stalled host let land in pytest itself: the worker died and 9,494 tests of main's 3.13 job read a broken coverage
file (job 159035848492). It is now sent from inside the join.

496 met three more, all in tests: a second Ctrl-C that a helper thread took late (`UX-2964`), a `print` inside a signal handler, and a
vault read a few ms before the relay's last token came home, on main as well (below). The storm's `-> -2` is a real fault,
small and older: `UX-2965`. Review 63 stands at 1,861 closed rows, so the pull requests still open stay inside the bound;
review 62 ran here too and landed in 489, whose rows had passed it. Review 64, at 1,883, read what 500, 502, 499 and 492 closed.

The token is late and not lost: [`late.py`](data/round-277-late-token/late.py) on 496 merged (02ddb4cde) and on main before it, 4 CPUs,
twelve cells at once beside twelve burners.

```text
$ python3 docs/audits/data/round-277-late-token/late.py TREE 2000 VERSION
02ddb4cde make 4.4.1: 2000 runs, 2 late, longest 2.0 ms, 0 lost, 0 minted, 0 not 0
4288f2cc5 make 4.4.1: 2000 runs, 1 late, longest 0.6 ms, 0 lost, 0 minted, 0 not 0
02ddb4cde make 4.3: 2000 runs, 0 late, longest 0.0 ms, 0 lost, 0 minted, 0 not 0
4288f2cc5 make 4.3: 2000 runs, 3 late, longest 0.6 ms, 0 lost, 0 minted, 0 not 0
```

## The gates

- **Breaker**: one pass on 484 and 485 joined, before 484 went in: 0 High. Two Mediums, both on main before: `UX-3081`, `UX-3082`.
  Two on 496 with 499 and 492: the first a Medium in 496 (a plain make past `ulimit -f` lost its tokens), fixed there; the second, on
  the fix, 0 High and four Lows, all on main and recorded in round 281. One on 500, 499, 492 and 502 joined with main: nothing needs two
  of them; a Medium (`UX-3087`) and two Lows, all on main.
- **Mutations**: 6 of 6 red (`UX-3080` 1, `UX-3085` 2; the relay heeding for 3 s, and lowering the byte after 10 ms; a stop that
  forgets the Ctrl-C it took).
- **CI on this pull request**: one red, the session's own ledger row missing.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · unrun-mode · message · the note on an OOM kill prints when only signal:15 was recorded, sent by bga's own stop · `trap '' INT TERM HUP in the script, kill -9 of the shim, --trace-spine=auto, a bazel element`
- low · `tools/jobserver/controller.py` · ordering · slow · a due memory withdraw is held 22 to 25 ticks while no build ends · `900 MB hog in a 1.5 GB cgroup, 1 s jobs`
- low · `tools/bst_native_build_tracer.py` · identity · lost-data · sandboxes sharing a shim pid leave tokens-by-element and declared-against-used, unsaid · `pid_max 520, 60 elements`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3081 | 484 with 485 joined: two Mediums and a Low, all older or shared | 202k | 46 | 24.6 m | $2.66 |
| breaker | opus-5-6 | high | UX-2758 | 496, 492 and 499 joined: one Medium, in 496 alone | 190k | 45 | 18.8 m | $2.64 |
| breaker | opus-5-6 | high | UX-2758 | 496's fix, joined with 499, 492, 489 and 501: four Lows, all on main | 438k | 54 | 43.7 m | $4.09 |
| breaker | opus-5-6 | high | UX-3087 | 500, 499, 492 and 502 joined: one Medium and two Lows, all on main | 290k | 77 | 25 m | $4.97 |
| general-purpose | sonnet-5-6 | unknown | UX-2900 | review 62: five statements fixed | 164k | 29 | 4.4 m | $0.78 |
| general-purpose | sonnet-5-6 | unknown | UX-2758 | review 63: five statements fixed | 188k | 27 | 3.3 m | $0.89 |
| general-purpose | sonnet-5-6 | unknown | UX-2667 | review 64: five statements fixed, one added | 168k | 28 | 6.7 m | $0.83 |
| session | opus-5-6 | unknown | UX-3080 | 20 pull requests merged, seven rows filed, two closed; read at 05:54Z | 885k | 697 | 670.3 m | $28.91 |
