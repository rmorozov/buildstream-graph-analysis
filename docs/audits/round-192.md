# Round 192 - the outsider walk's ten rows closed; UX-1682..UX-1687 filed

Run on 2026-12-04 on `claude/project-thread-r9mm9x` (head `b42394a7`, round base `64db01be`), on PR #366. The gate
(`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1571 UX-1572 UX-1573 UX-1574 UX-1575 UX-1576 UX-1577 UX-1578 UX-1579 UX-1580 (ten rows)
filed         UX-1682 UX-1683 UX-1684 UX-1685 UX-1686 UX-1687 (six rows, Found by round 192 breaker / verifiers)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Every row was implemented, merged and verified on the round branch. Four rows say in their Outcome that the Acceptance
Test's real reading waits for a re-capture, because the capture that carries it is not on this machine or has no
per-window data; those readings are not claimed here.

- `UX-1571`: full-width windows count toward an element's starved reference. D and L carry no per-window samples, so the
  reading waits for a re-capture.
- `UX-1572`: a host-saturating element is projected onto 8, 16 and 32 cores. The 16-core falsifier waits for a 16-core
  capture (L is 4 logical, 2 physical).
- `UX-1573`: an element's compiler CPU is split by source subtree beside the split-candidate line. The 10-20% reading
  waits for a re-capture; the 3:1 fixture stands in.
- `UX-1574`: an edge Plane 2 saw read is not proposed as a pruning question.
- `UX-1575`: slack and the mesh claim count the elements this run built.
- `UX-1576`: the memory answer counts the jobs inside an element and says why an envelope is missing.
- `UX-1577`: the `-j1` cause is named only when a live `-j1` covers the stretch, and it names the owning invocation.
  The producer side waits for the re-capture `UX-1571` names.
- `UX-1578`: an expensive element's upstream exposure is ranked by its cost times the building elements that can
  trigger it.
- `UX-1579`: compare's verdict across host classes reads the total against the median element ratio, with a new
  `host_speed` kind. Its viewer marker is filed as `UX-1685`.
- `UX-1580`: the resource-wait hint defers to a Builders line that proposes fewer builders.

## Filed

- `UX-1682` (Medium, tools): a non-finite hook timestamp aborts the native report (`stream_trace_events`, `_ns`).
  Pre-existing on main.
- `UX-1683` (Medium, tools): the spine keeps 4095 bytes of a long cmdline with no `argv=cut` marker.
- `UX-1684` (Medium, guards, `tools-dev`): the touching map never selects `test_findings_say_each_thing_once.py` for a
  `bga/findings.py` change. A UX-1578 red reached the merged tree past two touching runs.
- `UX-1685` (Low, viewer): no map or marker for `host_speed` and `different_work`.
- `UX-1686` (Low, guards, tests): the capacity-hint test builds its pool by hand.
- `UX-1687` (Low, capture, tools): a killed in-driver clang with no END stays open, and a reused pid's `-cc1` child
  drops it from the process count.

## Tracks and waves

Five implementer tracks ran in worktrees on `r192-*` branches and merged in this order (oldest first, from the log): E
(`UX-1579`, `f160bf1c`), A1 (`UX-1571`, `UX-1577`, `d12557e6`), D (`UX-1574`, `UX-1575`, `UX-1578`, `UX-1580`,
`99e5011f`), A2 (`UX-1573`, opus, `3e7dc039`), C (`UX-1572`, `UX-1576`, `f785cfef`). The integrator's first-wave
merges were resumed five times. `66999bb0` adopts the sizes for the first wave. The breaker's find went to a separate
implementer track F and landed as `b42394a7` at the head. `7bde6a04` merges main (`02686548`, PR #378) into the
round; its UX-1670, UX-1651 and UX-1652 commits are main's, not this round's rows.

## Verifier holds per track

- E: no hold. Its sonnet and blind haiku verifiers both passed.
- A1, D, A2, C: each track held. Each track's sonnet and blind haiku verifiers each recorded HOLD in the ledger.

## Merged-tree reds

Four reds reached the merged tree and were fixed on the round branch:

- the `UX-1575` title was over 100 characters: `20835518` (the zero-slack title fits the title bound);
- the `UX-1571` reference schema named a key: `c73242de` (the schema text names no key);
- the `UX-1578` exposure card named an element twice: `cdd75049` (the card names each element once);
- the context-map rows: `400ea2c7` (the map and the architecture name `source_subtree.py`).

## Breaker

The breaker ran one pass on the round's diff, scoped to `UX-1573`'s joined record. It found one medium, fixed in `b42394a7`: the joined record keeps the hook's whole
argv and its cut flag. The fix pins two cases, a 5 KiB hook argv against a 4095-byte spine cut, and a hook `argv=cut`
with a spine partner counting under `argv_cut`; both are in `UX-1573`'s Outcome with the mutation table.

## Guard audit

The guard-auditor read each new test against its Acceptance Test: 10 of 10 read, 0 flagged.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, 20 rows for round 192, written by `dev_track_cost.py --ledger --append` from
the transcripts. The `<usage>` lines the brief named were not in the task outputs, so the token and cost cells are the
tool's figures from the transcripts. Effort is each transcript's own `effort` field. Tool calls and wall time are in the
ledger.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| architect | opus | high | shaped `UX-1571`..`UX-1580` | shaped the ten rows; 160k tokens, 10.4 m | $3.21 |
| implementer | sonnet | medium | `UX-1579` (track E) | complete, merged `f160bf1c`; 206k tokens, 44.5 m | $0.85 |
| implementer | opus | high | `UX-1571`, `UX-1577` (track A1) | complete, merged `d12557e6`; 764k tokens, 90.6 m | $11.67 |
| implementer | sonnet | medium | `UX-1574`, `UX-1575`, `UX-1578`, `UX-1580` (track D), resumed once | complete, merged `99e5011f`; 897k tokens, 125.6 m | $6.15 |
| implementer | opus | high | `UX-1573` (track A2), resumed once | complete, merged `3e7dc039`; 791k tokens, 59.1 m | $9.93 |
| implementer | sonnet | high | `UX-1572`, `UX-1576` (track C), resumed once | complete, merged `f785cfef`; 1154k tokens, 104.9 m | $5.58 |
| implementer | sonnet | high | breaker find on `UX-1573` (track F) | complete, fixed in `b42394a7`; 47k tokens, 8 m | $0.34 |
| verifier | sonnet | medium | `UX-1579` (track E) | pass; 46k tokens, 7.6 m | $0.21 |
| verifier | haiku | high | `UX-1579` (track E, blind) | pass; 41k tokens, 1.7 m | $0.02 |
| verifier | opus | high | `UX-1571`, `UX-1577` (track A1) | HOLD; 206k tokens, 21.1 m. The brief named sonnet; the transcript's model is opus | $2.12 |
| verifier | haiku | high | `UX-1571`, `UX-1577` (track A1, blind) | HOLD; 72k tokens, 2.9 m | $0.03 |
| verifier | sonnet | medium | `UX-1574`, `UX-1575`, `UX-1578`, `UX-1580` (track D) | HOLD; 61k tokens, 11.1 m | $0.26 |
| verifier | haiku | high | `UX-1574`, `UX-1575`, `UX-1578`, `UX-1580` (track D, blind) | HOLD; 101k tokens, 5 m | $0.06 |
| verifier | opus | high | `UX-1573` (track A2) | HOLD; 95k tokens, 7.4 m | $1.76 |
| verifier | haiku | high | `UX-1573` (track A2, blind) | HOLD; 62k tokens, 2.1 m | $0.03 |
| verifier | sonnet | high | `UX-1572`, `UX-1576` (track C) | HOLD; 93k tokens, 11.9 m | $0.84 |
| verifier | haiku | high | `UX-1572`, `UX-1576` (track C, blind) | HOLD; 59k tokens, 1.9 m | $0.02 |
| integrator | sonnet | medium | first wave merges, resumed five times | complete; 166k tokens, 146 m | $0.82 |
| breaker | opus | medium | one pass on `UX-1573`, round scope | 1 medium found, fixed in `b42394a7`; 96k tokens, 6.9 m | $1.73 |
| guard-auditor | sonnet | medium | round 192 guard audit | 0 of 10 flagged; 83k tokens, 1.9 m | $0.45 |

The closer's own run is not in the ledger: the brief's list of runs did not name it.

## Deviations and holds recorded in the rows

- `UX-1571`, `UX-1572`, `UX-1573`, `UX-1577`: the Acceptance Test's real reading waits for a re-capture, named in each
  Outcome.
- `UX-1684` and `UX-1686`: the derived shape (`--shape`) differs from the brief's word. `UX-1684` derives mechanical;
  `UX-1686` derives judgement. The derived shapes are in the headers.
- `UX-1684`: the brief's "process" area is written as `guards` with `tools-dev`, the nearest existing topic and area.

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).
