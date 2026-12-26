# UX-3752: a capture that is refused, stopped or repeated leaves its folder with files of another build

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the breakers of rounds 260, 272 and 299, grouped by the owner's rule of 2026-12-26; the triage of proposals never filed, 2026-12-26 (Ruslan's choice; round 324) | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `tracer` · mixed-files

**Guard:** `tests/unit/test_a_folder_holds_one_builds_files.py`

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

## Decision

`Route:` move aside and swap. At the claim (pool open, locks waited for) each file an earlier capture may have left at a name this one writes is renamed to
`<name>.bga-earlier` (`-2` and on where a killed capture left a set): the four run files, the raw, wrapped, argv, invocation and sample logs, every `<output>.*` sidecar of a closed list whether or not its flag is given, and
the report. No build began: each is renamed back. One began: they are dropped before the books are copied out, the report's own once the
new report is written. A script that ended with no build seen: all go back where this run left no file, else all stay aside and that is said.
An extraction into no directory is one rename of a whole directory; into one that is there, four renames under held signals, `graph.json` last. Each name
is locked by an abstract socket from the start of `main` to its end; a second capture that names one is refused before its build. Parents that a refused
extraction made go again.
`Rejected:` a stamp in every file: each reader of each file would have to ask. A mark file that readers refuse: it outlives a kill and condemns a whole run.
`Files:` `tools/bst_native_build_tracer.py`, `tools/capture_folder.py`
`Guard:` `tests/unit/test_a_folder_holds_one_builds_files.py`
`Mutation:` keep a sidecar whose flag is not given; restore nothing; drop before the build; rename in place with signals open; `graph.json` first; no lock; keep the parents
`Class:` product
`Invariant:` at any instant, a `SIGKILL` included, the files at the names a capture writes are of one build, and an earlier build's stand whole there or under `.bga-earlier`
`Proof:` the nine cells of the Acceptance Test through `main` with a fake `bst`, killed at each rename

## Attacks

