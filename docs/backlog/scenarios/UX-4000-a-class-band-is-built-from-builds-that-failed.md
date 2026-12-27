# UX-4000: a class's noise band is built from builds that failed, and one cold build refuses it

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R4 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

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
