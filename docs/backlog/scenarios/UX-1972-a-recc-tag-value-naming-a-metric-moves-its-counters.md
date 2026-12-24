# UX-1972: a tag value that names a recc metric moves its counters

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breaker's code pass 2 on round 208 (recc lane), 2026-12-06; scratch b2* under the lane session's scratchpad; Codex on #400 (comment 4821880597), 2026-12-07 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_recc_line_moves_its_own_counter.py`, `tests/unit/test_the_recc_fold_conserves_cpu_in_any_shard_split.py`

**Invariant:** a counter is moved only by the metric whose own name is on the line, and a line is one metric unless it holds a proof it is two.

## Motivation

With real recc 1.4.7 and `RECC_METRICS_TAG_job=recc.action_cache_miss`, `parse_statsd` read misses 469, execute_local 0, compiler_deps_ms 0 and 11 unparsed lines against the truth of 1, 1 and 10: the resync takes the rightmost known `recc.` inside the tag value. `host=recc.execute_ci` and `x=a|b` lose the hit (hits 0, 7 unparsed).

## Decision

```text
Route:     One left-to-right pass over a line. A metric is a name, then `:value|type`, or `,tags` and the first
           `:value|type` after them that the line, or another metric's name, follows. A `recc.` name inside a tag run is
           a tag's own value, unless the run proves a cut there: a tag key comes twice, or the piece holding the name has
           no `=` (recc writes one tag list on every line, so a glued line repeats it). Then neither metric is counted
           and the line adds one unparsed, for a tag value can look the same. Outside a tag run the next known name
           starts a metric, as before. A counter moves only by the type recc writes it with.
Rejected:  Never resyncing in a tag run (the row's own fix): a block cut in its tags then takes the next line's value.
           The rightmost `:value|type`: two glued tagged metrics read as one.
Proof:     Real recc 1.4.7 with five tag shapes (`job=recc.action_cache_miss`, `host=recc.execute_ci`, `x=a|b`, `y=a,b`,
           `z=x:1|c`): every line reads as without tags, 0 unparsed; before, 4 of the 5 were wrong.
```

## Decomposition

Surfaces: `tools/native_trace/recc_cost.py` (and its tracer glue). Input classes: the reproduction above; the
UX-1808 fixtures, which must not move.

## Attacks

- Medium: a tag whose value holds `recc.<name>,<its own key>=` looks like a cut, and the count it carried went to that name.
  Fixed: a proven cut counts neither metric; the blocks lost read the element `partial` (`UX-1988`).
- Low: two reccs of one sandbox with different tag lists, one cut in its tags by a full disk: no key repeats, so the next
  line's value can go to the cut name when both have one type. Accepted: recc takes its tags from the sandbox's env.
- Low (code): a tag value that holds a whole `:1|c<metric>` still moves that metric. Accepted: only the sandbox's own env can
  write one, and it moves that sandbox's own counts.

## Required Fix

Resync only where a metric name can start (line start or the end of the previous `|type`), never inside a `,tag=value` run; a value is the text after the last `:` before `|`.

## Out of Scope

Anything outside the recc fold and its sidecar.

## Acceptance Test

Real recc output with the three tags reads hits, misses and execute_local as without tags; a mutation resyncing on any `recc.` reddens it.

## Outcome (session, 2026-12-23)

**Premise:** held: real recc 1.4.7 with `job=recc.action_cache_miss` read 628 misses, 0 deps and 11 unparsed.

### After

The five tag shapes read as the lines without tags, 0 unparsed (`test_a_tag_that_names_a_metric_leaves_every_counter_as_without_tags`,
the lines pasted from real recc). A real BuildStream 2.8.1 build of `examples/19-recc-cache-only`, 257 C units, `--recc-metrics
redirect`:

```text
        reccs  blocks  hits  misses  unparsed  reason
cold    257    257     0     257     0         none
warm    257    257     257   0       0         none
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| M1 | any known name in a tag cuts | `test_a_block_cut_anywhere_never_gives_its_name_the_next_ones_value` and 2 more |
| M2 | a proven cut still counts | `test_a_tag_that_looks_like_a_cut_costs_the_count_and_never_moves_another` and 1 more |
| M3 | type not checked | `test_a_cut_name_with_the_other_tag_list_is_unparsed_never_the_wrong_counter` and 1 more |

### Deviation from the Required Fix

A line proved cut in its tags counts neither metric, where the row asked for the text after the last `:`.
