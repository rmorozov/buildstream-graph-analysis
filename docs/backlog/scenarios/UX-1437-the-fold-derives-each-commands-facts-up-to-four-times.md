# UX-1437: the fold derives each command's facts up to four times per record

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** [the tail audit](../../audits/perf-snapshot-tail-2026-11-29.md); round 177's tail shaping | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** test_the_fold_reads_each_command_once.py

## Motivation

Per record, the fold calls:

- `_binary_name` twice (`Plane2Fold.add`, `_PerElementParallelism.add`);
- the same split inline twice more (`_BinaryCost.add`, `_BlockedTime.add`);
- `normalize_cmd_signature`, four regexes, up to twice: in
  `_RedundantOperations` and in `_PerElementParallelism`, for every
  non-orchestration process;
- `classify_binary`, `_is_element_build_driver`, `is_configure_root` and
  `_is_element_command_block` once each.

## Decomposition

Input classes: a record with no command, a command ending in `/`, an open
record, an orchestration binary, a build driver, an unresolved element.
Journey: `bga snapshot`'s `Plane 2 report` row, the fold inside it.

## Required Fix

In `tools/bst_native_build_tracer.py`, `Plane2Fold.add` builds one `_CommandFacts` per record: the binary name and the
binary-cost key from one split, the normalized signature on first read. It
hands it to `_BinaryCost`, `_BlockedTime`, `_PerElementParallelism` and
`_RedundantOperations`, whose `add` keeps a `facts=None` fallback, so
`summarize(records)` and the `compute_*` wrappers are unchanged.
`.strip()[:_SERIAL_SIGNATURE_CHARS]` and `sys.intern` stay in the parallelism
accumulator: they act on the shared signature.

Rejected: packed columns from the workers (pickles a signature per record back
to a parent that `UX-1439` then stops feeding); a cmd-keyed memo (the fixture
repeats every command 3,335-fold, so it would read as a win the field does not
get). The driver, configure-root and classify reads stay where they are: each
runs once per record already, and the driver read only for the records that
reach it. The guard is `tests/unit/test_the_fold_reads_each_command_once.py`.

## Out of Scope

The regexes themselves, and any change to what a signature is.

## Acceptance Test

On the audit's 2M log, interleaved against `46463db6`, the report row drops by
at least 6 s. The sorted-key sha256 is unchanged at 1M and 2M, and the guard
counts one signature and one split per record.

## Recipe

The fold's `add` loop over records held in memory, one core. `mk.py <repo> <log> <pkl>`
parses once (serial) and pickles the merged records; `micro.py <repo> <pkl>` times
the loop. Run `micro.py` for the base (`git archive 46463db6 | tar x -C base`) and
the tree in alternation; the report sha of both must match.

```python
# mk.py
import pickle, sys
sys.path.insert(0, sys.argv[1])
from tools import bst_native_build_tracer as t
with open(sys.argv[2]) as h:
    recs = t.PackedRecords.of(t.stream_records(t.stream_trace_events(h), {}))
pickle.dump(list(recs.merged()), open(sys.argv[3], "wb"), protocol=5)
```

```python
# micro.py
import gc, hashlib, json, os, pickle, sys, time
sys.path.insert(0, sys.argv[1])
from tools import bst_native_build_tracer as t
recs = pickle.load(open(sys.argv[2], "rb"))
gc.collect()
fold = t.Plane2Fold()
at = time.perf_counter()
for r in recs:
    fold.add(r)
took = time.perf_counter() - at
sha = hashlib.sha256(json.dumps(fold.report(), sort_keys=True).encode()).hexdigest()[:16]
print(f"fold={took:.2f}s n={len(recs)} sha={sha} load={os.getloadavg()[0]:.1f}")
```

## Outcome (round 178, 2026-11-30) — 🟡 In Progress: 3.8 s at 2M against the 6 s bar

**Decision.** `_CommandFacts` (`tools/bst_native_build_tracer.py`): one
`_split_binary` per record gives the binary name and the binary-cost key
(they spell an empty command differently: `(unknown)` / `unknown`); the
signature is read on first use and cached. `Plane2Fold.add` builds it and
passes it to `_BinaryCost`, `_BlockedTime`, `_PerElementParallelism`,
`_RedundantOperations`; `_is_element_command_block` takes the name. Each
`add` keeps `facts=None`. No packed column: the shaping rejected it.

**Gap measured.** `46463db6`, `p250k.log` (246,603 processes; the audit's
248,545 log is not on this host), the fold's `add` loop over 246,603 records
held in memory, one core, interleaved pairs on a 4-core host with other
tracks running (load 2.3-2.9): 4.05 / 4.18 / 4.18 / 4.10 s. The parts, one
pass over the same commands: `normalize_cmd_signature` 0.29 s, `_binary_name`
0.05 s, `_is_element_build_driver` 0.08 s, `is_configure_root` 0.28 s.

