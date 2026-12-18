# UX-1579: compare's verdict across host classes is the total against the median element ratio

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** outsider walk round 4, LLVM in fdsdk + fdsdk re-walk, 2026-12-04 (Ruslan's thread) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_cross_host_verdict_reads_against_the_median_ratio.py

## Motivation

`bga compare` C (`783dba2b-cold-b4j4-45353008659`, EPYC 7763) vs `captures/fdsdk/615ab47f-cold-b4j4-46757126385` (D: 126 elements, Xeon 8573C 4/2 cores): total ×0.881, median element ×0.875, so nothing moved beyond host speed; the verdict reads "IMPROVED -11.9%" with the cross-host caveat underneath.

Write-up: project folder `outsider-walk-2026-12-04/outsider-walk-round4.md`.

## Decomposition

Surface: `bga/compare.py` verdict. Input classes: same host class; different class with uniform drift; different class with an outlier.

## Required Fix

When the host classes differ, the verdict compares the total ratio against the median ratio and says "no change beyond host speed" inside the band.

## Out of Scope

Noise bands.

## Acceptance Test

C vs D reads no change beyond host speed; a fixture with one outlier element reads changed; a mutation using the raw total reddens it.

## Decision

```text
Route:     with `host_comparison.status == 'different'` and a median ratio, improved/regressed becomes `host_speed`
           ("no change beyond host speed") when |candidate - median x baseline| x 100 < baseline x _SIGNIFICANCE_PCT
           (inside a band's half-width when one exists); the median is computed before the verdict; `different_work`
           first; the --fail-on-* gates keep the raw direction, as `different_work` does (~1809)
Rejected:  changing the gates (a uniform real regression across a farm would pass); a new noise threshold
Files:     bga/compare.py (~1349-1358, ~1809); bga/schema_hints.py (~66, ~306); bga/report/text.py (~1874);
           bga/report/ci_comment.py (~461); tests/unit/test_a_cross_host_verdict_reads_against_the_median_ratio.py
Guard:     that file - different hosts, every element and the total at x0.88 read host_speed; one outlier 5% off the
           median reads improved; same host reads improved as before
Mutation:  skip the host_speed branch - case 1 reds
Class:     product
Invariant: none
Split:     track E
Question:  none
```

## Outcome

Gap measured (`bga compare C/run D/run`, EPYC 7763 vs Xeon 8573C, before the change):

```text
Verdict: IMPROVED (... -11.9%)
```

Close measured (same command, after):

```text
Verdict: NO CHANGE BEYOND HOST SPEED
  the hosts differ; total x0.881, median element x0.875 - the build moved with the host, not beyond it
```

Mutation:

| mutation | reddened | count |
|---|---|---|
| skip the host_speed branch (`elif False:`) in `_compare_results` | `test_uniform_drift_across_hosts_is_host_speed` | 1 failed, 3 passed |

Reverted: 4 passed.

Deviation: `VERDICT_MARKERS` has six shapes for six kinds and the validator refuses a shared one, so `host_speed` took a new `square-open` in `MARKER_SHAPES`; `views.js` draws any unknown shape as the diamond polygon, as it does `square`, so the trend glyph is not yet distinct. The three guides name the label (`test_the_compare_schema_names_every_verdict.py`).

**Codex review** (#366 at 40a3a7e4, P2): outside the host-speed band the verdict kept the raw direction. Across hosts,
an improved, regressed or unchanged total is now read against `median x baseline` both ways (`_host_adjusted_kind`);
inside the band an unchanged total stays "no significant change". The `--band-from-class` gate keeps the raw band
reading; `host_adjusted_line` prints the prediction beside the verdict in the text and the CI comment.

```text
the guard's fixture, cross-host        40a3a7e4 -> this fix
five x0.88, one at 4 s (21.6 s / 24 s)  IMPROVED -> REGRESSED, "total x0.900, median element x0.880 - 0.48s slower
                                        than the median predicts"
four x0.88, two x1.24 (24 s / 24 s)     NO SIGNIFICANT CHANGE -> REGRESSED, "... 2.88s slower than the median predicts"
```

| mutation | reddened | count |
|---|---|---|
| outside the band, the raw direction again | raw-better; raw-equal; the text line | 3 failed, 6 passed |
| an unchanged total not reclassified | raw-equal | 1 failed, 8 passed |
| the band gate reads the shown verdict | the gate keeps the raw direction | 1 failed, 8 passed |
| the text's reason line dropped | the text line | 1 failed, 8 passed |
