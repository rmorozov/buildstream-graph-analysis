# Round 310 - a sandbox is named after its own element or nobody

Run on 2026-12-25 on `claude/project-thread-lsiwyl`, base main `575cab9e8`. The right-names lane of the backlog overview: four ways a report blamed the wrong element.

```text
closed        UX-3427 (a killed build's open element), UX-3428 (a late START line), UX-3430 (a nameless sandbox doubts its possible owners),
              UX-3431 (tokens of a name two sandboxes had)
filed, open   UX-3580 (a sandbox with one of its records missing), UX-3581 (a sandbox no log describes, named by elimination),
              UX-3582 (a short tag two elements share); UX-3583..UX-3599 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

```text
                                            main                          this round
whole captures that carry digests (10)      -                             the same reports, whole
build killed, digests lost, 59 cuts of one  372 named, 59 wrongly         318 named, 0 wrongly
build killed, digests kept, three captures  8174 of 8515 named, 0 wrongly 8515 of 8515, 0 wrongly
serial capture without digests              25 of 25 named, by time       16 of 25 named
a sandbox nothing names                     its element's dependencies    its possible owners are uncovered
                                            offered as never read
```

A report says less where it cannot be sure. Captures made by a current `bga` carry digests. `bga compare` of the serial capture's two reports says "no
significant change", with no finding new or resolved.

The reading is `docs/audits/data/round-310/who_owns_it.py`, over freedesktop-sdk captures from the `captures/fdsdk/*` branches.

## Budgets raised, for the owner's veto

- `tools/bst_native_build_tracer.py` 14147 to 14254 lines, `tools/jobserver/ledger.py` 1328 to 1331 (`tests/quality_reference.json`). The adoption also
  writes the cells of round 308's two new files and its smaller `controller.py`.

## Checks

- **Breaker**: one design pass and four on the code. The passes on the code found a crash inside a step, a sandbox seen in part, an owner picked by a
  proxy twice, and a tag that is the tail of a name; each is answered or filed.
- **Verifier**: PASS on four, with one guard gap, closed.
- **Guard auditor**: 2 of 41 flagged, both kept: one goes red with the unlisted-tag mutations, the other's row does carry its `element`.
- **Mutations**: 45, all red over a green baseline.
- **Codex**: no findings on the first head.
- **CI**: one red on the first head. The current-capture fixture wrote one sandbox's decision row three times under one pid; it writes each once now.
- **Not measured**: a real `bst` that is killed.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · signal · wrong-element · `bst` is killed before it prints an element's START line and a neighbour with the same commands takes the sandbox, on main too · `kill -9`
- low · `tools/bst_native_build_tracer.py` · failed-write · wrong-element · a retry whose own START line was lost is settled by its first try's whole log, on main too · `START Staging sources`
- low · `tools/bst_native_build_tracer.py` · scale · slow · each unresolved `.bst` tag is compared with every element, 1.3 s at 3,000 of each · `_nameless_sandboxes`
- low · `tools/jobserver/ledger.py` · failed-write · wrong-element · a decision row lost to a full disk leaves one row for two sandboxes, on main too · `/dev/full`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-3427, UX-3428, UX-3430, UX-3431 | no new High left; nine answered, three filed | 670k | 38 | 52.9 m | $5.13 |
| verifier | opus-5-6 | unknown | UX-3427, UX-3428, UX-3430, UX-3431 | PASS on four; one guard gap, closed | 166k | 35 | 49.9 m | $1.93 |
| guard-auditor | haiku-5-5 | high | the changed tests | 39 of 41 can fail; two flagged, kept | 132k | 23 | 6.1 m | $0.18 |
| session | opus-5-6 | unknown | UX-3427, UX-3428, UX-3430, UX-3431 | designed, built, measured, closed | 549k | 157 | 90.7 m | $11.56 |
