# UX-2288: the architecture document names none of the patched pool, the keeper or the scenario lab

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 53, 2026-12-19 | **Serves:** a session orienting from `architecture.md` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-3764; the guard is that row's

## Motivation

`docs/design/architecture.md` is "start here to orient". Its `bga capture` row and `tools/` line list the tracer's
parts; three parts shipped since review 51 and none is named in it or in `docs/design/areas/`:

```text
$ grep -c "bst-patch\|bst_patch\|keeper\|vcpu\|model_sensors" docs/design/architecture.md docs/design/areas/*.md
docs/design/architecture.md:0
docs/design/areas/bga-replay.md:0   bga-viewer.md:0   bga.md:0   tools-native_trace.md:0   tools.md:0
$ ls tools/jobserver/bst_patch.py tools/jobserver/keeper.py tools/jobserver/model_sensors.py tools/vcpu/lab.py
(all four exist)
```

The patch launcher (`UX-2212`), its keeper (`UX-2220`), the modelled-capture sensors (`UX-2273`) and the lab under
`tools/vcpu/` (`UX-2271`..`UX-2277`) are in `jobserver.md`, `jobserver-protocol.md`, `cli.md` and fixing-guide §6 only.
The area chapter on the jobserver subtool (`tools-native_trace.md:30`) says the package holds "the pool and the
ledger" and does not say that bst itself now runs under it.

## Decomposition

surfaces: `docs/design/architecture.md` (the `bga capture` line and a Verification Log entry), `docs/design/areas/tools-native_trace.md`
guards: `test_the_verification_log_is_true.py` (the entry must credit an item whose closing commit precedes the edit)
gap: a prose change to the document needs its own closing item; a review commit is not one
track: bounded

## Required Fix

Name `--bst-patch` / `bst_patch.py` / `keeper.py`, `model_sensors.py` and the lab in the capture line, one sentence each
with the guide that has the rest, and one sentence in the area chapter; add the Verification Log entry crediting this row.

## Out of Scope

Moving any guide's text here; the lab's own design.

## Acceptance Test

`grep -c "bst_patch\|keeper\|vcpu" docs/design/architecture.md` reads at least 3, and `test_the_verification_log_is_true.py` is green.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3764`](UX-3764-design-pages-and-round-history-say-what-is-no-longer-so.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
