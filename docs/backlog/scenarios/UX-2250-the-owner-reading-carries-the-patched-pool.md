# UX-2250: the owner's reading carries the patched pool's three arms

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-2017, UX-2213 | **Found by:** Ruslan, 2026-12-18 (D3 of the 12-18 backlog overview) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_owner_reading_resumes_and_records.py`

## Motivation

`UX-2216` reads the patched pool on CodSpeed x64, which pins a job to 8 of 16 vCPUs. The owner's one 16-core run
(`tools/owner_reading.py`) is the only planned reading at 16 cores, and it had no leg that runs `--bst-patch`.

## Decomposition

surfaces: `tools/owner_reading.py` (`LEGS`, `parse`), `examples/11-serial-giant/graviton_arms.sh` (`patched`),
`tools/patched_arms.py`, `docs/guides/real-project.md`
input classes: a dry run (fake builds, no logs), a measured leg with stamped logs
journey: the owner's 16-core reading (`UX-2017`)

## Required Fix

A `patched` leg: `graviton_arms.sh patched` (11-serial-giant and 13-mixed-graph; `off` and `auto` at the safe cap,
`patched` at builders = cores; three interleaved repeats), its rows `UX-2216` and `UX-2215`, and the leg's entry
carrying `tools/patched_arms.py`'s reading beside the builds.

## Out of Scope

Running it: the owner's host. A default change.

## Acceptance Test

`test_every_row_has_a_leg_and_every_leg_carries_its_arms` names `UX-2215` and `UX-2216` among the rows and finds the
six arms in the dry run's `patched` entry; drop the leg and it reds.

## Outcome (round 225, 2026-12-19) — 🟢 Done

**Premise:** held — the owner's run had no `--bst-patch` leg.

`tools/owner_reading.py` carries `patched` (rows `UX-2216`, `UX-2215`; 40 min upper bound), and its entry
keeps `tools/patched_arms.py`'s reading beside the builds; a measured leg the reader refuses is `failed`, so a
resumed run repeats it. `--dry-run` writes the six arms x three repeats.

| Mutation | Reddened |
|---|---|
| the `patched` leg removed from `LEGS` | `test_every_row_has_a_leg_and_every_leg_carries_its_arms` (rows miss `UX-2215`, `UX-2216`) |
| a measured leg whose reader refused its evidence kept `ok` (Codex P1 on #425) | `test_a_measured_patched_leg_the_reader_refuses_is_failed_and_retried` |

### Deviation from the Required Fix

None.
