# UX-4140: the pilot kit has not run on a real project's changes, so nothing says when it may fail a job

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the pilot readiness reading, 2026-12-28 | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — a reading, not code

## Motivation

[`pilot.md`](../../guides/pilot.md) says to set `PILOT_ENFORCE=on` once the false alarm rate is known. No one knows it on any project: the kit's only real builds are 19 of a four-element project (`UX-4020`).
The gate's threshold was read on repeats of one freedesktop-sdk cut, and a review builds what its change re-keys, which is different work each time.

22 captures of freedesktop-sdk are on `captures/fdsdk/*`. 11 share one contract. Judged as the kit judges, each after ten random orders of the other ten (`replay.py RUNS --orders 10`, with and without `-- --allow-cross-host`):

```text
                        judged by the band   by the 1% rule   by nothing   exit 4 or 5
the kit's default                0                100              10       39 of 110
PILOT_CROSS_HOST=on            110                  0               0       19 of 110
```

- Those 11 ran on five CPU models. No model had the four kept builds that the band needs, so every verdict was the 1% rule's, and `PILOT_ENFORCE=on` enforces that too (`UX-4141`).
- Two of the 11 built other elements (LLVM). They are all 19 reds of the second line, and 15 of the 39 of the first. The other nine rebuild one cut on several commits.

## Decomposition

surfaces: `docs/audits/data/round-344/` (`series.json`, `rehearsal.py`, `replay.py`), `.github/workflows/pilot-rehearsal.yml`
inputs: a change that re-keys few elements, many, the same as an earlier one; a failed, a cancelled, a slowed build; a history on one CPU model and on several
track: judgement: what the readings say about `PILOT_ENFORCE`

## Required Fix

One series on GitHub's free runners, on the released kit after `PILOT_ENFORCE`'s shared-agent faults are fixed. 40 builds, each on a runner of its own: the base commit's cache is warmed, the change applied, and the kit's three steps run with
`PILOT_ENFORCE=on` and every other switch at its default.

- **Changes**: `release/26.08`'s own, December 2026, on `components/gstreamer-plugins-good.bst` (425 elements). BuildStream's keys say what each re-keys: 29 changes re-key 4 to 93 elements and no compiler, cmake or python3. The changes that
  do re-key one are left out, since they do not fit a job; the reading says nothing about them.
- **History**: the 15 oldest changes, and one build that fails and one that is cancelled after five minutes.
- **Reviews**: the 14 newest changes, two repeats of a history change, and seven slowed ones: a command that burns CPU for 10%, 50% or 100% of the unslowed build's wall, read on the same runner just before.
- **Overhead**: each unfaulted job builds its change twice on its runner, with and without `bga`, every second one in the other order.
- **After it**: `replay.py` judges the same builds in other orders, with other windows and with `PILOT_CROSS_HOST=on`. It also puts a slowed build into the history, as if it had merged, and judges the next one as slow (`UX-4160`).

Read: false alarms (exit 4 or 5 on an unslowed review), slowed builds that go red, by share; what the cancelled and failed builds leave on the agent and in the verdicts after them; the overhead with its spread.

**Said before any build:**

1. More than half of the reviews are judged by the 1% rule or by nothing: the runners differ.
2. The widest review is red with nothing wrong in it, because more work is more time.
3. A build slowed by 10% passes. One slowed by 100% is red after a history whose newest build is the same change, and not reliably after another.
4. So enforcing is not reasonable for reviews that build what they changed. It may be for a class that builds the same set each time, a nightly.

`PILOT_ENFORCE=on` is called reasonable for a class of builds only where at most 1 in 20 unslowed builds is red and each build slowed by 50% is. 16 reviews with no red still allow a rate up to 17% (95%), and the replays share their builds: the
pilot's own two weeks decide.

## Out of Scope

A fix to the gate or the kit: each fault found gets its row. Machines other than GitHub's. CodSpeed.

## Acceptance Test

`docs/audits/round-344.md` has the table of every job (what judged it, its exit code, its walls) and the answer to each of the four sentences above, right or wrong.

## Outcome (round 344, 2026-12-29)

**The answer: not for reviews.** 40 builds, every job in [`round-344.md`](../../audits/round-344.md):

```text
                                     unslowed, of 16    slowed by 50% or 100%, of 6
red as the kit was                                 8                              3
red by the band alone (UX-4141)                    3                              0
```

The band judges totals, and a review's total follows how much its change re-keys. Of the four sentences said before, three held, the first barely; the build slowed by 10% was red and not green.

The replay is the check of the reading: on the 23 reviews, in the order they were built, `replay.py --orders 0` gives the live job's verdict for each.

**Filed**: `UX-4142`, `UX-4143`, `UX-4144`. **Overhead**: 2.9% of the time of the 31 pairs with no added slowdown, about 30 s on a short build.

**Deviation:** run on main at `78f1ffd4a`, for 0.10.0 was not released. Other widths of `PILOT_BAND_WINDOW` were not replayed. Two trial runs of four small jobs came first; they showed a missing package and two faults of the rehearsal's own steps.

**Mutations:** none. A reading adds no guard; the one code change it asked for has its table in `UX-4141`.
