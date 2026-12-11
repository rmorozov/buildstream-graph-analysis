# UX-2017: one script the owner runs on a 16-core host returns one JSON

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D4: a script in the repository the owner runs, returning the numbers as JSON) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

Four rows wait on a 16-core x86 host only the owner has: `UX-1280` (six `graviton_arms.sh` legs), `UX-1520`
(off/auto pairs on the hardened head, plus cost per token), `UX-1548` (the three subpool arms,
`tests/subpool_measure.py`) and `UX-1858`'s 16-core arm (gate on and off). Today each is a page of manual steps
with output pasted back by hand: `UX-1280`'s Required Fix alone has a prerequisite block and a loop over six legs.
Nothing has been run since the rows were filed (`UX-1280` on 2026-10-02).

## Decomposition

surfaces: a new `tools/owner_reading.py` (stdlib), calling `examples/11-serial-giant/graviton_arms.sh`,
`tests/subpool_measure.py` and `bga doctor --jobserver`; `docs/guides/real-project.md` (one section)
guards: `--dry-run` with a fake leg runner; a leg that fails; a resumed run that skips finished legs; a leg the head
cannot run yet (the gate before `UX-1856`) recorded as skipped with its reason
gap: each reading is hand-run and hand-carried
track: judgement — which legs, and what the JSON keeps raw versus derived

## Required Fix

`python3 tools/owner_reading.py --out reading.json` on a fresh clone:

- checks the prerequisites (`bwrap`, `/nix` writable, BuildStream version, userns), stages the toolchain, and runs
  `bga doctor --jobserver` first, refusing to measure on a failure it names;
- writes the host line (`lscpu`, `free`, kernel, SMT, cgroup and affinity CPUs, load before each leg) and the head sha;
- runs the legs of the four rows, three repeats each, resumable by leg, and appends each leg's result as it lands;
- writes one JSON per run: per leg, the arm, walls, peak, cores busy, the books' verdict and the `::notice` lines raw,
  plus a tarball of the logs beside it;
- says the run's wall-clock estimate before it starts, and the session pastes the JSON into the four rows.

## Out of Scope

Interpreting the readings: the four rows do that. A CodSpeed route (`UX-1281`, postponed by the owner 2026-12-11).

## Acceptance Test

`--dry-run` with the fake leg runner writes a JSON that the four rows' readers parse, kills between legs resume
without re-running finished ones, and a failed leg is recorded and does not stop the rest. Mutation: drop the resume
check, and the resumed run re-runs a finished leg.

## Outcome
