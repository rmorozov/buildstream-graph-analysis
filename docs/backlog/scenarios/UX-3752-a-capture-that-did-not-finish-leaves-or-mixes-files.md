# UX-3752: a capture that is refused, stopped or repeated leaves its folder with files of another build

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the breakers of rounds 260, 272 and 299, grouped by the owner's rule of 2026-12-26; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · mixed-files

**Guard:** none — open, no guard named yet

## Motivation

Nine Low lines in three round documents are one fault: a capture writes several files beside each other, and nothing makes the set belong to one build.

```text
r260  refused after its log was emptied and before its build: the earlier log is lost
r272  a shim that will not run is found after the earlier invocation and argv logs went
r272  a capture without --jobserver keeps an earlier one's jobserver files
r299  a second SIGINT while a refused extraction is cleared keeps the cut files
r299  SIGKILL during a build leaves the last build's run files
r299  a full disk at a rename, then a SIGINT, leaves some of the four files
r299  two captures into one run directory mix their files, and one refused clears the other's
r299  SIGKILL between the renames into a new run directory leaves some of the four there
r299  a refused extraction leaves the missing parents it made
```

Each alone is rare. Together they let a reader analyse a folder whose files come from two builds. The third was seen again on `415f9cee5` with stand-ins for `bst` and `bwrap`:
`--jobserver 4`, then the same command without it, and `p.json.jobserver_ledger.jsonl` and `p.json.jobserver_status.json` of the first were still beside the second's report,
which itself read no pool. The other eight are the breakers' readings, not run again.

## Decomposition

surfaces: `tools/bst_native_build_tracer.py`, the extraction into the run directory, the sidecars beside the report
inputs: the nine lines; a snapshot, which has a directory of its own; a capture into a directory the user names
track: judgement: one cause, so one design: write aside and swap, or a stamp every file carries and every reader checks

## Required Fix

After any end of a capture, its folder holds one build's files or says that it does not, and a refused capture leaves the earlier one whole.

## Out of Scope

`bga snapshot`'s own store, where each capture has a directory. The hook and the pool: their Lows have other causes.

## Acceptance Test

The nine cases as cells of one table, each red on `415f9cee5` or shown to be mended since: the folder afterwards is one build's, or a reader refuses it by name.
