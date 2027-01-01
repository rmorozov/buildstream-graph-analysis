"""UX-238: which tier each test file is in, measured rather than guessed.

Google's small/medium/large/enormous, adapted to what this suite
actually does. **The measured duration is the rule**; the descriptions
below say what tends to be slow, not what decides:

* **small** - pure Python over in-memory fixtures. No subprocess, no
  node, no real tool. The **default**: a file not listed below is
  small, which is right for 164 of 224 files.
* **medium** - spawns a process (the `bga` CLI, a node harness) or
  writes a run directory. Seconds, not milliseconds.
* **large** - builds scale fixtures, streams traces, drives real
  process trees. Tens of seconds each.
* **enormous** - needs a real `bst`/`bwrap` build. That tier already
  existed as the `bst` marker and keeps its name; `bst-tests` in CI is
  the job that runs it.

Measured with `pytest tests/ --durations=0`, summed per file over
setup+call+teardown, on the container that produced round 29:

```text
3102 passed, 3 skipped in 373.14s
160 files    18.2s   small    (5% of the time, 73% of the files)
 53 files   184.0s   medium
  7 files   159.0s   large    (43% of the time, 3% of the files)
```

Re-measured 2026-08-25 (round 39), after CI killed the small tier at
its 90s budget:

```text
small tier before   130.4s   24 files at or above the medium floor,
                             one of them 61.7s on its own
small tier after     16.4s   the same 2,431 tests, none of them moved
                             out of the suite - only out of the tier
```

The drift is the mechanism working as designed and nobody reading it:
a file joins `small` by default, so twenty-four of them crossed the
floor one at a time and only the aggregate budget could see it. It saw
it.

Re-measured 2026-08-27 (round 47, `UX-336`), and the same drift had
happened again — fourteen files over the medium floor, one of them
above the *large* one:

```text
small tier before   81.7s test time, 33s wall at -n auto   103 files
small tier after    35.5s test time, 11s wall at -n auto    89 files
```

The whole suite moved with it, and the parallelism is the larger half:

```text
full suite, single process   642s   4,131 passed, 18 skipped
full suite, -n auto          194s   4,131 passed, 18 skipped   3.3x
skip census                  identical between the two, reason for reason
```

Re-measured 2026-08-28 (round 56), and CI caught it the way the design
says it should — the small tier's own timeout, not a review:

```text
                  wall at -n auto   wall single-process   CI budget
small tier before           74.3s                236.4s    90s / 120s
small tier after             8.6s                 22.3s
```

Both CI steps were over, not just the one that reported: the parallel
step is budgeted at 90s and the single-process step at 120s, and the
tier was at 74s and 236s. The parallel step failed first and `bash -e`
stopped the job before the second could say so.

Twelve files, and this time the cause has a name rather than being
twelve independent drifts. `UX-359` ruled that a guard measures the
page a *user* gets — an exported page, booted in a real Chromium — and
converted fourteen guards to it. That is the right rule and it is why
round 55's defects were findable at all; it also means those files now
do what `test_the_page_has_geometry.py` does, and belong where it is.
The twelve were 213s of the tier's 214s: every other file in the
default tier is under a second, so the split is not a judgement call.

`-n auto` is how every tier runs now (`make`'s `PYTEST_XDIST`). The
tiers still matter: they are what `make test-small` selects, and 11s is
a different kind of loop from 33s.

**The lists are the exceptions, not the taxonomy.** Adding a test file
costs nothing here unless it is slow, and a slow one that is not listed
is caught by the small tier's own wall-clock budget rather than by
review - see `test_the_tiers_are_a_partition.py`.

A file moves tier when its *measurement* moves, not when it feels
slower. Re-measure with the command above before editing either list.
"""

import json
import pathlib
import re

# Above this, a file is `large`. Below `MEDIUM_CEILING_S`, it is small.
LARGE_FLOOR_S = 15.0
MEDIUM_FLOOR_S = 1.0
#: `UX-4641`: from here CI's record places a file that no list names. Lower it when `tools/dev_small_tier.py` is red.
RECORD_FLOOR_S = 5.0
RECORD = pathlib.Path(__file__).with_name("ci_reference.json")

#: `UX-3820`: the junit properties `conftest.py` puts on a case, and the seconds under which it puts none.
PAGE, WIDE, PLACED_FLOOR_S = "shared_page_s", "wide_fixture_s", 0.1

# `UX-522`: the census set - guards whose subject is the **tree**, so
# no diff can point at them. `dev_touching.py` unions these into every
# selection, because a grep from the diff can never reach them and
# round 75 measured what that cost: of five defects the per-item suite
# caught, `test-touching` could not have named two, and both were this
# class (`UX-503`'s register cap, `UX-502`'s skip census - the first
# and second rows below by that route).
#
# Derived, not typed. `test_the_selector_carries_the_census.py` recomputes
# it: a file that walks a path rooted at the repository **and** that a
# grep from any non-`__init__` source module never selects, **or** one
# that calls a curated tool function whose own body derives a count
# from the tree or a named index file (`UX-730`). Adding a guard of
# this shape without listing it here reddens that file.
#
# Measured: 716 tests, **36.6s at `-n auto`** (`UX-730` moved it from
# 272 tests/10.80s at 14 files) - what every `test-touching` run now
# pays to stop being wrong about this class.
CENSUS = (
    # `UX-718`: subject is `tools/dev_refresh_analysis.FIXTURES`, a
    # fixed pair - a diff to the analyzer or a schema names neither.
    # Reddened all four CI jobs on `89b1ddf`, quiet at 251 files locally.
    "tests/unit/test_a_committed_analysis_matches_the_analyzer.py",
    "tests/unit/test_a_derived_figure_is_printed_not_committed.py",
    "tests/unit/test_a_guard_reads_only_what_a_clone_has.py",
    "tests/unit/test_a_case_carries_both_captures.py",
    "tests/unit/test_capture_ref_patterns.py",
    "tests/unit/test_every_agent_file_is_named_in_a_steering_document.py",
    "tests/unit/test_every_direction_names_its_reader.py",
    "tests/unit/test_every_skill_directory_is_named_in_claude_md.py",
    "tests/unit/test_every_skip_reason_is_declared.py",
    "tests/unit/test_one_factory_builds_every_table.py",
    "tests/unit/test_the_agent_configuration_holds.py",
    "tests/unit/test_the_canned_prose_reads_as_written.py",
    "tests/unit/test_the_closed_index_reads_as_one.py",
    # `UX-718`: 18 modules already named in its own docstring make it
    # grep-reachable for those; a *new* module is not. Reddened all
    # four CI jobs on `44d211f`, quiet at 104 files locally.
    "tests/unit/test_the_context_map_is_the_tree.py",
    "tests/unit/test_the_dom_shim_is_one_instrument.py",
    "tests/unit/test_the_palette_is_validated.py",
    "tests/unit/test_the_register_is_terse.py",
    "tests/unit/test_the_viewer_modules_have_a_home.py",
    # `UX-730`: round 98's own misses, plus one sibling this derivation
    # finds by the same rule. Each calls a tool function - `spread()`,
    # `shape_disagreements()`, `table_statuses()`, `backlog_files()` -
    # whose own body reads the tree or a named index file; no `WALKS`
    # name appears in any of the five.
    "tests/unit/test_a_task_declares_its_shape.py",
    "tests/unit/test_docs_links_and_commands.py",
    "tests/unit/test_the_cost_row_is_derived_from_the_selector.py",
    "tests/unit/test_the_fast_check_holds_what_the_suite_holds.py",
    "tests/unit/test_the_loop_stays_fast.py",
    # `UX-737`: the other half `UX-730` measured and deferred - a
    # guard whose population comes from a subprocess (`git ls-files`,
    # `pytest --collect-only`) rather than a tool function. Twelve of
    # the thirteen the deferral named; the thirteenth
    # (`test_docs_links_and_commands.py`) is already above.
    "tests/unit/test_a_counted_figure_is_derived.py",
    "tests/unit/test_a_guard_ledger_names_its_link.py",
    "tests/unit/test_a_guard_that_reads_history_declares_its_depth.py",
    # `UX-2182`: subject is .github/workflows/*.yml, which no module name selects.
    "tests/unit/test_a_job_that_runs_the_suite_lets_it_unshare.py",
    "tests/unit/test_every_invariant_has_a_guard.py",
    "tests/unit/test_every_part_has_a_guard.py",
    "tests/unit/test_the_environment_surface_is_an_inventory.py",
    "tests/unit/test_the_process_documents_derive_their_figures.py",
    "tests/unit/test_the_python_floor_is_a_guard.py",
    "tests/unit/test_the_roles_table_names_who_serves_it.py",
    "tests/unit/test_the_round_history_names_every_audit.py",
    "tests/unit/test_the_styleguide_names_its_guards.py",
    "tests/unit/test_the_tiers_are_a_partition.py",
    # `UX-940`: walks `bga/` for a versioned claim; a diff adding one
    # names no module this file names.
    "tests/unit/test_a_behaviour_claim_names_the_bst_it_was_read_on.py",
    # `UX-1406`: walks `.github/`, `.circleci/` and `tools/` for a line
    # that installs BuildStream; a diff adding one names nothing here.
    "tests/unit/test_the_pinned_bst_is_the_documented_one.py",
    # `UX-1497`, `UX-1592`: walk `.claude/agents/` and the leak example's wrappers.
    "tests/unit/test_an_agent_rule_has_a_card_row.py",
    "tests/unit/test_the_leak_example_stages_what_the_wrapper_runs.py",
    # `UX-2500`: greps `examples/`, `tools/` and the guides for a remove under the caller's home, and (`UX-2550`) lists
    # what they ship against the strace guard's tables.
    "tests/unit/test_an_experiment_never_wipes_the_callers_cache.py",
)


# `UX-418`: **the floors are seconds on one machine, and a report from
# another cannot be compared to them.** Not in any form.
#
# The numbers beside every entry below were measured on a developer
# container. Three CI runs of the drift step taught, in order, that they
# do not travel:
#
# 1. It called three medium files large at 20.4-21.5s; here they are
#    11.3-13.5s single-process. A fixed slack was the first answer, and
#    was wrong by a factor on the first foreign clock it met.
# 2. A scale derived from the report was the second answer, and is
#    wrong too. Measured on CI, the **median** listed file runs at
#    1.05x its recorded number - while `test_report_stays_readable_at_scale`
#    runs at 1.61x and `test_marginal_efficiency_gate` at 1.73x. Neither
#    had grown: here they are 1.05-1.10x their records. The difference
#    is *per file*, so no single scale exists to find.
#
# 3. Comparing **rank** rather than seconds was the third answer, on the
#    argument that the order survives a change of machine. It does not:
#    `test_report_stays_readable_at_scale` is recorded below all 22
#    `LARGE` files here, and on CI it read 25.3s - above 11 of them.
#
# `UX-420` could not reconcile the two figures in 2 and 3. Its file,
# `tests/unit/test_output_schemas.py`, is recorded at 5.7s below, and
# re-measured single-process while UX-420 was being written it read
# 7.1s wall - so CI's 25.3s is x3.5-4.4 of the record, not the x1.61
# item 2 states. One of the two was taken over the file and the other
# over the single test, or the -n auto contention on the runner is not
# uniform across a file; nothing in the repository says which, and
# settling it needs another CI run rather than a re-reading.
#
# **Neither conclusion rests on the figure.** Item 2 is a statement
# about the *spread* between the median and the outliers, which three
# separate ratios support, and item 3 needs only that the ordering
# changed. `UX-420`'s rule reads neither number: it compares CI to CI,
# and never opens this file's records at all.
#
# So the check against these floors runs where they mean something
# (`make test-tiers`) and not in CI, where these seconds describe a
# different machine. That is the distinction this file already drew
# once and `UX-418` had to learn again.
#
# For three rounds `SMALL_TIER_BUDGET_S` below was the CI-side guard
# that did the work, sized against CI's own clock. `UX-421` retired it:
# a wall-clock step budget cannot separate *a runner four seconds
# slower than its siblings* from *a fifteen-second file in the default
# tier*, and by round 67 its window was a second wide either side. It
# became a hang-catcher (`UX-1111`: pytest-timeout), and the per-file rule
# below does the job it was doing.
#
# `UX-420` gave CI the other half - `tests/ci_reference.json`, one full
# run's per-file totals taken *on the runner*, so a later run is read
# against CI rather than against these numbers. One machine against
# itself over time is the only comparison the three failures above
# leave standing.


def recorded():
    """`{path: seconds}` for every listed file, read off its own line.

    Every entry in `LARGE` and `MEDIUM` carries the measurement that put
    it there as a trailing comment, and has since `UX-238` - the lists
    have always been a record as well as a selector. `UX-418` made the
    record readable, because a step comparing a foreign clock to these
    floors needs the numbers the floors were taken with.

    Parsed from this module's own source rather than kept in a second
    structure: two copies of a measurement is how the copies disagree,
    which is the defect `test_the_tiers_are_a_partition.py` exists for
    one level up.
    """
    source = pathlib.Path(__file__).read_text(encoding="utf-8")
    return {
        found.group(1): float(found.group(2))
        for found in re.finditer(r'^\s*"(tests/[^"]+)",\s*#\s*([\d.]+)s\s*$', source, re.M)
    }


