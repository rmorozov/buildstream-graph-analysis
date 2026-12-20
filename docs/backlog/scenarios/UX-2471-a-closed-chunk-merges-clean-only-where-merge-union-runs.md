# UX-2471: a closed chunk merges clean only where merge=union runs

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 237's verifier of UX-2413 | **Serves:** every lane that lands while another is open, and the steward | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open

## Motivation

After UX-2413 the one file two lanes' closes both append to is the last `docs/backlog/scenarios/closed/NNNN.md` chunk.
Its clean merge rests on `.gitattributes`' `merge=union`: deleting that line reds
`test_two_rounds_close_without_a_shared_line.py` with `('237+238', 1, ['docs/backlog/scenarios/closed/0001.md'])`.
Whether GitHub's server-side merge and its mergeability check honour the built-in union driver is unmeasured; on
2026-10-01 two PRs appending at one closed table's end merged clean locally and GitHub still asked for a catch-up.
Second shape, measured 2026-12-20 catching round 237 up onto eb924277f: main moved UX-2334's row from `closed/0013.md`
into a new `closed/0014.md`; the union merge kept the base's 0013 row too, so UX-2334 stood in both chunks and
`test_every_scenario_has_exactly_one_row_across_the_two_files` redded. Union cannot express a move between chunks.

## Decomposition

surfaces: `.gitattributes`, `tools/dev_close_task.py` (`_close_one`, `closed_files`), the closed chunks
guards: two pull requests each closing a row, opened against one main
gap: the walk proves a local merge; the steward merges on GitHub
track: judgement

## Required Fix

Measure it on GitHub: two draft pull requests that each append one closed row to the same chunk, and whether the second
reads mergeable after the first lands. If it does not, closed rows move to per-round files like the runs fragments.

## Out of Scope

The registers UX-2413 builds; the closed rows' format.

## Acceptance Test

The two-PR reading is pasted (the `mergeable` field of the second after the first merges); if it is a conflict, the
walk gains a step that reds on a shared closed chunk with the union line removed and greens after the fix.
