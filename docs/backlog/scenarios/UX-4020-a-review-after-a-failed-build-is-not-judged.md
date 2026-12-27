# UX-4020: the pilot kit does not judge the review that follows a failed build

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the backlog reading of 2026-12-27, running the pilot kit's `report` on the builds of [`UX-4000`](UX-4000-a-class-band-is-built-from-builds-that-failed.md) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_past_build_counts_by_one_rule.py`, `tests/unit/test_a_pilot_kit_runs_report_only.py`

## Motivation

`examples/ci/bga-pilot.sh` keeps every captured build and gives `bga compare` the newest kept one as the baseline, whatever became of it. A failed or cold baseline is refused, exit `6`,
which `PILOT_ENFORCE=on` passes. So after each red build of a class the next review is not judged: its comment says `NOT COMPARABLE`, and its job is green. Where the band refuses, no
comment is written at all. `UX-4000` mends the band, not the baseline.

## Decision

```text
Asked:     `bga compare @class CANDIDATE`, from the store or `--bundles`; the kit no longer unpacks a bundle or chooses one
None:      no build counts: exit 8, as a band that cannot be drawn. The kit writes `NOT JUDGED` with the refusal, `none` in verdicts.tsv, and passes
Rejected:  `@prev` walking back: it is "the run before" in every command, and a reader who names it wants that run
           the choice in shell: the rule would then be in two languages
```

## Decomposition

surfaces: `bga/cli.py` (a baseline by class), `examples/ci/bga-pilot.sh` (`report`), `docs/guides/pilot.md`, `docs/guides/ci-comment.md`, `docs/guides/cli.md`
inputs: the last kept build failed, was interrupted, was cold, built nothing, or is of another host; none of the kept builds counts; a store and a directory of bundles
track: judgement

## Required Fix

The baseline is the newest earlier build that counts by `UX-4000`'s rule, asked of `bga compare` and not chosen in shell. A build that could not be judged says so in its comment.

## Out of Scope

What `@prev` means. Whether a build that could not be judged fails the job: it passes, as Ruslan chose in `UX-3622`.

## Acceptance Test

The kit's `report` with `PILOT_ENFORCE=on` on real builds: a slower one exits `4` also after a failed build, an unchanged one exits `0`, and one with nothing to be judged by says so in the comment. Mutations: the kit takes the newest bundle; `@class` takes the newest run; the comment is left out.

## Outcome (round 338, 2026-12-27)

**On real builds**: 19 BuildStream 2.8.2 builds through the kit's `capture`, each a commit that changes two elements: 11 whole and 1 cold of 23 to 26 s, 6 that failed at 3 s, and one whose
commands hash 1.5 times as much. Then the kit's `report` with `PILOT_ENFORCE=on`, by `main` at `0d14e8ad7` and by this branch, on the same bundles:

```text
$ BST_BIN=/opt/bstvenv/bin MB=4000 docs/audits/data/round-338/gate_on_real_builds.sh build /tmp/g338
$ BST_BIN=/opt/bstvenv/bin docs/audits/data/round-338/gate_on_real_builds.sh judge /tmp/g338 examples/ci/bga-pilot.sh
                                       main: job exit, comment                       branch: job exit, comment
unchanged, all finished                0   NO SIGNIFICANT CHANGE (+0.4%)             0   NO SIGNIFICANT CHANGE (+0.4%)
slower, all finished                   4   REGRESSED (+50.7%)                        4   REGRESSED (+50.7%)
slower, 5 of the last 10 failed        0   NO SIGNIFICANT CHANGE (+50.7%)            4   REGRESSED (+50.7%)
unchanged, last one failed             0   NOT COMPARABLE, baseline failed           0   NO SIGNIFICANT CHANGE (+0.4%)
slower, last one failed                0   NOT COMPARABLE, baseline failed           4   REGRESSED (+50.7%)
slower, and the class began cold       0   no comment, exit 6                        4   REGRESSED (+38.4%)
```

**Mutations:**

```text
@class takes the newest run            19 failed     the kit takes the newest bundle       9 failed
@class with none exits 0                3 failed     the kit writes no NOT JUDGED          2 failed
a command names the deleted copy        1 failed
```

**Deviation:** the job still passes where nothing could be judged, and the comment now says so in every case but the first kept build of a class, which has none. An older bga does not know `@class`, so the guide says that the kit's script and
`PILOT_BGA_COMMIT` move together.
