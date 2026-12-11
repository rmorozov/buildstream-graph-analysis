# UX-2017: one script the owner runs on a 16-core host returns one JSON

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan on the backlog overview thread, 2026-12-11 (decision D4: a script in the repository the owner runs, returning the numbers as JSON) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Decision

Eleven legs, cheap first and `memgiant` last (it drives memory to 1.5x RAM): `subpool` (UX-1548, `arms` x3),
`tokencost` (UX-1520, new `subpool_measure.py tokens`: `bga-token run --cap 1` around `/bin/true` against a FIFO pool
beside `/bin/true` alone), `calibrate` and the six `graviton_arms.sh` legs (UX-1280), `pairs` and `overhead`
(UX-1520), and `gate` (UX-1858), which runs once `graviton_arms.sh`'s usage line names a `gate` mode. The JSON keeps
raw: every `builds.txt` line, every `::notice`, the ledger's `final` rows and its controller actions per build; derived
only `cores_busy` (cpu over wall). The rows interpret. Resume is by leg against the same head; a dry-run reading never
resumes into a measured one.

## Outcome (round 218, 2026-12-11) — 🟢 Done

**Premise:** held — each of the four rows was a page of hand steps; one command now runs them all and writes one JSON.

### The gap, measured

```text
$ ls tools/owner_reading.py
ls: cannot access 'tools/owner_reading.py': No such file or directory
```

UX-1280's Required Fix was a 10-line prerequisite block and a six-leg loop pasted back by hand; UX-1520, UX-1548 and
UX-1858's 16-core arm had no steps at all.

### After

```text
$ python3 tools/owner_reading.py --out live.json --only pairs     # this container: 4 Xeon CPUs, bst 2.8.2
prerequisites 11/11 ok; staging exit 0; doctor exit 0, 14 checks, none failed
pairs ok, leg 1234 s; 6 builds, 2 notices, tarball 126 KB / 18 files
off  1 209.57 s cores 2.15 peak 4 | auto 1 192.96 s cores 2.28 peak 3 books balanced
off  2 188.88 s cores 1.76 peak 4 | auto 2 217.95 s cores 1.31 peak 3 books balanced
off  3 203.08 s cores 1.33 peak 4 | auto 3 209.20 s cores 1.33 peak 4 books balanced
$ python3 tests/subpool_measure.py tokens
tokens bare 1 1702.4us acquires 0   | tokens client 1 3037.9us acquires 1000   (x3, within 6%)
```

The first live run refused at staging: the venv lacked a zstd reader, so the prerequisites now probe
`nix_closure.zstd_backend()` and the remedy installs `.[nix]`. A 4-core reading is not the 16-core one; the walls are
the runner's witness only.

### Mutations verified red and reverted (7)

| # | mutation | reddened |
|---|---|---|
| A1 | the resume check dropped (the Acceptance Test's) | resumes, failed-leg: 2 failed |
| A2 | a failed leg stops the rest | failed-leg, raising-leg: 2 failed |
| A3 | a raising leg not caught | raising-leg: 1 failed |
| A4 | the leg's `needs` ignored | skipped-with-reason: 1 failed |
| A5 | another head resumes | another-head: 1 failed |
| A6 | the books dropped from a build | every-row-has-a-leg: 1 failed |
| A7 | a dry run resumes into a measured reading | dry-run-never-resumes: 1 failed |

### Deviation from the Required Fix

The JSON carries per-build ledger reductions, not a per-acquire audit time: the controller logs no audit duration,
so `tokencost` measures the client's cost per token and `controller_actions` counts the ticks.

```text
$ python3 -m pytest -q -p no:randomly tests/unit/test_the_owner_reading_resumes_and_records.py
10 passed in 1.58s
```

Codex on #413: a resume whose CPU or memory set differs from the one the finished legs ran on is refused
(`--fresh starts over`), so a leg never carries another host's line.
A `--plan --fresh` preview no longer moves the reading aside or deletes its state directory (Codex on #413).