# `UX-363`: the two wall-clock budgets, and the measurement they are
# sized against.
#
# The budgets are CI timeouts, so they are set from **CI's** clock, not
# this container's. Measured on the last green run before this item
# (`209812e`, `test (3.12)`), beside the same tier locally:
#
# ```text
#                       CI       local    ratio
# parallel (-n auto)  23.76s      8.5s     2.8x
# single process      21.37s     21.7s     1.0x
# ```
#
# Parallel is *slower* than single-process on CI, which is why the two
# numbers below are not ordered the way they read: a two-core runner
# spends more on four workers than it saves. Locally the ratio is 2.6x
# the other way. A single budget for both would therefore be sized
# against a machine neither step runs on.
#
# **What sizes them.** For three rounds the budget stayed at 90s while
# each re-tier moved the tier further below it, until a file two large
# floors over could land in the default tier and trip neither step. So
# the rule is now stated as an inequality and *checked*, in
# `test_the_tiers_are_a_partition.py`:
#
#   measured  <  budget  <  measured + LARGE_FLOOR_S
#
# The left half says the budget is reachable in normal running; the
# right half says one large file landing in the default tier trips it,
# which is the whole job. Both budgets carry ~1.5x of the measurement,
# and re-measuring is what moves them - not a commit that needed room.
# Two numbers per step, not one, because the runner varies. The first
# green run under these budgets came in at 20.5s and 13.8s against the
# 23.8s and 21.4s measured the run before - a 1.5x spread on the same
# step. Each half of the inequality needs the measurement that makes it
# hard:
#
# * `slowest < budget` - checked against the **slowest** run, or the
#   budget reds on an ordinary bad day.
# * `budget < fastest + LARGE_FLOOR_S` - checked against the **fastest**
#   run, or a large file slips into the default tier on a good one.
#
# A single measurement satisfies the first and quietly fails the second,
# which is this item's own defect one level down: the bound looked sized
# because it was compared against the number that made it look sized.
#
# The two together leave a window, and the budget goes inside it rather
# than at either edge - at an edge, one ordinary run either reds the
# build or reds this guard:
#
# ```text
#             window                    chosen
# parallel    (23.8, 35.5)                33.0
# 1 proc      (21.4, 28.8)                27.0
# ```
#
# **Re-measured 2026-08-29, on all four interpreters of one CI run**
# (round 61, PR #177). The figures above were taken at `UX-363`'s own
# landing; the tier has since grown from 2,486 tests to 2,595, and the
# single-process step hit `timeout 27` on `test (3.9)` - killed with
# the last file at 100%, so its true figure is above 27.0 and unknown.
# Every number below is one green step's own summary line:
#
# ```text
#          parallel (33)   1 proc (27)
# 3.9          25.23        killed at 27.0
# 3.10         25.85          25.83
# 3.11         23.91          23.13
# 3.12         17.34          17.03
# ```
#
# Two things that table says, beyond the failure that produced it.
#
# **The two steps now cost the same.** The comment in `ci.yml` has the
# single-process step as the faster of the two - 13.8-21.4s against
# 20.5-23.8s, "on a two-core runner four workers cost more than they
# save". On this run they are within a second of each other on every
# interpreter and `-n auto` is the *slower* of the pair each time. The
# premise held when the tier was 2,486 sub-second tests; it does not
# now, and the two budgets are correspondingly close rather than six
# seconds apart.
#
# **The window is closing, and it is arithmetic rather than bad luck.**
# `slowest < budget < fastest + LARGE_FLOOR_S` has a solution only
# while `slowest - fastest < LARGE_FLOOR_S`, and the spread between the
# slowest and fastest run above is 8.8s of a 15.0s floor. It is the
# *spread*, not the total, that closes this: the small tier can grow
# for a long time yet, but the day two jobs of one run are fifteen
# seconds apart, no budget satisfies both halves. Written down here so
# the round that meets it recognises it.
#
# **The spread is the runner, not the interpreter.** The first draft of
# this note read the table above as a per-interpreter ranking - 3.12
# fast, 3.9 slow - and proposed stating the budget per interpreter when
# the window closes. The very next run, green under these budgets,
# falsified it:
#
# ```text
#          parallel (31)   1 proc (30)      1 proc, the run before
# 3.9          22.74          24.59          killed at 27.0
# 3.10         21.16          19.60          25.83
# 3.11         21.52          21.43          23.13
# 3.12         23.60          23.50          17.03
# ```
#
# 3.12 was the fastest of the four at 17.03 and is the second slowest
# at 23.50; 3.10 was the slowest at 25.83 and is the fastest at 19.60.
# The ordering did not survive one run, so what these numbers measure
# is which runner a job landed on. Two consequences, both load-bearing
# for whoever re-sizes next: a single run's fastest and slowest are one
# sample of the runner population rather than four samples of four
# interpreters, and a budget stated per interpreter would guard nothing
# it does not already guard. Re-measure across runs, and keep the
# extremes of all of them - which is what the constants below hold.
#
# The one claim the second run did strengthen is the other one: the two
# steps cost the same. Which of the pair is slower flipped between them
# (3.9 and 3.11 have `-n auto` faster, 3.10 and 3.12 slower), and the
# gap is under 1.6s everywhere.
#
# **Round 66 met a third runner, and the single-process step was
# killed at 30.0.** Run 33303144837, head `0ace86b`, `test (3.9)`. Read
# off the **job step timings** rather than pytest's summary line, which
# is the instrument these constants should have been using all along -
# see the note on units below:
#
# ```text
#          parallel (31)   1 proc (30)     runner
# 3.9          29             30, killed   ...2871
# 3.10         27             26           ...2872
# 3.11         23             26           ...2870
# 3.12         19             19           ...2874
# ```
#
# Three interpreters passed the same step on the same commit, so this
# is the runner rather than the tier - the conclusion the previous
# round already reached and this run confirms with a third sample. The
# tier did grow slightly in round 66 (`UX-419` and `UX-420` add about
# fifteen sub-second tests to 2,790), which is nowhere near the 4s
# between 3.9 and its siblings.
#
# **A units defect, found here and worth stating.** Every figure above
# this round came from pytest's own summary line, and the thing the
# budget bounds is the *step*, which also pays for `make`, collection
# and interpreter start - about 0.6s on 3.9, whose step read 30 while
# its summary line read 29.36. So the recorded population and the
# quantity being bounded were never the same measurement, and the gap
# always ran the wrong way: the constants under-stated what the timeout
# actually has to clear. The table above is step seconds; the two
# `_S` constants below are now step seconds too, and the `_FAST_`
# pair is left at its pytest-line value because converting a number
# nobody re-measured would be inventing one - it is the conservative
# direction, since a smaller fastest only tightens the upper bound.
#
# ```text
#             window                    chosen     margin
# parallel    (29.0,  32.34)              32.0     3.0 / 0.34
# 1 proc      (30.0,  32.03)              31.0     1.0 / 1.03
# ```
#
# **The window was about a second wide on both steps**, which is the
# closing this file predicted above ("written down here so the round
# that meets it recognises it") arriving one round later. It never
# quite closed arithmetically - `slowest - fastest` is 11.7s and 13.0s
# against a 15.0s floor - and `UX-421` did not wait for it to. A budget
# with a second of headroom either side is one slow runner from red and
# one re-tier from unsatisfiable, and the deeper problem is that no
# width of window would have helped: the quantity being bounded moves
# for two different reasons and the bound cannot tell them apart.
#
# The table above is kept as the record of what was measured. It is no
# longer what sizes anything - see `SMALL_TIER_BACKSTOP_1P_S` below.
#
# The extremes of all three runs above, which is the whole population
# these constants have. Named by the job that produced each, not
# because the interpreter is the cause - see the note about the runner
# - but so a later reader can find the log.
# `UX-743` re-recorded all four from run 34054287865 (head `b1b664b`),
# where the old figures - 29.0 / 17.34 / 30.0 / 17.03, last measured in
# round 66 - had gone 3x and 4x stale and killed every job:
#
# ```text
# job          step 7 `-n auto`   step 27 single process
# test (3.9)     82s                120s  killed
# test (3.10)    87s                120s  killed
# test (3.11)    66s                120s  killed
# test (3.12)    86s                120s  killed
# ```
#
# The tier did not slow down; it grew. 3102 tests when this file was
# first measured, 7657 collected on that head, 4626 of them small.
# Run 34056892602 (head `b44cf87`) is the first that let step 27 finish,
# and its four jobs are where the single-process pair finally come from
# as measurements rather than kill points:
#
# ```text
# job          step 7 `-n auto`   step 27 single process
# test (3.9)     86s                149s
# test (3.10)    76s                137s
# test (3.11)    70s                125s
# test (3.12)    89s                154s
# ```
#
# The extremes below are over both runs. **Single process costs 1.75x
# the parallel step on CI, not the 2.95x it costs locally** (140.37s
# against 47.53s on a quiet container): this box has the cores to make
# `-n auto` pay more, so an estimate extrapolated from the local ratio
# over-predicted CI at 200-260s. The lesson is the file's own: a ratio
# measured on one machine is not a measurement of another.
# `UX-1111` retired the parallel step, and its two figures with it
# (89.0 slowest, 66.0 fastest); pytest-timeout catches its hang now.
# Round 152 re-read both off run 36527886347 (head `e88c2773`, 473 small
# files), step `Test (small tier, single process)`: 3.9 333s, 3.10 202s,
# 3.11 262s, 3.12 317s; run 36555941231 (`b8072cd7`, 488) sat inside them.
# `UX-1752` re-read them off run 47488717630 (`3ca511e71`, 691 small files; 3.9 and 3.10 left the matrix):
# 3.11 919s, 3.12 897s, 3.13 1017s, 3.14 1036s - 86% of the 1200s backstop.
# `UX-2757` re-read them off run 51424837608 (`44d1f1808`, 826 small files, the slow ones moved out):
# 3.11 612s, 3.12 764s, 3.13 783s, 3.14 565s.
SMALL_TIER_CI_SLOW_1P_S = 783.0  # single process, slowest seen (3.13)
SMALL_TIER_CI_FAST_1P_S = 565.0  # single process, fastest seen (3.14)

# `UX-743`: the population the four figures above were measured on,
# counted in files rather than tests. Files are free to count from the
# tree; a `-m small --collect-only` costs 3.78s on every run of the
# guard that would pay it, whose own CI reference entry is 2.37s - so
# the honest instrument would red the tier-drift gate. One file per
# item is this repository's rule, so the two move together.
#
# `test_the_backstops_were_sized_on_this_tree` reds when the tier has
# grown past 1.5x this. It is a staleness tripwire, not a budget: what
# it asks for is two numbers re-read off a CI run, which is the work
# nothing did for thirty-five rounds while the suite doubled.
SMALL_TIER_POPULATION_FILES = 826  # small-tier files at `44d1f1808`

# `UX-421`. **These are backstops, not budgets.** The distinction is
# the whole item: a budget claims to bound the tier, and a wall-clock
# step timeout cannot, because two different causes move it the same
# way. Round 66 met the proof - `test (3.9)` was killed at 30s while
# 3.10, 3.11 and 3.12 passed the same step on the same commit at 26,
# 26 and 19s. Nothing about the tier differed between those four jobs.
#
# Sized to catch a hang and nothing finer: several times the slowest
# step ever seen, and far enough below the job's own timeout that it
# fails fast with a legible message. A number in this range needs no
# re-measuring when the tier grows by a second, which was the
# maintenance the old budget demanded every re-tier.
#
# `UX-743`: **they are no longer the same number.** UX-421 set both to
# 120 because the two steps then differed by a second; on CI the single-
# process step now costs 1.75x the parallel one, so one number cannot
# sit several times above both. 300 is 3.4x the measured 89s; 900 is
# 5.8x the measured 154s. `UX-1111` retired the 300: the parallel step
# is gone, and `timeout = 300` in pyproject.toml is per test.
#
# **What actually catches a large file in the default tier** is
# `tools/dev_tier_drift.py --against`, run in CI on the 3.11 job. It
# compares each file to CI's own recorded seconds with the run's median
# shift divided out, so a slow runner is not read as a slow file - and
# it names the file, which a timeout never could.
# Round 152: 900 -> 1200, 3.6x the 333s slowest seen. `UX-1752`: 1200 -> 3600, 3.5x the 1036s.
# `UX-2757`: 3600 -> 2400, 3.1x the 783s; `tools/dev_small_tier.py` reds daily past half of it.
SMALL_TIER_BACKSTOP_1P_S = 2400.0  # the single-process step's timeout

# The sizing this replaced, kept because it is the argument `UX-421`
# had to answer rather than a number to restore. The old budget was
# falsified with the smallest `LARGE` file (16.4s) moved into the
# default tier, on CI against the *fastest* run:
#
# ```text
#                        local        on CI at its fastest
# parallel   8.5 + 16.4 = 24.9s  <31   17.34 + 16.4 = 33.7s >31   caught
# 1 proc    23.9 + 16.4 = 40.3s  >30   17.03 + 16.4 = 33.4s >30   caught
# ```
#
# That inequality worked, and it is not what failed. What failed is
# that satisfying it also required the budget to sit *below* the
# slowest ordinary run, and by round 66 the two constraints left about
# a second between them - so an unlucky runner and a mis-tiered file
# produced the same red. The per-file rule has no such problem: it
# divides the runner out before it looks at any file.