**Close measured.** Same pairs, new tree: 3.51 / 3.67 / 3.82 / 3.66 s, 0.5 s
(12%) a pair. The 1,983,770-process log, records in memory, three pairs, load
4-9: base 32.85 / 36.64 / 34.76 s, new 32.69 / 29.86 / 30.35 s: 3.8 s on the
means, 3.0 s min against min. `load_and_summarize` on `p1m.log`, `add` time
inside it, load 5-10: 19.4 -> 17.5 s and 21.5 -> 18.6 s; on `p2m.log` 37.6 ->
32.6 s (one pair, load 4-5). Wall of the whole row was 80.3 / 111.3 s base
against 88.6 / 131.5 s new at 1M and 158.4 / 170.8 s at 2M: the parse workers
share the host with other tracks, so the row's wall reads the load, not the
change. The removed work is one `normalize_cmd_signature` pass and three
splits per record, 0.4 s at 246,603: it cannot reach 6 s at 2M (about 3.8 s by
that line). The shaping's 8-10 s came from a field estimate.

Sorted-key sha256 of `json.dumps(report)`, `46463db6` against this tree, over
`load_and_summarize`: `2038bb2a44afa309` at 246,603 (twice),
`3fe874c0c384809c` at 1M (twice), `a9911b201972074f` at 1,983,770. The audit's
recorded shas are for a different log and are not reproduced here.

| mutation | reddened |
|---|---|
| `_PerElementParallelism` recomputes `normalize_cmd_signature` | the signature count, 1 failed |
| `lru_cache` on `normalize_cmd_signature` | the signature count, 1 failed |
| `_RedundantOperations` recomputes it | the signature count, 1 failed |
| the facts' signature is never cached | the signature count, 1 failed |
| the fold names the binary with `_binary_name` | the split count, 1 failed |
| the cost key spelt as the name | the empty-command, the odd-report and the cost-key clauses, 3 failed |
| the signature from `cmd.strip()` | the odd-command report, 1 failed |
| the signature from `cmd[:200]` | the odd-command report, 1 failed |
| `_BlockedTime` reads `facts.binary` | the odd report and the cost-key clause, 2 failed |
| `_BinaryCost` reads `facts.binary` | the odd report and the cost-key clause, 2 failed |
| the parallelism drops `.strip()[:_SERIAL_SIGNATURE_CHARS]` | the odd-command report, 1 failed |
| the split on any whitespace, not one space | the odd report and the cost-key clause, 2 failed |
| `_is_element_command_block` gets `binary.lstrip('/')` | green: equivalent, a binary is the text after the last `/` |

**Deviation.** Acceptance asks at least 6 s at 2M; 3.8 s was measured, so
the row stays open. The driver, configure-root and classify reads were not
folded into the facts: each already runs once per record, so there is
nothing to save. The first guard's `_log` (708 records) held no empty,
whitespace-led, tab-separated or over-cap command, so seven mutations
stayed green (verifier, round 178). `_with_odd_commands` adds a process and
a waiting child for each of seven such commands in two elements, folded
with sampled serial windows so `serial_owners` carries the signatures; its
report sha `a05e1baca430f38c` was taken on 46463db6 and matches this tree. The touching selection (211 files)
ran 16 failed, 4915 passed: all 16 read `tests/ci_reference.json`,
`docs/audits/mutation.md` or the touch map, which this worktree does not
hold (`dev_records.py fetch` needs the network).

**Round 178 note (2026-11-30).** Alone it measured 3.8 s against the 6 s bar. Once UX-1439 moved the fold off the parent, its share can no longer be read apart, so the row stays 🟡 In Progress.

## Close (round 326, 2026-12-26)

The audit's 2M log, rebuilt with its `genlog2.py` (1,998,363 processes), `step.py <store> <log> report`, four cores with nothing else running,
interleaved. `no facts` is main with the four `facts` arguments removed, so it differs from main by this row alone:

```text
tree                    report row        fold part        report sha256
46463db6                120.2 / 127.9 s   -                eb7a8beef5ca2bd8
main e9256cf33           95.5 / 120.5 s   27.5 / 32.3 s    08d85980349d37ab
main, no facts          114.9 / 119.6 s   34.1 / 32.7 s    08d85980349d37ab
```

At 1M (the audit's 998,352-process log, the same steps, two interleaved rounds): `46463db6` 53.1 / 61.8 s, main 46.9 / 59.6 s, main without the facts 46.7 / 50.0 s; sha256
`27b40fc876ed97af` with the facts and without them.

**The 6 s bar is withdrawn, not met** (Codex on PR 558). Against `46463db6` the 2M row drops 24.7 and 7.4 s, but that credits every change since, most of all `UX-1439`. The
facts' own share is 6.6 and 0.4 s of the fold at 2M, and nothing at 1M: inside the spread. The parent no longer runs the fold, so what the bar was set for is gone.

**Acceptance as amended** (round 326): the report is the same with the facts and without them at 1M and 2M, the fold is no slower with them in either 2M pair, and the guard counts one signature
and one split a record. All three hold. The original identity with `46463db6` ended with the owner's one re-baseline (`UX-1439`, 2026-11-30) and the fields added since.
Closed on that: the change is in and harmless, it did not buy what was hoped, and what the report costs now is `UX-3782`'s.
