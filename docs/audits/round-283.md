# Round 283 - recc's counts are the counts of the element that wrote them

Run on 2026-12-23 on `claude/project-thread-stx1vk`, base main `2595b00fd`. Ruslan wants a shared recc cache first and remote
execution after it, and asked for the Medium and Low rows about recc. These eleven are the ones about reading its counters.

```text
closed        UX-1972 (a tag names a metric), UX-1973 (two sandboxes of one shim pid), UX-1974, UX-1980 (a failed sidecar write),
              UX-1975, UX-1993 (hostile files), UX-1976 (a foreign row), UX-1981 (signed counts), UX-1982 (fold order),
              UX-1987 (one sandbox writes another's file), UX-1988 (a file a full disk cut),
              UX-3202 (filed here: a cell of main's hung 1 run in 20, for its own dash drops the signal)
filed         UX-3200 (Low, open: the rest of the report still reads a reused shim pid as one sandbox)
              UX-3201 (Low, open: a step that removes its recc metrics directory fails under `redirect`, on main too)
left          UX-2007, UX-2218, UX-2278 are another lane's; UX-1812, UX-1815, UX-1971 need a runner or a decision
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`--recc-metrics redirect` stays opt-in and off. Under it, a file that lost blocks reads `metrics: null` with the reason `partial`
and the counts under `metrics_partial`; it read as counts before. In any capture, a command bash ran before it exec'd recc is no
longer one of recc's compiles.

```text
examples/19-recc-cache-only, BuildStream 2.8.1, recc 1.4.7, 257 C units, 4 cores
        reccs  blocks  hits  misses  unparsed  reason
cold    257    257     0     257     0         none
warm    257    257     257   0       0         none
```

## Checks

The design pass found five Highs and changed the route of three rows: a directory per sandbox in place of a bound file, the hook's
own clock on the shim's row in place of an offset between two clocks, one typed door to the invocation log. Three code passes found
one High (the live CPU sampler read the same log by a door of its own) and four Mediums, all fixed; the third found two Lows. 46
mutations, all red. The verifier held two rows: report time went with the square of the rows of one pid (20,000 rows 14.61 s, 0.16 s
now; the command and the table are in `UX-1973`'s Outcome), and three sentences in the documents were wrong. Eleven of its mutations had stayed green: nine have a guard now, one costs
memory alone and one a scan that a line's bound holds.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · identity · wrong-figure · under spine and hook, a static shell that runs over 1 s before it execs recc makes one recc read as two · `two.py, 2.5 s: invocations 2 for 1`
- low · `tools/native_trace/recc_cost.py` · identity · wrong-figure · a shell script named recc that runs another command before it runs the real recc loses that command's CPU from the classes · `wrap.py: family 17,000 us, classes 10,000`
- low · `tools/native_trace/bwrap_shim.py` · unrun-mode · stops · removing the metrics file's directory, a hard link out of it and `test ! -e` on it fail under `redirect` alone, on main too · `bw.sh: rc 1, 0 with it off`
- low · `tools/native_trace/recc_cost.py` · identity · wrong-element · a sandbox that writes another's nonce on its own row takes its counters, on main too · `forge.py: 6 hits for 3 reccs, reason set`
- low · `tools/native_trace/recc_cost.py` · identity · wrong-figure · a tag value that ends in a counter's `:v|c` just where its line was cut reads as that counter · `459 of 300,000 torn lines; recc.action_cache_hit,z=x:1|c counts a hit`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-1972..UX-1993 design | 5 Highs, each fixed or accepted | 82k | 15 | 17.8 m | $1.01 |
| breaker | opus-5-6 | unknown | UX-1972..UX-1993 code, three passes | 1 High, 4 Mediums, all fixed; Lows in the round document | 477k | 57 | 32 m | $5.28 |
| verifier | sonnet-5-6 | unknown | UX-1972..UX-1993 | HOLD on 2 rows, 3 documents wrong, 7 green mutations: all answered | 747k | 59 | 48.1 m | $3.03 |
| session | opus-5-6 | unknown | UX-1972..UX-1993, UX-3200, UX-3201 | designed, built, read on a real BuildStream build | 938k | 258 | 181.7 m | $20.64 |
