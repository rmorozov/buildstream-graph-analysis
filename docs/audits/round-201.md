# Round 201 - analysis and capture lane: UX-1376, UX-1496, UX-1688, UX-1681, UX-1771 closed; UX-1770 filed

Run on 2026-12-05 on `claude/project-thread-nhstfh`, base `main` 3ca511e7, caught up to `bc0a6583` (#384) for the
two rows filed on #366. One lane of the steward's round from the 2026-12-05 backlog overview; the steward catches up and
merges. The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1376 UX-1496 UX-1688 UX-1681 UX-1771 (five rows)
filed         UX-1770 (from UX-1681) UX-1771 (Codex on #384, relayed by the steward; closed here)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1376`: `bga correlate` with no Plane 2 report refuses with one JSON object on stdout under `--format json`, and
  names what the run lacks before what to pass.
- `UX-1496`: `bga snapshot` reads 143 as an interrupt like 130, from the tracer's `INTERRUPT_EXIT_STATUSES`, and only
  when the tracer returned that status for its own interrupt.
- `UX-1688`: `bst_rebuild_set` returns the cuts plus every element a path from a cut reaches through a final `build`
  edge, as BuildStream's cache key covers a build dependency's runtime closure.
- `UX-1681`: the capture artifact (14 days) already held the whole raw log, 2,293,358,435 bytes inside a 137,240,502
  byte artifact; the CPU samples were scratch. `run`/`report --cpu-samples` keep and read them; the note and
  `capture-context.txt` name the re-derive command.
- `UX-1771`: a framed argv word holding whitespace rides as `argv_words` to the subtree fold.

## Filed

- `UX-1770`: a dispatchable job that re-derives a kept capture, because artifact downloads are refused here (403).

## Breaker

One cheap pass (sonnet, medium) on the lane's diff before the catch-up found 3. A `bst` exiting 143 by itself read as
"Interrupted" (fixed: the tracer's own status must match). `report --cpu-samples` with a mistyped path gave a report with
no CPU windows and rc 0 (fixed: refused, rc 1). `correlate --format json --output FILE` prints the refusal on stdout and
writes no FILE: left as is, since the Acceptance Test names stdout.

## Deviations

- `UX-1681`: byte-for-byte holds for `load_and_summarize`'s keys on a fixture; the run-only keys come from the published
  report, and the real 2.29 GB log was not re-derived here (`UX-1770`).
- `UX-1681`: `run --cpu-samples` is hidden from the nested help, which sits at its 72-line cap; `cli.md` names it.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| breaker pass 1 | sonnet | medium | `UX-1376`, `UX-1496`, `UX-1681`, `UX-1688` | 3 found, 2 fixed, 1 noted | 38k | 15 | 105 s |