Breaker, on the design (opus, 2026-12-26; 22 findings over the round's five rows), **new Highs: 0**. The design answers them.

1. **Medium · ordering** - a capture after a killed one moved its files over the ones set aside. A: each set has a free suffix; a refused capture puts back its own, a begun build drops all.
2. **Medium** - putting back file by file mixes two builds. A: all or none, and stderr says where they are.
3. **Medium · identity** - `<output>.*` matched files of the user. A: a closed list.
4. **Medium · failed-write** - a name that cannot be moved (its length, a mount) refused the capture. A: it is emptied, as before.
5. **Medium · ordering** - `flock` needs the directory, which is not there yet, and was free between build and extraction. A: an abstract socket keyed by the real path, held throughout.
6. **Low · identity** - two containers with a network each see no lock of the other. Kept.
7. **Low · ordering** - "did a build begin" was asked twice and could differ. A: once.
8. **Medium** - a rename breaks a link, an owner, a mode. A: what a link leads to is moved, owner and mode are carried, a read-only file is left.

### On the code

Breaker (opus, 2026-12-26), **new Highs: 1**.

9. **High · identity** - `--wrapped-log /dev/stdout >> ci.log` led to the caller's file, which was moved aside and deleted. A: the file of this process's stdin, stdout or stderr is never moved.
   Beside it, on main too, `UX-3800`.
10. **Medium · ordering** - a script that fails before its `bst build` had the earlier files put back and then written over. A: with no build they are put back after the copies.
11. **Medium · capacity** - the old log kept can fill a disk that held the new one alone. A: it is emptied, as on main, and named where less than twice its size is free.
12. **Medium** - a script that reads the last report finds it only under `.bga-earlier`. Kept: at its own name beside a build it is another build's. `cli.md` says it.
13. **Low** - a user's `out.json.bga-earlier-20261226` was dropped as one of ours; `--host-samples` was not locked. A: three digits at most; it is.
14. **Medium · capacity**, pass 2 (no new High) - the emptying took the report, the run files and a file with a second name as well, though main keeps them. A: a log with one name alone.
15. **Low · identity**, pass 2 - `/dev/fd/9` is the caller's output too. A: any file this process has open.
16. **Medium · identity**, pass 3, on the fix for Codex's finding (no new High; main too) - `..` after a linked directory: a script's log was written, moved and locked where the text says, not
    where the kernel goes. A: the directory's links are followed first, in each of the three.
17. **Low · identity**, pass 3 - two captures with `/dev/stdout >> one.log` were refused, main runs both. A: the caller's own file is held, and never a reason to refuse; a capture that names it is refused.
18. **Medium · unrun-mode**, pass 4, on the second fix (no new High) - two captures with a device or their own output as the report were refused over a name beside it. A: no name beside such a report is locked.
19. **Medium · identity**, pass 4 - `--run-dir d/../n/run` through a linked `d` made no run directory, main makes it. A: the parent is the kernel's.
20. **Low · identity**, pass 4 - scripts' logs, or run files, that link to one file were refused. A: a link that is replaced is locked by its own name alone.
21. **Medium · identity**, pass 5, on the answers to 18 to 20 (no new High; main too) - of a chain of links only the first and the file were locked. A: each link is.
22. **Medium · unrun-mode**, pass 5 - `--run-dir missing/../run` or `n/run/.` made no run directory, main makes it. A: it is made at the real path, and is there under the name given.
23. **Medium · identity**, pass 5, main too - two `--diagnose` captures whose report is a device wrote one sidecar. A: such a report's sidecars are locked by a capture that writes any, and moved aside by none.

## Required Fix

After any end of a capture, its folder holds one build's files or says that it does not, and a refused capture leaves the earlier one whole.

## Out of Scope

`bga snapshot`'s own store, where each capture has a directory. The hook and the pool: their Lows have other causes.

## Acceptance Test

The nine cases as cells of one table, each red on `415f9cee5` or shown to be mended since: the folder afterwards is one build's, or a reader refuses it by name.

## Outcome

Closed in round 327, 2026-12-26. The nine cases through `main` with a fake `bst`, main then this row:

```text
1, 2  refused before its build      invocation and argv logs gone       -> all back whole
3     no --jobserver this time      the earlier ledger beside it        -> gone
4     Ctrl-C as a refusal is cleared  cut files kept                    -> none
5     SIGKILL in the build          the last build's run files          -> under .bga-earlier
6     full disk, then Ctrl-C        some of the four                    -> none
7     two captures, one folder      mixed, or the other's cleared       -> the second exits 1, the first whole
8     SIGKILL between the moves     some of the four                    -> no graph.json, so no run, or all
9     a refused extraction          the parents it made                 -> none
```

With the guard file and `capture_folder.py` copied to main `e9256cf33` the cells of all nine are red; the first case alone, a log emptied before the build, `UX-2802` had mended already, and one cell
holds it with the second. A real build of `examples/06` under `bst` 2.8.1 leaves its files and no `.bga-earlier`.

66 mutations, each red over a green baseline. Two were green at first: signals open during the moves, and a link moved instead of its target; each has a cell now.

Codex on PR 559 (P2, 5060252343): a script's log takes the place of a linked `--wrapped-log`, and the lock was on the link's target alone, so a second capture of that name was let in. The
link's own name is locked too, but for a link to the caller's own output, which is one name for every process. `test_a_links_own_name_is_locked_but_not_that_of_the_callers_output`, three
mutations red. On `24a3b8fce` (P2, 5060344831): a log named as another report's sidecar was moved aside under its writer. Each name `_earlier_files` moves is locked, but `plane2-resource.json`,
which captures of one directory share, and what each sandbox said; three more cells in row 7, three mutations red.

Deviation: a new module, `tools/capture_folder.py`. The cells of `test_a_capture_reports_its_own_build.py` and `test_an_old_run_directory_is_not_this_builds.py` that a kill or a
script with no build leaves behind look for the earlier files under `.bga-earlier`, and a parent a refused extraction made is gone.
