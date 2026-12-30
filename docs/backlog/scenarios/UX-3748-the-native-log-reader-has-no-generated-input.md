# UX-3748: the native trace log's reader is never given generated input

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the quality gates audit of 2026-09-29, draft G1; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R4 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_trace_reader_holds_its_properties.py`

## Motivation

`UX-1117` gave the scheduler log's reader property tests over generated lines. It is the only file that uses `hypothesis`. The native log's readers (`parse_trace_lines`,
`parse_open_lines`) take torn, cut and interleaved lines from many processes, and each such shape so far was found by hand, one at a time.

## Decomposition

surfaces: a new test file; `tools/bst_native_build_tracer.py` is read, not changed
inputs: START, END and OPENS records of several processes interleaved, reused pids, a line cut at any byte, two lines joined
track: judgement: which properties hold for a damaged log

## Required Fix

Generated logs hold these: a whole log gives back every process it was made from; a damaged one never raises, never invents a process, and counts what it could not read.

## Out of Scope

Fixing what the test finds: each is a row. The recc and ledger readers.

## Acceptance Test

The file runs in the small tier; a reader that drops a cut line uncounted, and one that joins two processes of one pid, each turn it red.

## Outcome (round 359, 2026-12-30) — 🟢 Done

**Premise:** held: `grep -rln hypothesis tests` named one file of properties, for the scheduler log's reader.

### What holds now

A log is drawn as the writes it is made of: several sandboxes at once, pids used again, execs, killed processes, blocks of paths, commands that quote a record. So what is left of a damaged one is known without the reader. Each write may be cut at any byte, and the next runs on from it.

| property | over |
|---|---|
| each process and path comes back, and nothing is said to be missing | whole logs |
| only the cut writes are lost, and each is counted; an element whose paths are short is marked | cuts not beside each other |
| no process or path is invented: a start and an end are one process's own | any cuts |
| three shards add up to one pass | any cuts |
| no bytes end the report | pieces out, holes of NULs, noise, fields with odd values |

```text
$ python3 -m pytest -q -n0 --durations=5 tests/unit/test_the_trace_reader_holds_its_properties.py
0.65s, 0.33s, 0.20s, 0.19s, 0.15s call    5 passed in 2.24s
```

Those are 1,008 damaged logs. The second and third property over 48,000 more, from seed 359, in 32 s:

```text
$ PYTHONPATH=tests/unit python3 - <<'PY'
import collections, hypothesis as h, test_the_trace_reader_holds_its_properties as t
drawn, whole = collections.Counter(), t._damaged
def counted(writes, seed):
    for damaged in whole(writes, seed):
        drawn["logs"] += 1
        yield damaged
t._damaged = counted
for test in (t.test_a_damaged_log_loses_the_cut_writes_and_counts_each, t.test_no_damage_invents_a_process_or_a_path):
    run = h.given(writes=t.logs(), seed=t.SEED)(test.hypothesis.inner_test)
    h.seed(359)(h.settings(t.PROFILE, max_examples=2000, derandomize=False)(run))()
    print(test.__name__, "held,", drawn["logs"], "damaged logs so far")
PY
test_a_damaged_log_loses_the_cut_writes_and_counts_each held, 24000 damaged logs so far
test_no_damage_invents_a_process_or_a_path held, 48000 damaged logs so far
```

### What it found

- `UX-4440`: a process killed after an exec counts once for each program it ran. It needs no damage, only a kill or a capture that is stopped; the real hook shows it.
- `UX-4441`: four shapes of cut in which a lost record is not counted; one was known from `UX-2632`.
- `UX-4442`: three numbers that end the report when they are too long.

The test's model says today's answer for the first and leaves out the others, each by one line that names its row.

### Mutations (23)

22 red and reverted, among them the two the Acceptance Test asks for:

| in the reader | reddened |
|---|---|
| a cut line dropped uncounted, inside the log and at its end | the counts, the shards |
| two processes of one pid joined, at the END and at the START | the damaged log, the invented process |
| pids of two sandboxes joined; an END without a START uncounted; argv left escaped | the whole or the damaged log |
| a joined record not looked for; one looked for in argv; a line without its newline read | the damaged log |
| half a path kept (2); a cut block (2) or header (2) not marked | the damaged log |
| each shard counts a cut (2); a sandbox split over shards | the shards |
| no range check; a bad number raises; a long one in a block | the report |

One stays green: a record swallowed by the cut block before it. It takes two cuts side by side, the first between two paths. `test_a_torn_run_still_leaves_its_report.py::test_two_cuts_in_a_row_leave_no_set_read_as_whole` reddens on it.

### Deviation from the Required Fix

The spine's log has no start times, so a pid it saw twice is not drawn for it (`UX-133`).
