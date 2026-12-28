# UX-4000: a class's noise band is built from builds that failed, and one cold build refuses it

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_past_build_counts_by_one_rule.py`

**Raises:** `bga/cli.py`, `bga/report/ci_comment.py`, `bga/report/text.py`, `bga/run_store.py`, `tools/bga_view.py`

## Motivation

`bga compare --band-from-class` takes the last ten runs of the candidate's class and host, whatever became of them. A build that failed part way gives its short
time to the band as a build's; `UX-156` keeps it out of the aggregate and out of `snapshot`'s own baseline, not out of here. Fourteen review builds of one host,
the candidate changed as named ([`band_members.py`](../../audits/data/round-337/band_members.py)):

```text
                                                     band                      verdict
candidate +40%                                       2335 .. 2427 s            REGRESSED
candidate +40%, 5 of the 10 failed at 300-2000 s     434 .. 3661 s             NO SIGNIFICANT CHANGE
candidate +4%, 6 of the 10 failed at 300 s           277 .. 324 s              REGRESSED, against a band no whole build is in
one of the 10 was a cold build                       none, exit 6              "a noise band may only be built from runs of the same kind"
```

So five red reviews among the last ten let a 40% slowdown through, and one cold build of a class stops its gate until ten more builds have passed. The page's band
(`tools/bga_view.py`, `history`) takes its runs by the same kind of list, without the class.

## Decision

```text
Rule:      one module, `bga/counted.py`: a build counts when it finished, was not suspended, built something, and is of the candidate's class, host and kind.
           A kind that is not recorded matches any (UX-55); a candidate that built nothing is judged beside any (UX-2851)
Walk:      `run_store.runs_of_class` goes past what does not count until the window is full, and returns the reasons. A run of another class is not named:
           it was never of the population
Time:      only builds begun before the candidate, so an answer once given stays the same when the store grows
Said:      `baseline_band_passed_over` in compare/v2, the comment's band line, the report's, and the refusal
Page:      the same rule without a window. Its cost over the whole store, and with it the window, is UX-4005's
Rejected:  a count of "too many failed" that turns the gate off: it hides the slowdown behind the red builds
```

## Decomposition

surfaces: `bga/run_store.py` (`runs_of_class`), `bga/cli.py` (the refusal's count), `tools/bga_view.py` (`history`), `docs/guides/ci-comment.md`
inputs: a member that failed, was interrupted, built nothing, or was cold beside a cached candidate; a window whose newest ten are all such; an old run that records neither
track: judgement

## Required Fix

The members are the newest runs that finished and are of the candidate's kind; the walk goes past the others and the answer counts what it passed and why, as it does for the host. The page takes the same members.

## Out of Scope

The width of the band. A list the caller gives with `--baseline-run`: there a cold run stays a refusal.

## Acceptance Test

The four rows above: the first two both REGRESSED, the third against a band of whole builds, the fourth judged. Mutations: take a failed run; take a cold one.

## Outcome (round 338, 2026-12-27)

**The gap and the close**, `band_members.py` on a store of 300 that `plant_store.py` cloned from one real BuildStream build, `main` at `0d14e8ad7` and this branch:

```text
                                          main: band, verdict                         branch: band, verdict
candidate +40%                            36.2 .. 38.0 s    REGRESSED                 36.2 .. 38.0 s   REGRESSED
candidate +40%, 5 of the 10 failed        -811 .. 1377 s    NO SIGNIFICANT CHANGE     36.2 .. 37.9 s   REGRESSED
candidate +4%, 6 of the 10 failed         292 .. 306 s      WITHIN OBSERVED RANGE     36.2 .. 38.0 s   REGRESSED
one of the 10 was a cold build            none, exit 6                                36.2 .. 37.9 s   NO SIGNIFICANT CHANGE
```

**Real builds**, 19 of them through the pilot kit, are in [`UX-4020`](UX-4020-a-review-after-a-failed-build-is-not-judged.md).

**Mutations** of the rule and its readers, each on `test_a_past_build_counts_by_one_rule.py` with the trend's, the kit's and the export's files (83 pass, 1 skipped unmutated):

```text
a failed or interrupted run counts    20 failed     the walk stops at the window         15 failed
a run of another kind counts           6 failed     later builds vote                    10 failed
a run that built nothing counts        4 failed     the count is not published           11 failed
an unreadable context counts           1 failed     the comment does not say it           9 failed
an unrecorded kind is refused          2 failed     the page takes every run              7 failed
snapshot takes the newest finished     1 failed     the page gives no reason              2 failed
                                                    the page repeats the last line        1 failed
```

**Deviation:** a suspended run does not count either: its clock holds the sleep. The page has no window yet (`UX-4005`). `bga snapshot`'s own baseline asks the same rule first and falls
back to the newest finished build, whose refusal explains itself. The page's reason, where a pair is refused, is now the mismatch itself and no longer the last line on stderr.

**The verifier** found four things in it. A build kept outside the store in a folder that is no stamp was its own `@class` baseline from `--bundles`, and later builds voted on it: its clock
now says when it began. The bundle test did not see which bundle was opened. One odd `build_class` in a neighbour stopped a listing. `prune` can delete what the next build of a class would be judged
by (`UX-4021`, filed).

```text
time only by a stamped name   2 failed     another bundle is opened      1 failed
no time rule outside a store  4 failed     an odd class is read as is    1 failed
```

**Codex** on PR 582: an old capture without a built count had its whole trace decoded for each past build. The read now ends at the first build task: 0.43 s before and under 0.1 ms after on a trace of
54 MB. Mutations: decode it always, 1 failed; miss a key that lies across two reads, 1 failed.