LARGE = (
    # `UX-4120`, measured single-process on landing.
    "tests/unit/test_the_pilot_kit_is_safe_on_a_shared_machine.py",  # 22.4s
    # `UX-3710`: nine more, each over the floor alone too. Seconds are CI's own record.
    "tests/unit/test_a_capture_reports_its_own_build.py",  # 197.5s
    "tests/unit/test_a_bst_a_script_runs_by_its_path_stops_cleanly.py",  # 173.7s
    "tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py",  # 103.8s
    "tests/unit/test_a_stalled_reader_costs_a_stop_a_bound.py",  # 68.3s
    "tests/unit/test_a_make_read_as_j1_runs_one_job.py",  # 50.1s
    "tests/unit/test_the_changed_elements_are_judged_by_themselves.py",  # 44.9s
    "tests/unit/test_a_wrapped_make_ends_as_it_does_with_no_pool.py",  # 29.8s
    "tests/unit/test_a_python_builds_tools_join_the_pool.py",  # 26.9s
    "tests/unit/test_blast_reads_the_files_where_bst_is_missing.py",  # 22.7s
    "tests/unit/test_every_printed_next_step_runs.py",  # 22.2s
    # `UX-2757`: 33 files the small tier had taken by default. Seconds are CI's own record, `-n auto`.
    "tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py",  # 717.5s
    "tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py",  # 533.6s
    "tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py",  # 458.7s
    "tests/unit/test_a_minted_pools_books_hold_under_every_fault.py",  # 378.8s
    "tests/unit/test_a_descriptor_the_trust_rule_refuses_is_never_a_pool.py",  # 359.0s
    "tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py",  # 147.0s
    "tests/unit/test_the_escape_reader_folds_finished_subtrees.py",  # 109.1s
    "tests/unit/test_the_selector_carries_the_census.py",  # 76.4s
    "tests/unit/test_a_relay_offers_its_tokens_to_who_waits.py",  # 61.8s
    "tests/unit/test_a_relayed_make_is_no_escape_whatever_its_argv_holds.py",  # 52.7s
    "tests/unit/test_a_killed_trees_unseen_loss_reads_null.py",  # 49.7s
    "tests/unit/test_a_slow_file_says_which_file.py",  # 47.1s
    "tests/unit/test_reading_the_books_streams_the_ledger.py",  # 44.3s
    "tests/unit/test_a_prebuilt_preload_links_no_libc.py",  # 42.6s
    "tests/unit/test_the_sleep_lock_stands_beside_the_build.py",  # 42.3s
    "tests/unit/test_a_waiting_build_gets_the_relays_offers.py",  # 38.8s
    "tests/unit/test_a_dead_bsts_refund_waits_for_its_sandboxes.py",  # 37.7s
    "tests/unit/test_the_make_scan_is_linear_in_a_words_length_and_the_argument_count.py",  # 37.5s
    "tests/unit/test_nothing_the_lab_starts_outlives_it.py",  # 37.4s
    "tests/unit/test_a_dtlto_backend_runs_on_the_farm.py",  # 32.9s
    "tests/unit/test_the_loop_stays_fast.py",  # 32.0s
    "tests/unit/test_a_refused_samples_file_is_named.py",  # 31.9s
    "tests/unit/test_a_width_past_the_relays_cap_relays_at_the_cap.py",  # 30.6s
    "tests/unit/test_a_pending_withdraw_takes_the_schedulers_next_release.py",  # 29.5s
    "tests/unit/test_a_lab_run_is_refused_when_its_harness_lagged.py",  # 28.3s
    "tests/unit/test_a_fallback_that_cannot_relay_keeps_make_inside_the_pool.py",  # 28.0s
    "tests/unit/test_a_compile_on_the_farm_lends_its_token.py",  # 27.9s
    "tests/unit/test_a_long_ledger_reports_in_bounded_memory.py",  # 25.7s
    "tests/unit/test_a_shift_is_the_machines_where_same_key_elements_prove_it.py",  # 25.5s
    "tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py",  # 23.9s
    "tests/unit/test_the_accountant_never_runs_more_than_n_virtual_cores.py",  # 22.7s
    "tests/unit/test_the_giants_time_is_its_compile.py",  # 21.8s
    "tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py",  # 16.9s
    "tests/unit/test_the_lld_wrapper_opts_a_thinlto_link_into_dtlto_when_it_can.py",  # 15.3s
    "tests/unit/test_a_linkers_width_is_its_last_word.py",  # 15.3s
    # `UX-670`, tiered on landing. **61 fresh page loads**, one per
    # folded rail link: the first click renders a chapter and a
    # rendered chapter has a real height, so a second link driven on
    # the same load would be measured against the fix. Three
    # single-process runs: 24.98 / 24.16 / 24.07s.
    "tests/unit/test_a_rail_click_lands_on_its_section.py",  #   24.1s
    # `UX-435`, then `UX-451`. It was medium at 14.2s - "just under the
    # large floor", which is a note about a file one clause from
    # crossing it. `UX-451` added the refused state: a second served
    # page, a second browser, and eight clauses over two viewports.
    # Measured on the same machine either side, 14.22s -> 28.78s, so it
    # is large now by its own measurement rather than by feel.
    "tests/unit/test_the_handoff_box_is_measured_served.py",  #   28.8s
    # `UX-402`: the documented journey, walked. One cold `bst build`
    # against an isolated artifact cache (so the durations are real),
    # one incremental, then analyze, correlate, export and a browser.
    "tests/unit/test_the_journey_has_an_answer_key.py",  #   50.0s
    # `UX-418`'s first catch, and the reason that item exists. All three
    # were listed medium and had grown past the large floor, and nothing
    # said so: `test_the_tiers_are_a_partition.py` reads the lists
    # against each other, not against a clock. Re-measured
    # single-process, which is what the `measure` skill's recipe uses -
    # the CI report is `-n auto` and reads 5-9% higher on these three.
    "tests/unit/test_the_chain_folds_and_clicks_are_counted.py",  #   24.5s
    "tests/unit/test_any_element_can_be_inspected.py",  #   16.6s
    "tests/unit/test_the_handoff_has_a_fixture.py",  #   15.5s
    # UX-257's geometry instrument: a real Chrome over CDP, an exported
    # report per class, and every claim measured at three viewports. It
    # was never listed, so it sat in the default tier at 42.6s and then
    # at 61.7s once `UX-285` and `UX-286` added fourteen checks - which
    # is what finally blew the small tier's budget in CI. The file is
    # four times the large floor on its own.
    "tests/unit/test_the_page_has_geometry.py",  #   61.7s
    "tests/unit/test_process_spine.py",  #   35.8s
    "tests/unit/test_spine_ground_truth.py",  #   26.9s
    "tests/unit/test_analysis_memory_shape.py",  #   24.6s
    "tests/unit/test_trace_stream_and_census_scale.py",  #   19.4s
    "tests/unit/test_snapshot.py",  #   18.9s
    "tests/unit/test_cache_logs.py",  #   18.2s
    "tests/unit/test_doctor.py",  #   15.4s
    # UX-336, re-measured 2026-08-27: the drift the aggregate budget
    # hides, again. `UX-317`'s apparatus checks boot the exported page
    # once per claim and had reached the large floor while sitting in
    # the default tier - the same mechanism round 39 documented, three
    # rounds later.
    "tests/unit/test_apparatus_in_its_place.py",  #   17.4s
    # UX-334's console net: four boots of a real Chromium - two fixture
    # runs, served and exported - and three positive controls that each
    # start a browser of their own to prove one channel of the
    # instrument can still hear. Measured at 13.8s with two controls and
    # 16.4s with the third, which is what moved it over the floor.
    "tests/unit/test_the_console_stays_clean.py",  #   16.4s
    # Round 56, re-measured after `UX-355`..`UX-361` landed. Twelve
    # files had drifted over the medium floor, seven of them over the
    # large one, and together they were 213s of the small tier's 214s -
    # every other file in the default tier is under a second. The
    # mechanism is the one round 39 and round 47 both documented, and
    # the cause this time is named: `UX-359` made every page guard boot
    # a real Chromium against an exported page, which is precisely the
    # character of the three files above it. A browser boot per claim
    # is a large test; the tier is where that gets said.
    "tests/unit/test_a_control_acts_on_what_it_names.py",  #   30.0s
    "tests/unit/test_the_two_capabilities_are_offered.py",  #   27.9s
    "tests/unit/test_the_vocabulary_has_the_shape.py",  #   25.0s
    "tests/unit/test_the_provenance_names_its_rule.py",  #   22.7s
    "tests/unit/test_a_sentence_lives_on_its_door.py",  #   20.2s
    "tests/unit/test_the_shape_channel_is_built.py",  #   19.8s
    "tests/unit/test_the_tools_scale_with_the_table.py",  #   16.8s
    # `UX-367` moved this one across the floor by adding the size it
    # was missing: the volume budget now boots the seeded 1,202-element
    # run beside the two fixtures, which is a `gen-synthetic`, a
    # 1.16 MB export and a third browser page. 11.5s -> 22.3s, and the
    # cost is the whole point of the item - a budget that never met the
    # page is cheaper and worth nothing.
    #
    # `UX-526` added the second size the item is about - the seeded
    # 4,002-element run, a second `gen-synthetic` and a fourth browser
    # page - and the file triples: **22.3s -> 65.0s**, measured alone
    # in one process on this machine. The track that wrote it measured
    # 127s in a worktree under four parallel tracks; both are this
    # file, and the quiet number is the one the floors are made of.
    "tests/unit/test_the_page_has_a_volume_budget.py",  #   65.0s
    # `UX-455`. Listed medium at 13.5s when `UX-394` wrote it - a
    # three-snapshot store, served, four browser boots and one export.
    # Nothing since has been *about* it; it is the browser boots that
    # have grown under it. Re-measured alone in one process, three
    # runs: 18.30 / 18.33 / 18.28s, so it is past the 15.0s large floor
    # by three seconds rather than by a hair.
    "tests/unit/test_the_page_moves_between_runs.py",  #   18.3s
    # `UX-527`, and the round that tripped over it is this one. The
    # note this row carried in `MEDIUM` said "14.7s against a large
    # floor of 15.0 - one more browser clause moves this file"; the
    # item added the 4,002-element clauses that tell a picker offering
    # eight from one offering four thousand, and **54.1s** is where it
    # landed, measured alone in one process. The prediction was right
    # and the row is where it belongs.
    "tests/unit/test_the_query_asks_about_this_run.py",  #   54.1s
    # `UX-529`, large on landing and for one reason: the defect is
    # invisible below a thousand elements, so the population is the two
    # committed fixtures **and** the two seeded runs the volume budget
    # uses. Two `gen-synthetic` calls and four exports, the 4,002 one
    # 17s of them; no browser. Measured alone in one process, twice:
    # 44.74 / 40.87s.
    "tests/unit/test_the_exports_data_half_has_a_budget.py",  #   40.9s
    # `UX-1042`, `UX-1055`: one shared setup - two pages at two
    # viewports, every journey on one load each and J2 per chapter.
    # Measured alone in one process: 37.28 / 37.64 / 37.12s.
    "tests/unit/test_pointer_travel_is_a_budget.py",  #   37.3s
    # `UX-1076`: two 1,202-element opens passes, no browser; UX-1240's
    # reference reader as the uninterned arm. Alone in one process: 21.57 / 20.97s.
    "tests/unit/test_the_open_paths_are_interned.py",  #   21.0s
    # `UX-1178`, round 158's merged tree with its follow-up clause: eighteen
    # Chromium loads at 390/320/1440. Alone in one process: 23.84 / 24.01 / 23.96s;
    # round 160's merged tree (UX-1208): 51.65 / 51.61s, base 24.89s on the same machine;
    # its residue (27 rail cases, two notched climbs of 9,000 px): 171.11 / 171.19s.
    "tests/unit/test_the_narrow_page_keeps_its_place.py",  #  171.1s
    # `UX-1203`: a two-plane run built, then 16 Chromium loads. Alone in one process: 37.09 / 37.69s;
    # round 159's merged tree with its residue: 54.24 / 54.36s.
    "tests/unit/test_the_rail_tools_and_the_pager_read_as_one_set.py",  #   54.3s
    # `UX-1186`, `UX-1199`'s 1,202-element page; round 159's merged tree with its residue,
    # alone in one process: 27.20 / 26.86s.
    "tests/unit/test_a_population_key_is_declared.py",  #   27.0s
    # `UX-1179`, `UX-1196`; round 159's merged tree builds one more page, alone in one
    # process: 30.58 / 30.93s; round 160's merged tree: 38.85 / 38.21s, base 31.11s.
    "tests/unit/test_print_and_find_reach_the_content.py",  #   38.5s
    # Round 160's merged tree, alone in one process (base ec816233 on the same machine):
    # UX-1213: 23.17 / 23.32s (base 12.75s).
    "tests/unit/test_a_value_is_what_it_names.py",  #   23.2s
    # UX-1206: 16.28 / 16.56s (base 13.78s).
    "tests/unit/test_a_key_column_matches_exactly.py",  #   16.4s
    # UX-1214 follow-up: 24.75 / 24.77s (base 16.46s).
    "tests/unit/test_an_element_view_answers_whole.py",  #   24.8s
    # Round 161's merged tree, alone in one process (setup+call+teardown).
    # `UX-1226`.
    "tests/unit/test_a_card_label_is_its_column_title.py",  #   18.1s
    # `UX-1225`.
    "tests/unit/test_a_jump_to_a_binary_lands_on_it.py",  #   15.1s
    # `UX-1221`.
    "tests/unit/test_back_after_a_card_link_restores_the_card_offset.py",  #   28.5s
    # `UX-1219`.
    "tests/unit/test_back_after_collapse_all_reopens_what_it_folded.py",  #   24.7s
    # `UX-1222`.
    "tests/unit/test_focus_is_one_step_back.py",  #   15.9s
    # `UX-1220`.
    "tests/unit/test_the_narrow_rail_jump_box_keeps_the_place_read.py",  #   20.3s
    # Round 165, measured single-process on landing.
    "tests/unit/test_a_wait_quantity_has_one_name.py",  #   27.1s
    "tests/unit/test_the_builder_sweep_is_drawn.py",  #   33.3s
    "tests/unit/test_the_build_is_drawn_over_time.py",  #   20.0s
    "tests/unit/test_a_finding_is_a_row.py",  #   20.0s
    "tests/unit/test_an_element_card_is_a_row.py",  #   20.0s
    "tests/unit/test_the_ready_queue_asks_what_it_counts.py",  #   26.1s
    "tests/unit/test_the_page_checks_its_verdicts_agree.py",  #   23.1s
    # Round 169's merged tree, alone in one process: 16.92 / 16.97s.
    "tests/unit/test_forward_returns_to_the_offset_it_left.py",  #   17.0s
    # `UX-1513`, 61 cases at -n 1 on 4 loaded cores, pool 2, alone: 98.7 / 99.7s (verifier).
    "tests/unit/test_a_wrapped_tool_matches_the_bare_one.py",  #   99.7s
    # `UX-1522`: it alone stages clang 22 - 21.9s cold, as every CI runner is (warm 0.67s).
    "tests/unit/test_clang_22_has_no_jobserver_client_in_its_driver.py",  #   21.9s
    # `UX-1510`, then round 202's merged sites (`UX-1663`, `UX-1665`): alone, -n 0: 18.75 / 16.72 / 18.04s.
    "tests/unit/test_the_pool_never_holds_more_than_its_ceiling.py",  #   18.8s
    # `UX-1931`: whole captures of a fake bst under one to three signals, sums of setup+call+teardown at -n 4.
    "tests/unit/test_one_owner_takes_every_signal_of_a_capture.py",  # 41.3s
    "tests/unit/test_a_dead_stream_never_changes_an_interrupts_status.py",  # 48.2s
    "tests/unit/test_the_kill_step_leaves_no_process_of_the_build.py",  # 47.6s
    # `UX-2550`: 60-odd shipped programs under strace, each arms mode among them. Alone, -n 0: 181.03s.
    "tests/unit/test_a_shipped_program_keeps_to_its_own_directory.py",  #  181.0s
    # `UX-2500`, then `UX-2551`'s check before each of its cold arms. Alone, -n 0: 17.60s.
    "tests/unit/test_an_experiment_never_wipes_the_callers_cache.py",  #   17.6s
    # `UX-2440`: real renamed processes burn known CPU under the daemons' thread; one process, no `bst` cell. `UX-2752`: 75 cells, alone.
    "tests/unit/test_the_sandbox_daemons_cpu_is_named.py",  #   38.7s
    # `UX-3821`: CI's record at 81932fdbf.
    "tests/unit/test_a_refusal_says_what_to_do.py",  #   28.5s
    "tests/unit/test_a_rebuild_with_identical_inputs_is_answered.py",  #   23.3s
    "tests/unit/test_an_old_run_directory_is_not_this_builds.py",  #   18.3s
    "tests/unit/test_a_split_moves_only_the_consumers_that_read_the_interface.py",  #   18.2s
    "tests/unit/test_a_dtlto_backend_holds_one_token.py",  #   18.0s
    "tests/unit/test_a_dead_cache_server_is_named_before_the_build.py",  #   17.6s
    "tests/unit/test_a_process_wall_splits_into_run_queue_and_blocked.py",  #   15.0s
    # `UX-4627`: 22.6s.
    "tests/unit/test_the_page_answers_what_to_fix_and_change.py",  # 22.6s
    # `UX-4630`: 18.8s.
    "tests/unit/test_a_fix_says_why_it_is_slow.py",  # 18.8s
    # `UX-4633`: 34.5s.
    "tests/unit/test_findings_stand_with_their_question.py",  # 34.5s
    # `UX-4640`: files of 15 s and more that joined the small tier by default. Seconds are CI's own record.
    "tests/unit/test_the_report_fits_a_budget_per_process.py",  # 100.1s
    "tests/unit/test_the_slots_an_element_held_are_named.py",  # 87.5s
    "tests/unit/test_a_line_of_a_wrapper_waits_a_second_at_most.py",  # 83.7s
    "tests/unit/test_a_ctrl_c_that_was_lost_is_told_again.py",  # 73.1s
    "tests/unit/test_a_folder_holds_one_builds_files.py",  # 48.4s
    "tests/unit/test_the_shell_bga_ships_is_linted.py",  # 34.7s
    "tests/unit/test_a_makeflags_word_never_widens_an_ungated_make.py",  # 33.9s
    "tests/unit/test_a_line_of_the_client_waits_a_second_at_most.py",  # 33.4s
    "tests/unit/test_a_relayed_makes_flags_keep_every_byte.py",  # 25.4s
)

