# UX-1495: four sentences the jobserver rounds and review 41 did not restate: the wrapper's trap, the package's imports, the run figures, the architecture log's date

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** review 42 (2026-12-01) | **Serves:** an operator writing a wrapper from the contract, and a session reading `CLAUDE.md` | **Topic:** docs | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open, no guard named yet

## Motivation

Review 31's shape, four times: a later row changed the thing, the sentence
under an earlier row still describes the old one.

```text
$ sed -n 88,95p docs/guides/wrapper-contract.md
## The token-return trap
the reference sets `trap bga_release EXIT INT TERM HUP` immediately
after acquiring ... A wrapper that is itself killed (not its child) leaks
until the next audit pass.
$ grep -n "trap bga_release EXIT\|dd if=/dev/fd/9" tools/native_trace/wrappers/_common.sh
266: trap bga_release EXIT          272/273/277: the three reads
```

`UX-1460` moved the trap before the read and runs the read with the three
signals ignored; `UX-1460`'s review added the `release` row refused to the
audit and `BST_TRACE_JOBSERVER_AUDITED`. The contract is the one page an
operator copies a wrapper from.

```text
$ sed -n 49p docs/design/areas/tools-native_trace.md
imports stdlib and `tools/native_trace/bwrap_shim.py` only - never the
$ grep -n "^from \.\.\|^from tools\|^from bga" tools/jobserver/*.py
(no output)
```

`UX-1466` removed the one import; the package imports stdlib and itself.

```text
$ python3 tools/dev_process_bands.py --runs 232 | grep "^bounded\|^judgement"
bounded        53           223k       39.7 m          19
judgement     146           240k       46.3 m          59
```

`CLAUDE.md:30` says *242k median against bounded's 228k (146 of 455 runs)*:
the counts hold, both medians moved.

`docs/design/architecture.md:428`'s newest Verification Log entry reads
*Updated 2026-11-28 (after `UX-1403`)*; `git log -1 --format=%ad
--date=short -- docs/design/architecture.md` is 2026-12-01 (`315cccada`,
which rewrote the `tail/v1` row for `UX-1438`). The entry is the exception
the log's own preface says every re-grounding round rewrites.

## Required Fix

Each sentence re-derived from its source and left dated: the trap section
from `_common.sh` (trap first, signals deferred, the refused `release`
row, the audited flag); the import sentence from `grep` over the package;
`CLAUDE.md:30` from `dev_process_bands.py --runs 232`; the log's newest
entry rewritten to cover the `tail/v1` row.

## Out of Scope

Rewording the contract's other sections; the figure's own history.

## Acceptance Test

A guard reads the trap section's order words against the line order of
`trap bga_release EXIT` and the first `dd if=/dev/fd/9` in `_common.sh`;
one reads the area doc's import sentence against the package's import
lines. A trap moved after the read, or an import added, reddens them.
