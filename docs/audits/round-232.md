# Round 232 - lane R2, "the patched arm's extra CPU": UX-2370 closed, UX-2371 filed

Run on 2026-12-19 on `claude/project-thread-n87ye9`, base main `b1386cade`. Lane R2 of the 2026-12-19 backlog
overview. The reading is a CodSpeed x64 run in `bst-perf-tools/bga-bench`; the close is the session's: row moved by
`dev_close_task.py --move --note-file`, derived counts printed, ledger row, this document.

```text
closed        UX-2370 (patched's +31% CPU is builders 8 against 2, not the patch)
filed         UX-2371 (`sh` and `buildbox-fuse` CPU is attributed to no element)
index         derived: `dev_close_task.py --counts` (printed, not committed)
readings      run 50503098503 on b1386cade + this round (CodSpeed x64, 8 of 16 vCPUs, safe cap 2)
```

## The reading

| arm | builders | host CPU s | traced s | outside s | wall s |
|---|---|---|---|---|---|
| off | 2 | 161.0 | 113.61 | 47.45 | 48.55 |
| off8 | 8 | 210.0 | 119.11 | 90.89 | 46.9 |
| auto | 2 | 165.0 | 113.04 | 51.28 | 50.33 |
| auto8 | 8 | 210.0 | 116.78 | 93.1 | 49.06 |
| patched | 8 | 211.0 | 116.88 | 94.14 | 49.52 |

The builder count carries the CPU; the patch adds 1 s over `auto8`. The extra is outside the elements: the sampler
reads `buildbox-fuse` +21.7 s and `sh` +20.2 s against `off`. The table and its deltas are in `UX-2370`.

## The gates

- **Reader guard**: `test_the_patched_cpu_split_names_where_the_cpu_went.py`, five mutations red.
- **No breaker, no verifier agents**: the round adds a reader, a sampler and a script mode, no systems code; the
  reading is the check. Not run: a guard-auditor pass.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | lane R2, round 232 | round 232 closed | 300k | 70 | 75 m | $6.00 |