MEDIUM = (
    # `UX-4664`: real `bga whatif` runs over a toy build. Alone, -n 0: 5.7s.
    "tests/unit/test_a_trial_is_bgas_own_answer.py",  # 5.7s
    # `UX-4651`: one fixture's export, packed and not, opened in a browser. Alone, -n 0: 2.7s.
    "tests/unit/test_a_page_hands_over_what_it_holds.py",  # 2.7s
    # `UX-4665`: seven pages of one toy build. Alone, -n 0: 5.5s.
    "tests/unit/test_a_recipe_has_a_page_of_its_own.py",  # 5.5s
    # `UX-4670`: one small build, exported and opened. Alone, -n 0: 1.2s.
    "tests/unit/test_a_fix_saves_one_figure_on_the_page.py",  # 1.2s
    # `UX-3416`: stores of copied runs and real `bga compare` runs over them. Alone, -n 0: 2.2s.
    "tests/unit/test_the_compare_step_says_how_it_judges.py",  # 2.2s
    "tests/unit/test_a_blast_is_what_the_cache_keys_say.py",  # 2.7s
    # `UX-4663`: three pages over a store of copied runs, and one replay of a git log. Alone, -n 0: 3.4s.
    "tests/unit/test_the_year_loads_after_the_page.py",  # 3.4s
    # `UX-3415`: real `bga compare` runs over written run directories. Alone, -n 0: 5.3s.
    "tests/unit/test_a_verdict_is_beyond_its_control_groups_noise.py",  # 5.3s
    # `UX-2757`: past the large floor on CI's record, under it alone, -n 0.
    "tests/unit/test_every_payload_sequence_is_declared.py",  # 11.0s
    "tests/unit/test_the_baseline_only_shrinks.py",  # 13.5s
    "tests/unit/test_a_wrapped_ninja_runs_where_bare_ninja_runs_at_the_exec_limit.py",  # 13.4s
    "tests/unit/test_a_docs_only_diff_runs_its_guards.py",  # 13.7s
    # `UX-2759`: four stalled tries of a stand-in apt-get, 1 s each. Alone, -n 0: 4.0s.
    "tests/unit/test_a_ci_job_ends_by_a_limit_of_its_own.py",  # 4.0s
    # `UX-3005`..`UX-3007`: real renamed processes, and 2,400 seeds of a process table. Alone, -n 0: 12.6s.
    "tests/unit/test_a_daemons_bound_follows_who_reaped_whom.py",  # 12.6s
    # `UX-2854` and `UX-2848`: one browser boot each. Alone, -n 0: 1.7s and 1.1s.
    "tests/unit/test_a_page_names_the_run_where_its_reader_is.py",  # 1.7s
    "tests/unit/test_the_hero_leads_with_the_largest_saving.py",  # 1.1s
    # `UX-3003`: four hook builds, then programs whose threads open files at once. Alone, -n 0: 7.96s.
    "tests/unit/test_threads_that_open_at_once_lose_no_path.py",  #    8.0s
    # `UX-3002`: the hook compiled twice, then short programs under a size limit. Alone, -n 0: 1.85s.
    "tests/unit/test_a_size_limit_on_the_log_ends_no_step.py",  #    1.9s
    # `UX-2680`: the hook compiled once, then a few `cat`s per cell. Alone, -n 0: 1.26s.
    "tests/unit/test_a_refused_block_is_said_and_marks_nothing.py",  #    1.3s
    # `UX-2753`: one nested pytest run of two tests. Alone, -n 0: 2.27s.
    "tests/unit/test_one_tests_no_progress_silences_no_other.py",  # 2.3s
    # `UX-1953`: three nested pytest runs, one with `-n 2`. Alone, -n 0: 8.43s.
    "tests/unit/test_a_refused_namespace_skip_is_a_census_complaint.py",  # 8.4s
    # `UX-2551`: three noexec tmpfs mounts, three arms scripts stopped at the check. Alone, -n 0: 4.48s.
    "tests/unit/test_a_host_that_cannot_run_it_is_told_before_the_run.py",  # 4.5s
    # `UX-1788`: 5 hook builds and 29 cases, 20 runs of two inside one. 13.25 / 13.09s single-process.
    "tests/unit/test_a_copied_window_is_taken_once_and_shared_for_free.py",  # 13.2s
    # `UX-1788`: the seeded walk, 2 hook builds of 20 seeds each. 4.58 / 4.57s single-process.
    "tests/unit/test_every_open_lands_in_the_window_its_memory_installed.py",  # 4.6s
    # `UX-1788` (brk380f): 4 hook builds, a 1 s drained pipe in 6 cases. 9.57 / 9.6s single-process.
    "tests/unit/test_a_sharer_writes_its_owners_window_only_on_proof_it_left.py",  # 9.6s
    # `UX-1450`: 18 signalled wrappers, 14 on a 1 s fake tool. 11.98 / 11.88 / 11.85s single-process.
    "tests/unit/test_a_signalled_wrapper_returns_its_tokens_once.py",  # 11.9s
    # `UX-1456`: 7 real `make -j` builds of 0.3 s fake linkers. 5.62 / 5.76 / 5.53s single-process.
    "tests/unit/test_gnu_make_and_the_wrappers_share_one_ceiling.py",  # 5.6s
    # `UX-1451`: 8 real pid namespaces holding a wrapper. 2.28 / 1.23s single-process.
    "tests/unit/test_a_namespaced_holder_is_judged_in_its_own_namespace.py",  # 1.8s
    # `UX-1523`: 3 real pid-namespace runs of the leak example, 4 s of live holder each. 13.77 / 14.21s single-process.
    "tests/unit/test_the_leak_example_refunds_only_the_dead_holder.py",  # 14.0s
    # `UX-1512`: 171 ptrace walks of the static token helper. 10.16 / 9.63s single-process, `--durations=0`.
    "tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py",  # 9.9s
    # `UX-1512`: 118 real-helper tears, two-writer walks and strace'd shells. 7.18s single-process.
    "tests/unit/test_a_torn_ledger_row_swallows_no_other_row.py",  # 7.2s
    # `UX-1535`: two pools torn down under two interrupts, 5 s joins. 2.54s single-process.
    "tests/unit/test_a_second_interrupt_during_teardown_leaks_no_worker_or_fd.py",  # 2.5s
    # `UX-1701`: a SIGINT at every check point of `pool.stop`. Alone, -n 0: 7.21 / 5.02s (track: 9-20s; 70s under load).
    "tests/unit/test_an_interrupt_at_any_check_point_in_pool_stop_still_ends_it.py",  # 7.2s
    # `UX-1649`, `UX-1700`: a signal at every check point of the teardown's mask and handlers. Alone: 2.34 / 2.46s wall.
    "tests/unit/test_an_interrupt_at_any_check_point_leaves_the_teardowns_mask_and_handlers.py",  # 2.5s
    # `UX-1536`: real dash and bash wrappers with a held count, one static scan. 6.31s single-process.
    "tests/unit/test_a_shell_written_row_carries_no_tokens.py",  # 6.3s
    # `UX-1374`: one clang wheel build. 6.37s single-process.
    "tests/unit/test_the_hook_compiles_with_any_available_compiler.py",  # 6.4s
    # `UX-1373`: two wheel builds, network for the build backend. 15.13 / 14.69 / 14.07s single-process.
    "tests/unit/test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py",  # 14.6s
    "tests/unit/test_a_broken_pipe_is_not_an_error.py",  # 1.6s
    # `UX-665`, tiered on landing: one Chromium, three boots (golden,
    # macro_micro, the built shared-resource fixture). 1.77/1.78/1.82s
    # single-process.
    "tests/unit/test_a_new_control_class_lands_declared.py",  # 1.8s
    "tests/unit/test_a_pasted_guide_block_is_fresh_or_dated.py",  # 3.6s
    "tests/unit/test_the_documented_bga_lines_parse.py",  # 2.0s
    # `UX-545`, tiered on landing. A real two-plane render with the
    # ceiling monkeypatched under both rungs, then the exported page
    # booted - so `bga view` and node, twice over. Measured here on a
    # quiet 4-core box, single process: 2.65 / 2.51s, and the track
    # that wrote it read 2.51s.
    "tests/unit/test_a_refused_timeline_says_it_was_refused.py",  #    2.5s
    # `UX-669`, tiered on landing. One Chromium, two boots (golden,
    # macro_micro) read in one measure call each, plus three source
    # clauses that need no browser. Three single-process runs:
    # 1.41 / 1.35 / 1.35s.
    "tests/unit/test_a_runbook_is_not_a_table.py",  #    1.4s
    # `UX-1240`: two subprocess opens passes at 1,202 x 40 x 50, and two fuzzes.
    # Measured alone in one process: 6.74 / 6.20s.
    "tests/unit/test_the_opens_pass_holds_paths_as_ids.py",  #    6.7s
    # `UX-1242`: two tracemalloc subprocesses at 20,000 records, and two fuzzes.
    # Measured alone in one process, `--durations=0`: 3.68s.
    "tests/unit/test_the_records_are_packed.py",  #    3.7s
    # `UX-1349`: a pytest-xdist subprocess, and two real exports per shape.
    # Measured alone in one process, `--durations=0`: 5.84s and 9.55s.
    "tests/unit/test_the_page_cache_does_not_outlive_an_xdist_session.py",  #    5.8s
    "tests/unit/test_a_page_is_built_once_per_session.py",  #    9.6s
    # `UX-667`, tiered on landing. One Chromium, one module-scoped
    # page - the rail's landing state, a 68-mark walk and the CSS
    # sweep all read from it. Measured single-process, `--durations=0`:
    # 10.5s.
    "tests/unit/test_the_rail_is_a_source_list.py",  #   10.5s
    # `UX-455`, tiered on landing, and it earned the tier the way the
    # item is about: two clauses run the confirmation for real, which
    # is a pytest subprocess each. Three single-process runs:
    # 1.22 / 1.25 / 1.24s.
    "tests/unit/test_the_browser_waits_for_a_condition.py",  #    2.6s
    # `UX-528`, tiered on landing. A store of N golden runs, served,
    # and the window read at three populations - so a browser, and
    # `bga view` in front of it. **13.4s** alone in one process, which
    # is 1.6s under the large floor; the track that wrote it measured
    # 18s under this round's parallel load and called it large. Medium
    # is what the quiet machine says, and the margin is small enough
    # that the next clause moves it.
    "tests/unit/test_the_store_section_takes_a_window.py",  #   13.4s
    # `UX-520`, tiered on landing. Nineteen clauses, each packing and
    # unpacking a real gzipped tar of a small capture, two driving the
    # CLI end to end. Three single-process runs: 1.84 / 2.97 / 2.27s.
    "tests/unit/test_a_run_bundle_you_can_carry.py",  #    2.3s
    # `UX-535`, tiered on landing. Eleven clauses, one of them a
    # subprocess `analyze` over the golden fixture. 4.27s measured.
    # `UX-539` follow-up. An AST walk of every file in `bga/` and
    # `tools/` - 3.50 / 3.66 / 3.83s measured alone in one process.
    "tests/unit/test_the_package_runs_on_the_python_it_claims.py",  #  3.7s
    "tests/unit/test_one_fact_is_published_once.py",  #    4.3s
    "tests/unit/test_a_candidate_is_confirmed_alone.py",  # 1.2s
    # `UX-460`, tiered on landing. It runs `analyze` in-process over
    # every committed capture in the tree - seven of them now - which
    # is the census itself and not overhead. Three single-process runs:
    # 1.09 / 1.22 / 1.14s, over the 1.0s medium floor on every one.
    "tests/unit/test_every_finding_reaches_a_fixture.py",  # 1.2s
    # `UX-455`. Was in the default tier and never listed. Re-measured
    # alone in one process, three runs: 1.35 / 1.34 / 1.37s, over the
    # 1.0s medium floor on every one. It renders every documented
    # command and parses each back, which is a subprocess per command
    # rather than anything a browser does.
    "tests/unit/test_a_command_renders_as_a_command.py",  # 1.4s
    # `UX-443`, tiered on landing. Two real servers on a socket and
    # two full trace renders over a committed capture. 2.8s.
    "tests/unit/test_the_served_handoff_counts_its_edges.py",  # 2.8s
    "tests/unit/test_the_served_scratch_is_not_leaked.py",  # 1.6s
    # `UX-449`, tiered on landing. It parses every test source in the
    # suite - 195 skip call sites over ~380 files - which is why it is
    # seconds rather than milliseconds despite running no build and
    # opening no browser. 3.2s.
    "tests/unit/test_every_skip_reason_is_declared.py",  # 3.2s
    # `UX-436`, tiered on landing. One `gen-synthetic` run, two
    # exports and one browser reading the computed appearance of every
    # button on both - 1,591 of them on the scale page, which is where
    # the fourth grade appears at all. 6.7s.
    "tests/unit/test_every_control_has_a_resting_appearance.py",  #  6.7s
    "tests/unit/test_the_json_toggle_carries_the_key.py",  #  2.0s
    "tests/unit/test_the_readers_are_drawn_once.py",  #  2.3s
    "tests/unit/test_a_distribution_twin_draws_every_mark.py",  #  3.5s
    "tests/unit/test_the_header_keeps_its_budget.py",  #  2.9s
    "tests/unit/test_the_header_holds_the_page_s_tools.py",  #  5.5s
    "tests/unit/test_the_layout_yields_to_what_it_holds.py",  #  9.4s
    "tests/unit/test_the_page_says_it_in_the_readers_words.py",  #  8.4s
    "tests/unit/test_the_page_names_who_held_a_job_slot.py",  #  2.3s
    "tests/unit/test_size_decides_what_is_shown_first.py",  #  4.2s
    "tests/unit/test_a_reader_never_sees_the_register.py",  #  3.6s
    "tests/unit/test_the_max_jobs_advice_is_one_level.py",  #  1.3s
    "tests/unit/test_a_fold_label_reads_as_its_cell.py",  #  3s
    "tests/unit/test_a_controls_words_fit_and_stand_apart.py",  #  2s
    "tests/unit/test_the_serial_chains_are_ranked.py",  #  5.4s
    # `UX-433`, tiered on landing. One `gen-synthetic` run and one
    # render of a 1,202-element two-plane snapshot, then the pivot
    # queries against a SQLite table. 1.6s.
    "tests/unit/test_the_build_pivots_by_program.py",  #  1.6s
    # `UX-430`, tiered on landing. Two `gen-synthetic` runs and six
    # renders of a 1,202-element two-plane snapshot - the size the
    # track bound is measured at, which is the whole point of the
    # file. 4.6s.
    #
    # Re-measured by `UX-530`, which added a clause here: **10.97s**,
    # of which 0.57s is that clause. The recorded 4.6s was 5.8s stale
    # before this round touched it - the renders grew under it, which
    # is `UX-455`'s shape. Still MEDIUM, and now by a measurement.
    "tests/unit/test_the_handoff_counts_what_perfetto_spends.py",  # 11.0s
    # `UX-370`, tiered on landing. One boot of `macro_micro` - the only
    # committed fixture with a Plane 2 report beside its run - plus
    # four payload clauses that need no browser at all. 2.2s.
    "tests/unit/test_plane_two_says_what_it_ran.py",  #    2.2s
    # `UX-366`, tiered on landing. One boot of the seeded 1,202-element
    # run, every population driven twice - at rest and on "All rows" -
    # in a single measure call. 8.2s, most of it the generate and the
    # export.
    "tests/unit/test_all_rows_means_all_rows.py",  #    8.2s
    # `UX-368`, tiered on landing. Four browser clauses over the three
    # committed captures - `with_timeline` for the page that has a
    # handoff, the other two for the dead-control rule. 7.6s.
    "tests/unit/test_a_finding_reaches_the_timeline.py",  #    7.6s
    # `UX-364`, tiered on landing rather than after CI noticed - which
    # it did, at 96% of `timeout 33 make test-small`. Four page exports
    # and eleven clauses over a real Chromium; measured at 10.3s, which
    # is `UX-359`'s rule costing what it costs. The file that measures
    # the page a user gets is a medium test by construction, and this
    # list is where that gets said rather than rediscovered.
    "tests/unit/test_the_lead_names_the_planes_it_has.py",  #   10.3s
    # `UX-372` and `UX-373`, tiered **after** CI noticed - which is the
    # part worth recording. Both landed in the default tier and neither
    # was measured on landing, and the two of them put the small tier
    # at 13.3s parallel and 32.0s single-process against budgets of 33s
    # and 27s. `test (3.9)` and `test (3.10)` hit `timeout 33` at 95%;
    # 3.11 and 3.12 got under it on faster runners, so the tier was
    # already over on the two-core ones before anything reported.
    #
    # `UX-364`'s note four lines up says the same thing about the same
    # mistake one round earlier. Two rounds running, so it is the
    # default that is the trap rather than either author: a file that
    # boots a page belongs here by construction, and the cost of
    # forgetting is a red CI on somebody else's clock.
    "tests/unit/test_the_page_has_a_reader.py",  #    6.3s
    "tests/unit/test_one_page_behind_the_button.py",  #    4.4s
    # `UX-374`, tiered on landing - which is what the note above says
    # to do. Two exports booted in a real Chromium plus seven node
    # clauses on `format.js`; 4.2s.
    "tests/unit/test_the_page_keeps_the_names_it_was_given.py",  #    4.2s
    # `UX-642`, tiered on landing for the reason two lines up: two
    # exports of `macro_micro` booted in a real Chromium, plus nine
    # node clauses on the shim. Three single-process runs: 2.15 / 1.84
    # / 1.46s.
    "tests/unit/test_a_fold_stays_open_in_the_link.py",  #    2.2s
    # Round 56, the other five of the twelve (see the LARGE block
    # above): over the medium floor, under the large one.
    "tests/unit/test_the_guards_measure_the_page.py",  #   11.5s
    "tests/unit/test_the_merge_carries_every_field.py",  #    8.7s
    "tests/unit/test_the_label_is_for_the_reader.py",  #    6.4s
    # Re-measured 2026-08-25 (round 39). Twenty-four files had drifted
    # over the medium floor while staying in the default tier: the
    # budget is an aggregate, so each one was invisible on its own and
    # together they were 114s of the small tier's 130s. Every line below
    # carries what it measured at.
    # UX-296's big-run fixture: a million process records written to
    # disk, and four subprocess startups measured against it.
    # Round 48, measured on landing rather than after the drift: both
    # of these are subprocess-heavy by construction, and `UX-336`'s
    # lesson is that a file joins `small` by *default* - so the tier is
    # chosen when the file is written, not when the budget notices.
    # The small tier went 23.6s -> 46.2s with these two in it.
    "tests/unit/test_one_bad_row_costs_one_section.py",  #   11.3s
    "tests/unit/test_every_emitted_contract_is_answerable.py",  #    9.0s
    "tests/unit/test_the_view_parses_nothing.py",  #    7.6s
    # Round 50, tiered on landing for the same reason: four `bga analyze`
    # subprocesses, three of them `--format json --explain`.
    "tests/unit/test_the_readme_block_is_the_real_output.py",  #    1.2s
    # `UX-330`'s walk: a seed planted once, then ten `bga` subprocesses
    # run against it - the whole point is that it is not in-process.
    "tests/unit/test_the_stranger_has_a_seed.py",  #    5.6s
    # UX-298's emitter: a 40,000-process trace written twice, once for
    # the ceiling and once for the bytes-before-close clause.
    "tests/unit/test_the_timeline_speaks_perfetto.py",  #    6.0s
    "tests/unit/test_one_table_many_views.py",  #    8.1s
    # `UX-414` gave it a second fixture: three of its clauses boot the
    # two-plane export as well as the single-plane one, which is where
    # `restructuring` and `binary_cost` exist at all. That took it to
    # 15.9s - over the large floor - and `UX-418`'s new step is what
    # said so. One export and one boot per fixture now, cached.
    "tests/unit/test_the_report_has_chapters.py",  #    4.9s
    "tests/unit/test_a_table_cell_obeys_the_value_rule.py",  #    3.2s
    # `UX-641`: two `bga analyze` subprocesses and four node ones.
    "tests/unit/test_a_level_names_who_is_in_it.py",  #    2.4s
    # `UX-674`, tiered on landing: one Chromium, two page boots
    # (golden and macro_micro) over eight clauses. 2.35s measured
    # single-process with `--durations=0`.
    "tests/unit/test_the_type_scale_is_four_steps.py",  #    2.4s
    "tests/unit/test_a_control_says_what_it_does.py",  #    2.7s
    "tests/unit/test_every_table_has_its_own_state_key.py",  #    1.5s
    "tests/unit/test_findings_carry_their_evidence.py",  #    1.5s
    # `UX-343`: five node subprocesses, one per census. Tiered on
    # landing rather than after the drift - `UX-336`'s rule.
    "tests/unit/test_every_number_says_what_it_is.py",  #    1.3s
    "tests/unit/test_the_structural_block_is_reachable.py",  #    1.5s
    "tests/unit/test_dev_run_script.py",  #    1.4s
    "tests/unit/test_focused_graphs_not_a_dag_viewer.py",  #    1.4s
    "tests/unit/test_a_value_shows_what_it_is.py",  #    1.4s
    "tests/unit/test_element_kind_heuristics.py",  #    1.4s
    "tests/unit/test_logging_and_exceptions.py",  #    1.3s
    "tests/unit/test_capture_diagnostics.py",  #    1.3s
    "tests/unit/test_correlate.py",  #    1.2s
    "tests/unit/test_focus_and_the_working_set.py",  #    1.2s
    "tests/unit/test_the_tiers_are_a_partition.py",  #    1.2s
    "tests/unit/test_a_comparison_class_is_the_host_and_the_build_type.py",  # 1.1s
    "tests/unit/test_ci_comment.py",  #    1.1s
    "tests/unit/test_open_window_flush.py",  #    1.1s
    "tests/unit/test_focus_is_an_investigation.py",  #    1.1s
    "tests/test_golden.py",  #    1.1s
    "tests/unit/test_why_is_this_ranked_first.py",  #    1.0s
    "tests/unit/test_the_jump_box_offers_what_it_knows.py",  #    1.0s
    "tests/unit/test_the_capacity_answer_is_published.py",  #    1.3s
    "tests/unit/test_comparison_refuses_on_contract_movement.py",  #    2.1s
    "tests/unit/test_report_stays_readable_at_scale.py",  #   12.8s
    "tests/unit/test_marginal_efficiency_gate.py",  #   11.3s
    "tests/unit/test_build_root_override_join.py",  #    9.9s
    "tests/unit/test_dual_plane_capture.py",  #    9.8s
    "tests/unit/test_six_seams_round_21_found.py",  #    7.7s
    "tests/unit/test_stream_merge.py",  #    7.6s
    "tests/unit/test_the_viewer_renders_the_schema.py",  #    6.6s
    "tests/unit/test_the_perfetto_handoff.py",  #    6.4s
    "tests/unit/test_docs_links_and_commands.py",  #    6.2s
    "tests/unit/test_output_schemas.py",  #    5.7s
    "tests/unit/test_the_handoff_says_whether_perfetto_fetched.py",  #    5.4s
    "tests/unit/test_grace_window_drains.py",  #    5.3s
    "tests/unit/test_bst_extract_run.py",  #    5.0s
    "tests/unit/test_blast_ranking_discriminates.py",  #    4.8s
    "tests/unit/test_cli_subcommands.py",  #    4.6s
    "tests/unit/test_bst_extract_run_strict.py",  #    4.5s
    "tests/unit/test_why_bga_believes_what_it_believes.py",  #    4.3s
    "tests/unit/test_publish_the_join.py",  #    4.1s
    "tests/unit/test_a_report_you_can_navigate.py",  #    3.8s
    "tests/unit/test_native_build_tracer.py",  #    3.6s
    "tests/unit/test_diagnostics_performance.py",  #    3.2s
    "tests/unit/test_the_minutes_inside_analyze.py",  #    2.8s
    "tests/unit/test_bst_run_context.py",  #    2.7s
    "tests/unit/test_compare_mismatch_refusal.py",  #    2.6s
    "tests/unit/test_the_views_that_draw.py",  #    2.5s
    "tests/unit/test_compare.py",  #    2.2s
    "tests/unit/test_shared_source_blast.py",  #    2.2s
    "tests/unit/test_the_report_you_can_attach.py",  #    2.2s
    "tests/unit/test_the_order_the_page_has.py",  #    2.1s
    "tests/unit/test_the_numbers_have_a_sentence.py",  #    2.1s
    "tests/unit/test_copy_a_finding.py",  #    1.8s
    "tests/test_cli.py",  #    1.8s
    "tests/unit/test_granularity.py",  #    1.8s
    "tests/unit/test_efficiency_gate_exit_codes.py",  #    1.7s
    "tests/unit/test_determinism.py",  #    1.7s
    "tests/unit/test_bst_show_to_graph.py",  #    1.7s
    "tests/unit/test_what_if_you_could_choose_the_fixes.py",  #    1.7s
    "tests/unit/test_efficiency_gate_signal.py",  #    1.7s
    "tests/unit/test_a_clone_without_the_archive.py",  #    1.6s
    "tests/unit/test_bst_checkout_cost.py",  #    1.6s
    "tests/unit/test_host_manifest_and_cross_host.py",  #    1.6s
    "tests/unit/test_one_timeline_both_planes.py",  #    1.5s
    "tests/unit/test_a_link_that_shows_what_i_was_looking_at.py",  #    1.5s
    "tests/unit/test_progress_never_touches_the_pipe.py",  #    1.4s
    "tests/unit/test_cli_exit_codes.py",  #    1.4s
    "tests/unit/test_one_click_from_investigation.py",  #    1.4s
    "tests/unit/test_a_capture_that_slept.py",  #    1.3s
    "tests/unit/test_tables_you_can_interrogate.py",  #    1.3s
    "tests/unit/test_the_page_that_answers_why.py",  #    1.3s
    "tests/unit/test_graph_performance.py",  #    1.2s
    "tests/unit/test_the_first_screen_is_a_decision.py",  #    1.2s
    "tests/unit/test_the_first_screen_fits_any_build.py",  #  5.3s
    "tests/unit/test_every_element_is_one_object.py",  #    1.2s
    "tests/unit/test_the_next_step_is_a_command.py",  #    1.1s
    "tests/unit/test_blast_query_and_kinds.py",  #    1.1s
    # UX-336, re-measured 2026-08-27 on the small tier alone. Thirteen
    # more files had crossed the medium floor since round 39 and were
    # invisible for the same reason: each is small, the budget is an
    # aggregate. Together they were 46.2s of the small tier's 81.7s.
    "tests/unit/test_emphasis_is_a_budget.py",  #   12.4s
    "tests/unit/test_the_documented_invocations_parse.py",  #    5.6s
    "tests/unit/test_the_fold_says_how_deep_it_goes.py",  #    4.4s
    "tests/unit/test_the_shape_before_the_rows.py",  #    3.6s
    # `UX-908`: 3.1s was recorded at 25 tests; three commits on
    # 2026-09-15 took the file to 36 and its first two browser cases.
    "tests/unit/test_a_drawing_is_graded.py",  #    8.7s
    "tests/unit/test_the_mapping_is_law.py",  #    2.2s
    "tests/unit/test_the_page_conforms_to_its_sections.py",  #    2.1s
    "tests/unit/test_a_guard_reads_only_what_a_clone_has.py",  #    6.2s
    # `UX-466`: draws a real timeline per committed capture with
    # `bga timeline` in a subprocess, seven of them.
    "tests/unit/test_the_trace_census_reads_both_ends.py",  #    4.9s
    # `UX-465`: two real `bst build` runs where bst is installed,
    # and the spec/YAML half everywhere.
    "tests/unit/test_a_generated_project_builds.py",  #    6.5s
    # `UX-1205`: one subprocess runs the written project's fake binaries.
    "tests/unit/test_a_captured_workload_matches_its_plan.py",  #    1.2s
    "tests/unit/test_the_printed_sentences_are_contracts.py",  #    1.6s
    "tests/unit/test_a_capture_that_cannot_start.py",  #    1.5s
    "tests/unit/test_the_handoff_does_not_carry_the_trace.py",  #    1.3s
    "tests/unit/test_buttons_that_know_why.py",  #    1.0s
    # `UX-399`, tiered on landing. Two browser boots over
    # `macro_micro` - one for the rail's scrollspy, one for the
    # layout-cost pair with the optimisation forced off and on in
    # the same page - plus five source clauses that need neither.
    "tests/unit/test_the_browser_is_the_library.py",  #    4.8s
    # `UX-392`: exports the 1,202-element synthetic run and boots a
    # browser twice. Measured 7.7s total.
    "tests/unit/test_a_filter_is_a_property_of_a_table.py",  #    7.7s
    # `UX-393`: three browser boots on `macro_micro` - the walk, the
    # scroll and the keyboard. 8.6s.
    "tests/unit/test_the_rail_takes_a_step.py",  #    8.6s
    # `UX-397`: two browser boots - the export scrolled to its end and
    # a served two-plane snapshot where the button is drawn. 4.6s.
    "tests/unit/test_the_handoff_rides_the_rail.py",  #    4.6s
    # `UX-400`: one `analyze` subprocess and one node sweep that renders
    # ten populations at three sizes each - the subprocess is all of it.
    "tests/unit/test_every_population_at_zero_one_and_many.py",  #    1.3s
    # `UX-401`: one export, one page boot and one `analyze` subprocess -
    # the census reads the keys off the payload and the destinations off
    # the booted document.
    "tests/unit/test_no_key_is_terminal_only_in_silence.py",  #    4.9s
    # `UX-403`'s census found these four booting a real browser from the
    # *small* tier - the escape `test_the_tiers_are_a_partition.py` is
    # for and could not see, because its clauses read the lists against
    # each other and nothing read the lists against the suite.
    "tests/unit/test_a_shapeable_population_is_drawn.py",  #    2.2s
    "tests/unit/test_a_task_uid_is_not_a_label.py",  #    1.7s
    "tests/unit/test_one_bucket_one_row.py",  #    1.9s
    "tests/unit/test_the_synthesis_reaches_the_page.py",  #    2.6s
    # `UX-432`, tiered after CI caught it rather than on landing - the
    # note twelve lines up says a file like this belongs here by
    # construction and this round forgot anyway. Seven clauses, each
    # spawning `dev_perfetto_queries.py`, which itself spawns `node` to
    # read the question library: the subprocesses are all of it, and no
    # browser is involved. 4.6s here, 6.1s on CI.
    "tests/unit/test_the_questions_are_asked_of_a_real_trace.py",  #    4.6s
    # `UX-612`, tiered on landing. Seventeen clauses; the four that
    # publish or refuse a queue wait each drive the capture path end to
    # end. Single-process, twice: 2.13s on a quiet box, 1.91s here
    # under two parallel tracks - over the 1.0s floor on both.
    "tests/unit/test_the_start_clock_says_where_it_came_from.py",  #    2.1s
    # `UX-632`, tiered on landing. One clause runs the selector over
    # all 85 mapped modules to derive the spread the documents quote -
    # 85 selections over 463 test files, `lru_cache`d to once per
    # session (38.7s without it). Single-process here: 4.51s in that
    # one call, 4.58s for the file.
    "tests/unit/test_the_cost_row_is_derived_from_the_selector.py",  #    4.6s
    # `UX-640`, tiered on landing. One browser boot, two exported
    # pages - the rail's labels read against their headings on both
    # committed fixtures. Single-process and alone: 1.26s, all of it
    # the setup that exports and loads.
    # `UX-648` added a second boot for the palette's half of the same
    # claim: 2.20 / 2.20s, still the setup and not the clauses.
    "tests/unit/test_the_rail_says_what_the_heading_says.py",  #    2.2s
    # `UX-643`, tiered on landing for the reason the note above the
    # reader file gives. One browser boot, two exported pages, the
    # picker driven through every role it offers. Three single-process
    # runs alone: 2.32 / 2.21 / 2.15s.
    "tests/unit/test_a_reader_role_demotes.py",  #    2.2s
    # `UX-638`/`UX-639`, tiered on landing. One served run and one
    # browser boot each over `macro_micro`: the scroll offset and the
    # rail's hit test are geometry, so the shim cannot hold either.
    # Single-process, alone: 2.78s and 3.24s.
    "tests/unit/test_focus_keeps_the_reading_position.py",  #    2.8s
    "tests/unit/test_the_rail_says_it_is_not_the_way_out.py",  #    3.2s
    # `UX-647`, tiered on landing. Two served runs and a browser boot -
    # a rail click's anchor navigation is the browser's own default
    # action and no shim has one - plus three node clauses.
    # Single-process and alone: 4.51 / 4.45s.
    "tests/unit/test_a_rail_click_reaches_the_writer.py",  #    4.5s
    # `UX-646`, tiered on landing, the same shape: a `<summary>`'s
    # activation is a default action too, and the fold it opens has to
    # be read out of a real page. 3.55 / 3.79s.
    "tests/unit/test_the_fragment_keeps_up_with_the_fold.py",  #    3.8s
    # `UX-692`, tiered on landing. 50 generated shapes through the full
    # `analyze()` pipeline plus 9 re-runs at n=3 for determinism - no
    # browser, no subprocess, but 59 real analyses. Three
    # single-process runs alone: 4.93 / 5.17 / 5.12s.
    "tests/unit/test_the_invariants_hold_for_any_shape.py",  #    5.2s
    # `UX-773`, tiered on landing. `test_the_tiers_are_a_partition.py`
    # decides this one by construction, not duration: a file matching
    # `BOOTS_A_BROWSER` may not sit in the small tier whatever it
    # measures. Round 108 moved it out on the duration rule and
    # reddened that guard - the two rules disagree here and the class
    # one is the explicit one (UX-783).
    "tests/unit/test_a_killed_browser_does_not_outlive_the_worker.py",  #  0.6s
    # The UI batch, tiered on the merged tree: six browser guards, three
    # single-process runs alone each (setup+call+teardown).
    # `UX-1032`: 14.63 / 14.67 / 15.49s - one step control from large.
    "tests/unit/test_every_step_past_a_bound_is_bounded.py",  # 14.7s
    # `UX-1016`: 7.62 / 8.99 / 8.29s.
    "tests/unit/test_a_keyboard_journey_reaches_every_chapter.py",  #  8.3s
    # `UX-1018`: 1.89 / 1.67 / 1.76s.
    "tests/unit/test_the_heading_outline_has_three_levels.py",  #  1.8s
    # `UX-1022`: 1.41 / 1.47 / 1.33s.
    "tests/unit/test_controls_meet_the_target_size.py",  #  1.4s
    # `UX-1015`: 1.30 / 1.28 / 1.50s.
    "tests/unit/test_find_in_page_reaches_folded_chapters.py",  #  1.3s
    # `UX-1035`: 1.01 / 1.01 / 1.05s.
    "tests/unit/test_fonts_compute_to_two_stacks.py",  #  1.0s
    # Round 143, tiered on the merged tree: three single-process runs
    # alone each (setup+call+teardown).
    # `UX-1043`: 5.69 / 5.82 / 5.82s.
    "tests/unit/test_a_sections_controls_sit_together.py",  #  5.8s
    # `UX-1048`: 3.48 / 3.60 / 3.79s.
    "tests/unit/test_the_accent_does_only_its_listed_jobs.py",  #  3.6s
    # `UX-1052`: 1.54 / 1.53 / 1.62s.
    "tests/unit/test_the_viewer_js_ships_compressed.py",  #  1.5s
    # `UX-1044`: 2.91 / 2.80 / 2.85s.
    "tests/unit/test_a_chapter_fold_has_one_place_and_one_label.py",  #  2.9s
    # r149 sweep C: BOOTS_A_BROWSER, tightened, reads these five as
    # browser guards - medium by construction. `--durations=0`, one process.
    # 0.98 / 0.86s: under the floor, listed for the browser it boots.
    "tests/unit/test_an_absence_is_one_sentence.py",  #  0.9s
    # 6.58 / 6.91s.
    "tests/unit/test_labels_are_sentence_case.py",  #  6.7s
    # 1.50 / 1.44s.
    "tests/unit/test_one_disclosure_glyph_pair.py",  #  1.5s
    # 1.39 / 1.35s.
    "tests/unit/test_one_door_per_block.py",  #  1.4s
    # `UX-1136`: 1.43s over its four tests, one process.
    "tests/unit/test_a_finding_card_prints_no_null.py",  #  1.4s
    # `UX-1137`: 1.09s over its four tests, one process.
    "tests/unit/test_a_pair_list_keeps_its_pairs_on_one_row.py",  #  1.1s
    # Round 154, tiered on the merged tree: two single-process runs alone each.
    # `UX-1150`: 2.90 / 2.96s.
    "tests/unit/test_a_boolean_is_a_verdict.py",  #  2.9s
    # `UX-1147`: 2.52 / 2.71s.
    "tests/unit/test_a_heading_is_its_question_alone.py",  #  2.6s
    # `UX-1140`: 4.03 / 3.90s.
    "tests/unit/test_a_quantity_is_formatted_where_it_is_shown.py",  #  4.0s
    # `UX-1141`: 3.29 / 3.26s.
    "tests/unit/test_a_reader_sees_labels_not_keys.py",  #  3.3s
    # `UX-1148`: 2.52 / 2.51s.
    "tests/unit/test_findings_are_listed_by_severity.py",  #  2.5s
    # `UX-1144`: 2.63 / 2.85s.
    "tests/unit/test_one_concept_has_one_label.py",  #  2.7s
    # `UX-1149`: 3.83 / 3.82s.
    "tests/unit/test_reader_text_has_no_backtick_or_ascii_arrow.py",  #  3.8s
    # `UX-1152`: 3.36 / 3.41s.
    "tests/unit/test_repeats_are_not_drawn_twice.py",  #  3.4s
    # `UX-1143`: 3.48 / 3.54s.
    "tests/unit/test_the_capacity_section_opens_with_its_answer.py",  #  3.5s
    # `UX-1145`: 2.78 / 2.85s.
    "tests/unit/test_the_compact_class_stacks_pairs.py",  #  2.8s
    # `UX-1146`: 3.69 / 3.59s.
    "tests/unit/test_the_decision_is_said_once.py",  #  3.6s
    # `UX-1151`: 2.75 / 2.74s.
    "tests/unit/test_the_plane_2_sections_lead_with_their_answer.py",  #  2.7s
    # `UX-1153`: 3.74 / 3.88s.
    "tests/unit/test_the_six_low_defects_stay_fixed.py",  #  3.8s
    # Round 155, tiered on the merged tree: two single-process runs alone each.
    # `UX-1159`: 1.85 / 1.83s.
    "tests/unit/test_a_key_path_stays_where_it_is_copied.py",  #  1.8s
    # `UX-1155`: 6.31 / 6.33s.
    "tests/unit/test_an_accessible_name_says_what_it_acts_on.py",  #  6.3s
    "tests/unit/test_a_page_says_each_thing_once.py",  #  3.9s
    # `UX-4651`, `UX-4653`: 2.5s and 2.0s, a browser each.
    "tests/unit/test_every_row_is_one_kind.py",  #  2.5s
    "tests/unit/test_a_trial_asks_the_build_on_screen.py",  #  2.0s
    # `UX-4656`, `UX-4657`: 9.5s each alone, two widths each.
    "tests/unit/test_every_list_of_elements_is_one_table.py",  #  9.5s
    "tests/unit/test_an_opened_element_says_what_became_of_it.py",  #  9.5s
    # `UX-4658` to `UX-4660`: 4.8s, 2.9s and 6.0s alone.
    "tests/unit/test_every_finding_has_a_seat.py",  #  4.8s
    "tests/unit/test_the_builders_are_read_off_the_sweep.py",  #  2.9s
    "tests/unit/test_every_figure_is_in_one_list.py",  #  6.0s
    # `UX-4620`: 7.0s.
    "tests/unit/test_an_element_opens_inside_its_table.py",  #  7.0s
    # `UX-4624`: 13.1s alone.
    "tests/unit/test_the_page_opens_on_one_plan.py",  # 13.1s
    # `UX-4495`: 11.4s.
    "tests/unit/test_a_chapter_is_questions_and_answers.py",  # 13.0s
    # `UX-1156`: 3.28 / 3.30s.
    "tests/unit/test_each_sentence_is_drawn_once.py",  #  3.3s
    # `UX-1158`: 10.11 / 10.59s.
    "tests/unit/test_filter_and_back_state_is_kept_and_told.py",  # 10.4s
    # `UX-1154`: 4.32 / 4.23s.
    "tests/unit/test_print_opens_every_fold_and_drops_its_controls.py",  #  4.3s
    # `UX-1157`: 4.46 / 4.48s.
    "tests/unit/test_the_compact_page_fits_its_width.py",  #  4.5s
    # Round 156, tiered on the merged tree: two single-process runs alone each.
    # `UX-1162`: 6.48 / 6.53s.
    "tests/unit/test_every_control_and_drawing_names_what_it_shows.py",  #  6.5s
    # `UX-1161`: 4.16 / 4.29s.
    "tests/unit/test_print_fits_the_sheet_and_prints_no_dead_apparatus.py",  #  4.2s
    # 8.60 / 8.75s.
    "tests/unit/test_the_rail_and_the_jump_box_write_the_anchor.py",  #  8.7s
    # `UX-1168`: 3.93 / 3.87s.
    "tests/unit/test_the_rail_mark_follows_the_reading_line.py",  #  3.9s
    # `UX-1175`: 1.76 / 1.69 / 1.71s.
    "tests/unit/test_the_export_ships_no_indentation.py",  #  1.7s
    # `UX-1173`: 4.57 / 3.32s.
    "tests/unit/test_the_page_ids_are_unique.py",  #  4.6s
    # Round 158, tiered on the track: one single-process run alone.
    # `UX-1185`: 9.60s; its pager-reset residue, merged tree: 10.29 / 10.33 / 10.39s.
    "tests/unit/test_a_pager_continues_the_view.py",  # 10.3s
    # `UX-1190`: 8.31s.
    "tests/unit/test_a_sortable_header_is_a_button.py",  #  8.3s
    # `UX-1279`: 3.44s.
    "tests/unit/test_a_sort_button_names_its_next_press.py",  #  3.4s
    # `UX-1189`: 8.48s.
    "tests/unit/test_copy_takes_the_matched_population.py",  #  8.5s
    "tests/unit/test_copy_follows_the_order_on_screen.py",  # 12.7s
    # `UX-1184`: 6.85 / 7.18s.
    "tests/unit/test_a_column_is_named_for_its_field.py",  #  7.0s
    # `UX-1192`: 8.38 / 8.49 / 9.43s; round 159's merged tree: 11.20 / 11.32s;
    # round 160's merged tree (UX-1216): 15.11 / 14.35 / 13.96s, base 11.53s on the same machine.
    "tests/unit/test_a_mark_says_its_value.py",  # 14.4s
    # `UX-1194`: 6.87 / 6.46s; round 159's merged tree: 6.80 / 7.17s.
    "tests/unit/test_op_and_duration_meet_on_durations.py",  #  7.0s
    # `UX-1176`: 7.23 / 7.51s.
    "tests/unit/test_a_status_is_announced.py",  #  7.4s
    # `UX-1177`: 2.63 / 2.70s; its Jump-lands residue, merged tree: 9.75 / 9.70 / 9.73s.
    "tests/unit/test_jump_finds_what_the_rail_lists.py",  #  9.7s
    # Round 147, tiered on the merged tree: three single-process runs
    # alone each (setup+call+teardown).
    # `UX-1083`: 4.17 / 4.08 / 4.23s.
    "tests/unit/test_an_equal_key_set_reuses_the_graph.py",  #  4.2s
    # `UX-1082`: 2.48 / 2.64 / 2.50s, its bst arm included.
    "tests/unit/test_the_key_set_reads_the_builds_options.py",  #  2.5s
    # `UX-1081`: 1.56 / 1.79 / 1.89s.
    "tests/unit/test_the_export_renders_one_timeline.py",  #  1.8s
    # Round 150, tiered on the merged tree: three single-process runs
    # alone each (setup+call+teardown).
    # `UX-1073`: 1.50 / 1.53 / 1.50s.
    "tests/unit/test_compare_reads_published_analyses.py",  #  1.5s
    # `UX-1078`: 1.08 / 1.03 / 1.03s.
    "tests/unit/test_the_tail_says_what_it_is_doing.py",  #  1.0s
    # `UX-1083` review (PR #300): 7.58 / 7.40 / 7.39s, its bst arm included.
    "tests/unit/test_the_graph_reads_the_builds_options.py",  #  7.5s
    # Round 152, single process: UX-1056's Chromium walk 3.66 / 3.61 / 3.76s;
    # UX-1107's two exports 1.07 / 1.06 / 1.03s. UX-1131's 0.90 / 0.98 / 1.12s stays small.
    "tests/unit/test_back_after_a_reveal_re_folds.py",  #  3.7s
    "tests/unit/test_the_export_anchor_is_seed_free.py",  #  1.1s
    # Round 158, single process: UX-1193's three exports and Chromium reads 5.56s.
    "tests/unit/test_one_name_one_population.py",  #  5.6s
    # UX-1183's heavy page, its export and two Chromium reads 4.14s.
    "tests/unit/test_a_traced_elements_binaries_reach_the_page.py",  #  4.1s
    # UX-1182's three gen-synthetic stores, merged tree: 2.06 / 2.05 / 2.07s.
    # UX-1181's test_a_page_half_is_read_once.py, 0.56 / 0.53 / 0.53s, stays small.
    "tests/unit/test_the_synthetic_workload_runs_hundreds_of_binaries.py",  #  4.2s
    # `UX-1215`, `UX-1217`: two fixtures, eight Chromium drives; alone in one process: 4.06 / 4.42 / 4.33s.
    "tests/unit/test_a_browser_drive_starts_clean.py",  #  4.3s
    # UX-1214 follow-up: three exports, five Chromium reads, pytest wall 5.45 / 4.94 / 4.51s;
    # with the Back/Forward journey (round 160 residue), alone in one process: 6.71 / 6.58s.
    "tests/unit/test_a_card_s_more_reaches_every_dependency_both_ways.py",  #  6.6s
    # Round 161's merged tree, alone in one process (setup+call+teardown).
    # `UX-1228`.
    "tests/unit/test_a_downstream_clause_follows_the_closure.py",  #    6.3s
    # `UX-1229`.
    "tests/unit/test_a_press_at_390_opens_no_keyboard.py",  #    3.3s
    # `UX-1224`.
    "tests/unit/test_a_printed_filtered_table_states_its_filter.py",  #   11.2s
    # `UX-1234`; a 30-layer page since `UX-1244`.
    "tests/unit/test_a_shared_title_is_the_reader_s_word.py",  #   12.3s
    # `UX-1223`.
    "tests/unit/test_all_rows_after_top_10_keeps_the_chain_order.py",  #    7.7s
    # `UX-1227`.
    "tests/unit/test_the_palette_arrows_start_at_the_ends.py",  #    0.9s
    # Round 163's merged tree, alone in one process (pytest wall).
    # `UX-1251`.
    "tests/unit/test_a_segment_label_never_overprints_its_neighbour.py",  #    4.4s
    # `UX-1254`.
    "tests/unit/test_an_agent_sizing_card_reads_its_sources.py",  #    3.3s
    # `UX-1249`.
    "tests/unit/test_findings_say_each_thing_once.py",  #    5.3s
    # `UX-1257`.
    "tests/unit/test_the_compare_chapter_leads_with_the_delta.py",  #    3.6s
    # `UX-1252`.
    "tests/unit/test_an_all_clear_run_is_one_sentence.py",  #    4.9s
    # Round 165, measured single-process on landing.
    "tests/unit/test_a_binary_that_waits_is_told_from_one_that_computes.py",  #    4.8s
    "tests/unit/test_a_finding_says_whether_it_is_new_since_the_baseline.py",  #    6.9s
    "tests/unit/test_a_ranked_card_shows_the_map_rows.py",  #    1.0s
    "tests/unit/test_a_saving_is_priced_per_day.py",  #    4.1s
    "tests/unit/test_the_rail_mark_is_drawn_where_it_is_seen.py",  #    2.0s
    # `UX-1288`, measured single-process on landing.
    "tests/unit/test_a_pilot_kit_runs_report_only.py",  #    8.4s
    # `UX-4021`, measured single-process on landing.
    "tests/unit/test_prune_keeps_what_the_next_build_is_judged_by.py",  #    1.3s
    # Round 169's merged tree, alone in one process: 2.26 / 2.13s.
    "tests/unit/test_escape_folds_the_narrow_sections_list.py",  #    2.2s
    # Round 170, measured single-process on landing.
    "tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py",  #    1.0s
    "tests/unit/test_a_comparison_of_different_work_is_not_a_verdict.py",  #    2.2s
    "tests/unit/test_blast_answers_before_the_first_capture.py",  #    2.5s
    # The freedesktop-sdk field-test rows, measured single-process on landing.
    "tests/unit/test_a_low_cores_busy_chain_element_is_recommended.py",  #    1.5s
    "tests/unit/test_analyze_finds_the_report_beside_a_capture.py",  #    2.3s
    "tests/unit/test_physical_cores_are_context_beside_the_logical_denominator.py",  #    3.5s
    "tests/unit/test_a_build_tool_source_reach_is_expected.py",  #    1.6s
    "tests/unit/test_an_edge_what_if_prunes_the_closure_it_alone_pulled.py",  #    6.6s
    # `UX-1480`..`UX-1486`, tiered on landing: real make, ninja and cargo under the wrappers. Measured
    # one file per process: 10.43 / 10.15 / 7.23 / 4.74 / 3.34 / 2.09s.
    "tests/unit/test_gnu_make_4_4_shares_the_fifo_pool.py",  #   10.4s
    "tests/unit/test_ninja_1_13_joins_the_pool_on_both_auth_styles.py",  #   10.2s
    "tests/unit/test_cargo_takes_its_rustc_jobs_from_the_pool.py",  #    7.2s
    "tests/unit/test_lld_22_stays_pinned_by_the_wrapper.py",  #    4.7s
    "tests/unit/test_thirty_two_clients_share_three_tokens.py",  #    3.3s
    "tests/unit/test_an_interrupted_capture_leaves_no_fifo.py",  #    2.1s
    # `UX-1487` review 3, measured single-process on landing.
    "tests/unit/test_a_wrapper_reads_its_args_in_linear_time.py",  #    4.5s
    # `UX-1487` review 4, measured single-process on landing.
    "tests/unit/test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py",  #   13.0s
    # `UX-1522`, measured single-process on landing: 10.24 / 5.25s.
    "tests/unit/test_cmake_build_stays_under_the_ceiling.py",  #   10.2s
    "tests/unit/test_samurai_under_meson_runs_outside_the_pool.py",  #    5.3s
    # `UX-1822`: 22 cells, 15 pools stopped, 2 harness stops, a hidepid sandbox. 1.64 / 1.68 / 1.65s single-process.
    "tests/unit/test_a_holder_killed_after_the_stop_audit_never_reads_balanced.py",  #    1.7s
    # `UX-2212`: the launcher's refusals over 29 hashed sources. 2.31 / 2.29s single-process.
    "tests/unit/test_the_bst_patch_refuses_moved_code.py",  #    2.3s
    # `UX-2213`: the scheduler walk under the jobserver harness. 4.91 / 5.09s single-process.
    "tests/unit/test_the_patched_scheduler_holds_one_token_per_job.py",  #    5.0s
    # `UX-2234`: a real keeper and a paused child per signal, at -n 4.
    "tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py",  # 2.5s
    # `UX-3821`: every small file CI records at 5 s or more, 2026-12-26; the tier was 57 s from its bound.
    "tests/unit/test_a_cargo_pinned_at_one_stays_serial.py",  #   14.7s
    "tests/unit/test_a_jobserver_arm_execs_bst_beside_its_show.py",  #   14.6s
    "tests/unit/test_the_fast_check_holds_what_the_suite_holds.py",  #   14.6s
    "tests/unit/test_a_record_cites_reachable_commits.py",  #   14.5s
    "tests/unit/test_the_doctor_names_each_refusal.py",  #   14.1s
    "tests/unit/test_a_modelled_capture_reads_only_the_accountants_sensors.py",  #   13.9s
    "tests/unit/test_a_repeat_unwind_signal_never_kills_the_lab.py",  #   13.6s
    "tests/unit/test_a_row_names_a_token_of_the_injected_pool.py",  #   13.2s
    "tests/unit/test_the_closed_index_reads_as_one.py",  #   13.2s
    "tests/unit/test_a_held_off_client_reads_back_its_wait.py",  #   13.2s
    "tests/unit/test_a_dead_holders_token_comes_home_at_quiet.py",  #   13.1s
    "tests/unit/test_a_run_is_priced.py",  #   12.9s
    "tests/unit/test_a_relay_row_costs_the_holds_it_closes.py",  #   12.8s
    "tests/unit/test_a_width_the_pool_cannot_honour_is_refused.py",  #   12.7s
    "tests/unit/test_the_walk_draws_a_host_client_on_a_proxy.py",  #   12.6s
    "tests/unit/test_replace_mode_hands_no_make_an_auth_it_cannot_read.py",  #   11.8s
    "tests/unit/test_reused_elements_are_not_a_speedup.py",  #   11.4s
    "tests/unit/test_each_sandbox_answers_for_its_own_make.py",  #   11.4s
    "tests/unit/test_the_records_parse_in_pid_shards.py",  #   11.0s
    "tests/unit/test_the_ninja_pool_script_joins_our_pool.py",  #   10.4s
    "tests/unit/test_a_scenario_is_named_by_its_seed.py",  #   10.3s
    "tests/unit/test_the_size_ledger_only_shrinks.py",  #    9.6s
    "tests/unit/test_a_ledger_that_refuses_rows_is_named_once.py",  #    9.5s
    "tests/unit/test_a_clause_names_where_its_reading_is_taken.py",  #    9.5s
    "tests/unit/test_a_scripts_log_path_that_is_no_file_is_left_alone.py",  #    9.1s
    "tests/unit/test_a_run_names_the_records_it_read.py",  #    8.9s
    "tests/unit/test_a_fork_childs_own_opens_count_beside_its_parents.py",  #    8.6s
    "tests/unit/test_the_payload_charges_then_runs_the_real_compiler.py",  #    8.2s
    "tests/unit/test_a_refused_pair_names_the_run_that_pairs.py",  #    8.1s
    "tests/unit/test_a_process_that_leaves_by_exit_writes_its_end.py",  #    8.1s
    "tests/unit/test_the_pool_reads_each_input_once_over_a_long_run.py",  #    8.1s
    "tests/unit/test_the_patched_pool_fits_the_memory.py",  #    8.1s
    "tests/unit/test_doctor_says_what_can_be_done_here.py",  #    7.7s
    "tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py",  #   12.9s
    "tests/unit/test_a_traced_sandbox_keeps_the_signals_it_was_started_with.py",  #    7.3s
    "tests/unit/test_every_core_count_reader_is_named_by_the_model.py",  #    7.2s
    "tests/unit/test_a_ready_build_waits_for_the_running_makes.py",  #    7.1s
    "tests/unit/test_while_memory_binds_a_token_starts_a_build.py",  #    7.0s
    "tests/unit/test_a_cross_host_verdict_reads_against_the_median_ratio.py",  #    6.9s
    "tests/unit/test_a_capture_opens_by_folder_or_bundle.py",  #    6.7s
    "tests/unit/test_a_commits_rekeyed_set_is_read_from_the_project.py",  #    6.7s
    "tests/unit/test_the_fold_merges_from_sandbox_shards.py",  #    6.6s
    "tests/unit/test_a_live_worker_keeps_its_fds.py",  #    6.6s
    "tests/unit/test_the_python_floor_is_a_guard.py",  #    6.3s
    "tests/unit/test_the_jobserver_reads_come_from_the_shards.py",  #    6.2s
    "tests/unit/test_an_attached_relay_feeds_a_pool_it_did_not_make.py",  #    6.2s
    "tests/unit/test_a_held_tool_returns_its_tokens.py",  #    6.1s
    "tests/unit/test_a_wrapper_returns_the_bytes_it_read.py",  #    6.0s
    "tests/unit/test_width_used_reads_drivers_by_name_and_work_beside_them.py",  #    5.8s
    "tests/unit/test_the_builders_replay_says_its_durations_were_contended.py",  #    5.8s
    "tests/unit/test_an_open_is_recorded_whoever_is_in_the_hook.py",  #    5.8s
    "tests/unit/test_the_release_body_is_generated.py",  #    5.7s
    "tests/unit/test_only_the_tracer_reaches_the_jobserver.py",  #    5.5s
    "tests/unit/test_every_drawing_has_a_name_and_a_data_route.py",  #    5.4s
    "tests/unit/test_a_token_costs_a_bounded_number_of_operations.py",  #    5.3s
    "tests/unit/test_a_proc_less_middle_makes_inner_pools_are_named.py",  #    5.3s
    "tests/unit/test_a_mutant_that_never_ran_is_not_a_survivor.py",  #    5.1s
    # `UX-4640`: files of 5 s and more that joined the small tier by default. Seconds are CI's own record.
    "tests/unit/test_a_signal_leaves_nothing_of_ours_behind.py",  # 14.4s
    "tests/unit/test_no_output_nobody_reads_holds_a_capture.py",  # 13.3s
    "tests/unit/test_a_good_build_outlives_its_books.py",  # 11.6s
    "tests/unit/test_a_captures_edges_cost_no_build_and_say_what_is_so.py",  # 10.0s
    "tests/unit/test_two_rounds_close_without_a_shared_line.py",  # 8.2s
    "tests/unit/test_cpu_time_judges_a_review.py",  # 8.1s
    "tests/unit/test_a_pool_the_host_refuses_costs_no_build.py",  # 7.5s
    "tests/unit/test_a_tree_of_bundles_is_read_as_far_as_the_answer.py",  # 7.3s
    "tests/unit/test_nine_messages_of_the_0_11_0_walk_say_what_is_so.py",  # 7.0s
    "tests/unit/test_a_shells_own_forks_say_their_cpu.py",  # 5.8s
    "tests/unit/test_a_samu_under_an_inherited_auth_is_an_escape_of_its_own.py",  # 5.8s
    "tests/unit/test_the_toolchain_parameters_are_read_back.py",  # 5.7s
    "tests/unit/test_the_sharing_test_reads_nothing_other_threads_change.py",  # 5.5s
    "tests/unit/test_a_junctioned_decision_keeps_its_project.py",  # 5.4s
    "tests/unit/test_a_relative_open_is_joined_to_its_cwd.py",  # 5.3s
)


def ci_seconds():
    """`{file: seconds}` of CI's record, or nothing where it is not fetched: the lists alone place a file then."""
    return json.loads(RECORD.read_text(encoding="utf-8"))["files"] if RECORD.is_file() else {}


def tier_of(name, seconds):
    """The tier of a file: the list that names it, else its `seconds` on CI's record, else small."""
    if name in _LISTED:
        return _LISTED[name]
    took = seconds.get(name, 0.0)
    return "large" if took >= LARGE_FLOOR_S else "medium" if took >= RECORD_FLOOR_S else "small"


_LISTED = {**dict.fromkeys(MEDIUM, "medium"), **dict.fromkeys(LARGE, "large")}
