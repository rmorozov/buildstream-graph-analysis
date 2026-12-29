# UX-4240: the pilot kit keeps two files that nothing reads

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the backlog overview of 2026-12-29 | **Serves:** R4 | **Topic:** guards | **Area:** bga | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_pilots_files_say_whether_it_can_be_enforced.py`

**Raises:** `bga/cli.py`, `bga/needs.py`: a new command has its parser, its handler and its row there; what it does is in its own module.

## Motivation

A pilot is run to learn three things: the capture's overhead, the gate's false alarms, and whether a class of build has the history that `PILOT_ENFORCE=on` needs. The kit writes a line per build to
`builds.tsv` and a line per report to `verdicts.tsv`, and `docs/guides/pilot.md` leaves the counting to the reader: `sort -u` over the artifacts, join two files by three columns, and "count the `band` lines". No command opens either file:

```text
$ grep -rln "verdicts.tsv" bga tools
$
```

## Decomposition

surfaces: a new `bga/pilot_results.py`, `bga/cli.py`, `bga/needs.py`, `docs/guides/pilot.md`, `docs/guides/cli.md`, the command table
inputs: one kept folder; artifacts that repeat lines; two builds of one second; a verdict without its build; each word of the fourth column, of an older and a later kit too; builds that failed; classes; a torn line; no pilot there
track: bounded: a reader of two fixed files

## Required Fix

One command prints for each class the builds judged and not judged, how many failed, the overhead against uncaptured builds, and whether the class has enough history to enforce. It reads the files of a pilot that runs on 0.10.0.

## Out of Scope

What the kit writes and how a build is judged (`UX-4142`, `UX-4143`). JSON: nobody reads this by program yet, and both files are tables already.

## Acceptance Test

On the lines that the kit of 0.10.0 wrote in the rehearsal of `UX-4140`: its counts, by hand and by the command. The kit of this tree, run, writes what the command reads. Mutations: a repeated line counted twice; the 1% rule counted as history; a failed build judged.

## Decision

- **Text, and no contract.** `bga pilot-results [DIR ...]` prints; a contract would be a promise about a file that the pilot's end makes useless.
- **A verdict belongs to the build line beside it, in its own folder.** Two pull requests' jobs that start in one second have one name.
- **Enough history** is a fact about the last 10 captured builds that finished: each was judged by the class's own history (`elements`, `band`), so `PILOT_ENFORCE=on` would have judged it. Under 10 the answer is "not known yet".
- **The overhead has a range or is not said.** Captured and uncaptured builds are different changes. The middle of all pairs' ratios with its 95% range (Hodges-Lehmann, from the rank-sum test) needs no assumption about how build times spread.
- **A word that it does not know** is shown by name and counts neither as history nor as a job that fails. `elements` is what `UX-4143` will write.

## Outcome (round 349, 2026-12-29)

The gap: 101 lines of the rehearsal, and no command. The close, on those lines (`tests/fixtures/pilot_kept`), with the counts by hand first:

```text
$ cut -f4,6 builds.tsv | sort | uniq -c        38 captured 0, 1 captured 130, 1 captured 255, 38 plain 0
$ cut -f4,5 verdicts.tsv | sort | uniq -c      8 band 0, 3 band 5, 3 rule 0, 5 rule 4, 4 rule 5

$ bga pilot-results tests/fixtures/pilot_kept
review, default: 78 builds
  captured     40, 2 of them failed or cancelled and not counted below
  uncaptured   38, left out by the sample
  judged       23 of 38
                 11 by the total time of earlier builds: 8 passed, 3 less efficient
                 12 by the fixed 1% rule, which fails no job: 3 passed, 5 slower, 4 less efficient
  not judged   15 with no report, as the first build of a class has none
  would fail   3 with PILOT_ENFORCE=on
                 20261228T205002Z  less efficient
                 20261228T205729Z  less efficient
                 20261228T213907Z  less efficient
  overhead     a captured build took 10% longer (95% range: 23% less to 63% longer); too wide to tell an overhead from none, from 38 captured and 38 uncaptured builds
  can enforce  no: 5 of the last 10 captured builds were judged by the class's own history
               PILOT_ENFORCE=on would let the others pass, whatever they took
               total times are a fair measure only where each build builds the same elements
```

The same lines as the 39 artifacts of the rehearsal, 24 copies of most, give the same answer in 0.3 s.
`examples/ci/bga-pilot.sh` is unchanged since the 0.10.0 commit `df576216c`, and the guard runs it and reads what it wrote.

**The overhead does not come out of reviews of all sizes.** The pairs of the rehearsal, build by build, differ by 2.9% (`UX-4140`); the files do not say which are a pair, and the range is 23% less to 63% longer. The guide says to build one commit twice for a figure of a few percent.

**Mutations**, 32, each red on the guard's 27 cells without the kit's run:

```text
a repeated line counts twice        5   the rule is history                 3   band is no history                 3
elements is no history              9   a failed build is judged            5   none is a verdict                  1
a refusal is a verdict              1   exit 5 fails no job                 2   verdict by name over folders       1
a lone verdict is lost              1   a lone verdict makes a build        1   window 9                           7
the first ten decide                2   one gap allowed                     4   too few not said                   1
totals not said                     2   unready is uncaptured               1   overhead takes failed builds       2
overhead upside down                2   range of half the width             5   range twice as wide                4
too wide not said                   1   a torn line is read                 1   torn not counted                   1
each torn copy counts               1   classes pooled                      1   oldest reds shown                  1
raw names                           1   no exit 2                           1   a later column refused             1
smallest class first                1   a lost build line is a finished build 1
```

"None is a verdict" was green at first: no cell had a `none` with exit 0. The one that has it was added.

**The outside review** of `2192c9341` found one: a verdict whose build line is lost was taken for a finished build, though the report also runs after a failed one. Its end is now unknown, said, and left out of every count (`TestWhatIsJudged`).

**Deviation:** none. Not read: the files of a pilot of weeks, for there is none yet.
