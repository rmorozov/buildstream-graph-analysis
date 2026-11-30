# Round 176 - the outsider walk's round 3 on fdsdk: five rows closed, four held for a field reading

Run on 2026-11-28: the outsider walk on the freedesktop-sdk capture (Ruslan's thread) filed nine gaps
(`UX-1397`..`UX-1405`). Five closed here; four are implemented and held for a field reading. Round 175
is the last document, so this round takes 176.

```text
closed        UX-1398 UX-1400 UX-1401 UX-1402 UX-1403
in progress   UX-1397 UX-1399 UX-1404 UX-1405 (implemented; field reading waits on a capture)
index         dev_close_task.py --counts: 1349 scenarios, 11 open, 1338 closed
```

## What closed

- `UX-1398`: an edge what-if splits work removed from work moved. The doxygen edge reads -20.1% removed; the
  openssl edge removes 0 ms and its moved part is bounded at 35.7 s on 2 physical cores.
- `UX-1400`: compare names the edge diff and the residual past the median ratio; the host class keys RAM by whole GiB.
- `UX-1401`: analyze proposes doxygen -> libxml2 (-20.1%) on cap783, unasked; 5.0 s, 0 replays. A target's only
  dependency is never a candidate.
- `UX-1402`: a serial stretch is judged by 2 min on the chain as well as 15% of the build.
- `UX-1403`: latent heavies drop joint-order members; Start with is Next's first element; the compare caveat names its reason.

## Still open

Each is 🟡 In Progress, with a `Field reading pending:` line in its Outcome:

- `UX-1397`: starved minutes on a fresh builders-4 capture.
- `UX-1399`: attribution >= 95% on a fresh cold fdsdk capture.
- `UX-1404`: live dispatch with cuts components/llvm.bst.
- `UX-1405`: builders-1 replay within 15% of 1.04 h on a capture with starved fields.

## Deviations and holds recorded in the rows

- `UX-1401`: the Required Fix's "into a critical-path element" condition is dropped; every build edge whose removal prunes the chain is a candidate.
- `UX-1404`: the cuts input defaults to `""` where the Required Fix says "default the current eight"; the rebuild set is byte-identical either way. Its verifier passed with two holds; the live-dispatch half is open.
- `UX-1400`: the RAM bucket is whole GiB, Ruslan's call (2026-11-28).
- `UX-1403`: its Outcome records two touching tests red and not this task's (`docs/audits/mutation.md` missing; three capture flags absent from cli.md).

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 176. Four architect shapes are included, since every run is a row.
The friction cells are `—`: no closing friction line was recovered from the transcripts. The transcript set holds
one re-verify (UX-1399); no re-verify transcript exists for UX-1397, UX-1401, UX-1403 or UX-1405.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| implementer | opus | high | UX-1398 removed vs moved | complete; UX-1398 a966a09e | $5.58 |
| implementer | sonnet | high | UX-1398 verifier holds, rework | complete; holds reworked | $0.80 |
| implementer | opus | high | UX-1401 pruning proposals | complete; UX-1401 cf0c1f07 | $27.69 |
| implementer | opus | high | UX-1399 attribution | complete; UX-1399 5bdf26b5 | $14.48 |
| implementer | opus | high | UX-1400 compare cause | complete; UX-1400 51b61407 | $6.65 |
| implementer | sonnet | medium | UX-1400 end-to-end compare guard | complete; guard for UX-1400 | $0.16 |
| implementer | sonnet | medium | UX-1403 one voice | complete; UX-1403 f5553e35 | $1.70 |
| implementer | sonnet | medium | UX-1404 capture cuts | complete; UX-1404 e58c2bc5, reworked | $0.53 |
| implementer | opus | high | UX-1402 then UX-1397 | complete; UX-1402 199d12a6, UX-1397 c4b0603b | $10.18 |
| implementer | opus | high | UX-1405 contended replay | complete; UX-1405 db6eab65 | $6.86 |
| verifier | sonnet | medium | UX-1398 verifier | complete | $0.34 |
| verifier | haiku | high | UX-1398 blind verifier | complete | $0.30 |
| verifier | sonnet | medium | UX-1399 verifier | complete | $0.26 |
| verifier | sonnet | high | UX-1399 re-verifier after rework | complete | $0.41 |
| verifier | haiku | high | UX-1399 blind verifier | complete | $0.07 |
| verifier | sonnet | medium | UX-1400 verifier | complete | $0.27 |
| verifier | haiku | high | UX-1400 blind verifier | complete | $0.07 |
| verifier | sonnet | high | UX-1401 verifier | complete | $1.35 |
| verifier | haiku | high | UX-1401 blind verifier | complete | $0.49 |
| verifier | sonnet | high | UX-1402 and UX-1397 verifier | complete | $0.91 |
| verifier | haiku | high | UX-1402 and UX-1397 blind verifier | complete | $0.18 |
| verifier | sonnet | high | UX-1403 verifier | complete | $0.86 |
| verifier | haiku | high | UX-1403 blind verifier | complete | $0.33 |
| verifier | sonnet | medium | UX-1404 verifier | complete; pass with two holds | $0.15 |
| verifier | sonnet | high | UX-1405 verifier | complete | $0.65 |
| verifier | haiku | high | UX-1405 blind verifier | complete | $0.06 |
| verifier | haiku | high | UX-1404 blind verifier | complete | $0.07 |
| architect | opus | high | UX-1399 shape | complete; shaped | $1.06 |
| architect | opus | high | UX-1400, UX-1403, UX-1404 shape | complete; shaped | $1.48 |
| architect | opus | high | UX-1398 and UX-1401 shape | complete; shaped | $1.54 |
| architect | opus | high | UX-1397, UX-1402, UX-1405 shape | complete; shaped | $1.21 |
| integrator | sonnet | high | UX-1397..UX-1405 integrator | complete; merged the round | $1.19 |
| guard-auditor | sonnet | high | guard audit of the round's tests | complete | $0.36 |
| closer | haiku | medium | UX-1398, UX-1400..UX-1403 closer | closed five rows, four held with pending readings, ledger rows, round 176 doc; not committed yet at this row | $0.07 |
