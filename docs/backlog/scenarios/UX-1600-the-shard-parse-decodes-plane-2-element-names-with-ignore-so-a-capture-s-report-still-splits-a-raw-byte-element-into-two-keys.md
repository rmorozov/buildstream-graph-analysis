# UX-1600: the shard parse decodes Plane 2 element names with ignore, so a capture's report still splits a raw-byte element into two keys

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 187's track B review of `UX-1546` | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_shard_parse_keeps_a_raw_byte_element_one_key.py`

## Motivation

`UX-1546` made `read_pid_to_element` and `read_jobserver_tool_pids` decode a raw-byte element name with
`surrogateescape`, so the hook's raw log and the ledger agree on one key. The capture's report does not read those two
functions: it takes its pid-to-element and tool-pid maps from the shard parse (`JobserverReads`, `UX-1440`), which
decodes the raw log with `ignore`. Measured by the scratch script `shard1546.py` (track B scratchpad, round 187): the
shards give `pid_to_element {5: 'e.bst'}`, while the ledger row keeps `'e\udcff.bst'` (the `UX-1512` canon). One raw-byte
element therefore reaches the report under two keys.

## Decomposition

surfaces: `tools/jobserver/` shard parse (`JobserverReads`, `UX-1440`) and its element decode; the capture report's pid-to-element and tool-pid maps
guards: a capture pin with one raw-byte element, the report's token table
gap: the shard parse keeps `ignore`, so the report reads two keys for one element
track: bounded

## Required Fix

Decode element names in the shard parse with `surrogateescape`, or carry a second decode for the jobserver maps. The
owner decides which; the two differ in what the shard parse keeps for every other Plane 2 consumer.

## Out of Scope

Other Plane 2 consumers' display of a raw-byte element name.

## Acceptance Test

A capture with one raw-byte element yields one key in the report's token table.

## Outcome (round 196, 2026-12-04) — 🟢 Done

**Premise:** held — the shard parse gave the report `{5: 'e.bst'}` for the element the ledger keys `'e\udcff.bst'`.

### The gap, measured

```text
$ python3 s1600.py   # one make process, element b"e\xff.bst", raw log of UX-1546's guard; at 02686548
shards ({'e.bst': {5}}, {'e.bst': 4000000}, {5: 'e.bst'})
serial {5: 'e\udcff.bst'} ({'e\udcff.bst': {5}}, {'e\udcff.bst': 4000000})
```

`shards` is `JobserverReads.finish()` after `shard_records(..., reads=True)`, what the capture report reads; `serial`
is UX-1546's two readers. They disagree, so the token table keys the element twice.

### After

```text
$ python3 s1600.py   # this commit
shards ({'e\udcff.bst': {5}}, {'e\udcff.bst': 4000000}, {5: 'e\udcff.bst'})
serial {5: 'e\udcff.bst'} ({'e\udcff.bst': {5}}, {'e\udcff.bst': 4000000})
$ python3 t1600.py   # 400,000 START/END lines, shard_records(reads=True), best of 5
02686548 5.283 s    this commit 5.357 s
```

With `reads`, the log opens with `surrogateescape`; `JobserverReads.name` hands the parse each line in the `ignore`
form it read before and keeps `raw[(sandbox, pid, ignore form)] = raw form` off that line; `add` keys the three maps by it.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | the shard parse opens with `ignore` again | 4 of 6 (both report cases, plain and gzipped, 1 and 2 shards) |
| A2 | `add` keeps the `ignore` key | 5 of 7 |
| A3 | the raw form keyed by the plain name alone, not `(pid, plain)` | `test_a_plain_name_and_its_raw_forms_stay_apart_...`: 1 |
| A4 | the key without its sandbox | `test_a_reused_pid_in_another_sandbox_keeps_its_own_name`: 1 |

The breaker's find: a first cut keyed the raw form by the plain name, so a real `e.bst` beside `e\xff.bst` read as
`{5: 'e\udcff.bst', 6: 'e\udcff.bst'}` while `read_pid_to_element` read `{5: 'e.bst', 6: 'e\udcff.bst'}`; A3 is it.
Codex on PR 382: keyed `(pid, plain)`, a pid reused by another sandbox took the first one's raw name; A4 is it.

`test_the_records_keep_the_ignore_form` holds the other direction: every other Plane 2 consumer reads what it did.

### Deviation from the Required Fix

None: the second decode, for the jobserver maps alone. A plain name and its raw forms stay apart in the maps, as the
serial readers keep them; the rest of Plane 2 still merges them under the `ignore` form, as before this row.

