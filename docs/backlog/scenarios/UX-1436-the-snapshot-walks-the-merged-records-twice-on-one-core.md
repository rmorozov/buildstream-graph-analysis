# UX-1436: the snapshot walks the merged records twice and joins them on one core

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the round 177 architect, shaping the fold after [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** test_the_snapshot_walks_the_records_once.py

## Motivation

`bga snapshot` always has an invocation log, so `_summarize_records`
walked `records.merged()` once for `sandbox_durations` and again for the
fold. Each walk re-ran `_merge_plan` and decoded about 3.5 times per
record: in `key_of`, in `_join_entry`'s partner, and in the entry itself.
The audit's `step.py report` passed no invocation log, so its 122.1 s at
2M never paid the first walk: the instrument read a proxy (fixing guide
§5, "the fixture skips a path the field takes").

## Decomposition

Input classes: an invocation log or none; hook only, hook plus spine, a
shard with no spine beside one with it; equal starts across shards; 1 to 8
shards, in workers or in process. Journey: `bga snapshot`'s `Plane 2
report` row.

## Required Fix

1. **Instrument first.** The Recipe's `genlog2.py`
   (`docs/audits/perf-snapshot-tail-2026-11-29.md`) writes the
   invocation log (one `inv{idx}` sandbox per element, with the fields the
   shim writes), and `step.py report` passes it with Plane 1's log, as
   `bga snapshot` does. The correlation resolves at least 90% of the
   sandboxes. `--distinct` gives each element its own build-root paths.
   Measure the gap before the fix, with and without the invocation log.
2. **`shard_records`** (`tools/bst_native_build_tracer.py`) runs
   `_merge_plan` over its own records (pairing on
   `(invocation, pid)` is shard-local) and packs the joined entries in local
   merged order, each with its global order key `(start_ts, kind, seq)`:
   kind 0 spine-led, 1 hook-left, every entry 1 in a shard with no spine.
   It also returns a `_SandboxDurations` partial.
3. **`_SandboxDurations.merge`** takes the min of `first` and the max of
   `last`: exact.
4. **The parent** combines the partials for the correlation and walks the
   shards once, `heapq.merge` on the key: one decode per record, no
   `_merge_plan`. The serial path is one shard through the same code.
5. Sorted-key sha256 unchanged: no re-baseline in this row.

## Out of Scope

The fold itself (UX-1439), the derive calls (UX-1437) and the opens pass.

## Acceptance Test

On the audit's 2M log, four cores, interleaved pairs against `46463db6`:

- `Plane 2 report` ≤ 105 s **with** the invocation log (expected before:
  about 150 s, 122.1 s plus the walk the fixture never paid).
- ≤ 105 s without the invocation log.
- Sorted-key sha256 unchanged: `0f1963acf2f0ec8b` without the invocation
  log; the with-log sha recorded before the change and matched after it.
- `PackedRecords.record` calls in the parent equal the record count, not
  about 3.5 per record.

## Outcome (round 178, 2026-11-30) — 🟢 Done: 72.6 / 75.4 s with the log, 63.0 s without, against 105 s

**Instrument.** The Recipe's `genlog2.py` writes, beside the log,
`.invocations.jsonl` (one `inv{idx}` per element, `started_at` and a
`commands_digest`), `.build.log` (Plane 1 wrapped around each sandbox) and
`.logs/` (each element's build log); `step.py report` passes all three as
`bga snapshot` does, `NOINV=1` none. Resolved: 3,335 of 3,335. The plane2
log is byte-identical to the old recipe's (`cmp`, 248,545).

**Gap measured.** `46463db6`, the audit's 2M log (`genlog2.py ... 2000000
1`), four cores, `REPO=<tree> python3 step.py $S/big $S/p2m.log report`,
interleaved; load 1.6-3.9 from the other tracks' benchmarks:

```text
                       with invocation log      without
report, 46463db6       205.0 / 159.3 s          146.9 / 122.9 s
parent CPU             101.8 / 104.4 s          82.5 / 78.6 s
VmHWM                  1,533 / 1,523 MB         1,509 / 1,568 MB
```

At 248,545 (`COUNT=1`) the parent called `PackedRecords.record` 1,972,824
times for 246,603 processes: 8.0 per entry, two walks of about 4.

**Close measured.** Same runs, interleaved with the above:

```text
report, UX-1436        121.0 / 119.8 s          125.5 / 117.3 s
parent CPU             56.2 / 57.1 s            54.2 / 53.7 s
VmHWM                  986 / 986 MB             978 / 978 MB
```

The verifier's 2M readings on a quiet host, single unpaired runs: 104.0 s
with the invocation log, 100.8 s without. Parent decodes at 248,545:
246,603, the process count. Workers' CPU
145-146 s -> 172-181 s: the plan moved into them. Sorted-key sha256,
pre-fix = post-fix: 2M `eb7a8beef5ca2bd8` with the log, `a9911b201972074f`
without; 248,545 `c99e90f0f33e9d9e` and `2038bb2a44afa309`.
`0f1963acf2f0ec8b` is `5efa1b30`'s reading of the same 2M log (re-read:
`0f1963acf2f0ec8b`). The report moved at `81dafadd`, the merge of main's
#354, which adds six `starved_*` fields to all 3,295
`per_element_parallelism` entries; #355's own `5efa1b30`, `26763072` and
`97378d8b` all read `e541fac6468c9a6e` (the verifier). So the clause reads
the pre-fix head's sha.

| mutation | reddened |
|---|---|
| `sandbox_durations(records.merged())` restored | decode count `144 == 72`, shards 1,2,3,4,8: 5 failed |
| the heap key without `kind` | the order clause, 1 failed |
| `merge` keeps shard 0's first/last (`setdefault`) | durations 3.62 against 10.0, shards 2,3,4,8: 4 failed |
| a store with no spine skips its durations | the hook-only extremes clause, shards 2,4: 2 failed |
| one shard joins with nothing to correlate | the pack-once clause, 1 failed |

**Deviation.** Timing alone resolves no sandbox here. With four builders,
1 of 3,335 BUILD spans has an instant no other span holds, and the
records run at least 30 s against spans of at most 14.4 s. So the
instrument also writes the element logs and a wrapped Plane 1 log, the
digest path `bga snapshot` takes with `element_logs_dir`. An unjoined
store's `merged()` now runs `joined()`, so the store fuzz reads the code
the shards run. The heap key without `kind` passes
`test_the_records_parse_in_pid_shards.py`, because its fixture never puts a
spine-led entry after a hook-left one on an equal start. The guard's order
clause holds that case. One core with the invocation log: 1,233,015
decodes against 1,972,824, VmHWM 288 against 261 MB, 26.3 against 28.4 s
(`taskset -c 3`, the verifier's `hwm.py`). The joined second store costs
that memory, and the shards' keys need the store. With no invocation log,
one shard is not joined (`_correlates`), so the reading is the pre-fix
one: 986,412 decodes and 255 MB on both trees.

**Open.** Both bars are missed by 12-21 s. What remains is the fold on
the parent's one core (`UX-1439`).

**Close (round 178, 2026-11-30).** The combined reading of `670810d6`, 2M, four cores, against `46463db6`: 72.6 / 75.4 s with the invocation log and 63.0 s without (one run, load 0.22). Both are under 105 s. The sha bar moved: round 177's shaped rows record Ruslan's answer that the report may be re-baselined once, and UX-1439 made that change. With the log the sha is `3d130fe8824af3a0` (was `eb7a8beef5ca2bd8`); without it, `c180bc68ca77cb78`.
