# UX-3451: `bga blast --no-cost` reads the `.bst` files where `bst` is missing

**Priority:** Medium | **Status:** 🟢 Done | **Found by:** the documentation walk of 2026-12-24 | **Serves:** R1, R2 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_blast_reads_the_files_where_bst_is_missing.py`

## Motivation

With no snapshot, `bga blast ELEMENT --no-cost` runs `bst show` and refuses where `bst` is not installed. `bga churn`
reads the same graph from the `.bst` files on the same machine.

## Decomposition

surfaces: `bga blast` text and JSON (`read_from`), its help, `docs/guides/cli.md`, `docs/guides/json-contracts.md`
inputs: an element, a path, an include, a link, a junction, an element behind one, a path in its checkout; options;
an unreadable dependency; `--target`
journey: a developer on a laptop without BuildStream asks what a change rebuilds
gap: the reader exists (`UX-1800`) and `blast` does not use it

## Required Fix

Where no snapshot exists and `bst` is not on PATH, answer from `ProjectGraph`; say so, say that it is an upper bound and
why, and name what could not be read. `read_from` is `files`.

## Out of Scope

A project that `bst` is there for and cannot load: that error is the answer. Elements behind a junction: not read.

## Acceptance Test

Each input class against the set it rebuilds. On random projects, no element whose real cache key moves when a file or
a ref is edited is missing from the answer, unless the answer says that one can be (`docs/audits/data/round-300/`).
Mutations: the fallback removed; the junction's users not counted; the bound not said.

## Outcome

**Premise:** held. Before, on a two-element project with no snapshot and no `bst`:

```text
$ bga blast core.bst --no-cost
Error: no snapshot here, and `bst show` could not read the project:
  [Errno 2] No such file or directory: 'bst'
```

**After**, exit 0:

```text
Blast radius: core.bst
  Read from the project's .bst files, not a run - no snapshot here yet and no `bst` on PATH; the graph of every element in the project (BuildStream's default: project.conf declares no `defaults: targets`)
  An upper bound: read without BuildStream, so what the files leave open counts as a rebuild.
  Resolved as an element

  Sourced directly by 1 element: core.bst
  Rebuilds 2 elements (0 that build, 2 that assemble) of 2 in the project
```

**Against BuildStream's own keys.** `docs/audits/data/round-300/blast_against_keys.py` makes random projects with junctions,
links, includes, options and urls, edits each file and each url's ref, and compares `%{full-key}` from BuildStream 2.8.2
before and after with the answer. Seeds 0 to 23: 567 edits, no moved key missing from an answer; in 546 the answer
held as a bound, in 21 it said that an element can be missing or that every element can re-key. A sample:

```text
$ PATH=<dir with bst>:$PATH PYTHONPATH=. python3 docs/audits/data/round-300/blast_against_keys.py DIR 0 2
seed 0: 25 edits, 5 keys moved, {'held': 24, 'said': 1}
seed 1: 23 edits, 17 keys moved, {'held': 20, 'said': 3}
```

The first version answered through the path that reads `bst show`, and the verification held it on nine points: a url behind a
junction, through an include or an alias, a deleted file, a link to a junction, a default target behind a junction,
a crash on a malformed `.bst`, "upper bound" beside a refusal, a null `junction` object, the options said twice. It was
rewritten as its own module, where every reading of a target counts together. The second verification held that on six more:
a junction that `project.conf` reads for plugins or an include, a default target written as a pattern or through a junction
that stages this project, a bad `bga-source-kinds` raised, a path that an unknown source kind names, and a symlink in a
source. The random projects
had none of these; they now have the include and the patterns. Each point has a case.

The pull request's review (Codex) found two more: `elements/x.bst:y.bst` was not found, and a source plugin that keeps its repository under a key of its own was dropped
unsaid. A url is now looked for under every key of a source, submodules included, and a source that cannot be read is named.
`test_every_spelling_of_a_target_is_one_answer` holds 19 targets, existing and not, to one answer over each spelling (by name,
dotted, absolute, from inside and outside the project). It found a deleted file named from its own directory missing. The
same table with BuildStream 2.8.2 and with a snapshot differs on a link, and on a path that is a junction's whole checkout:
those answers say that no element of the graph is named, as before this row.

### Mutations verified red and reverted (29)

| # | mutation | failed (B1 to B24 of 49 cases, the rest of 50 to 70) |
|---|---|---|
| B1 | the fallback removed | 48 |
| B2, B3 | the users of a junction not fed; a junction counted as an element | 6; 14 |
| B4, B7 | the bound unsaid; said beside a refusal | 1; 11 |
| B5, B11 | what could not be read unsaid; a url with a variable unsaid | 4; 1 |
| B6 | `--target` ignored | 2 |
| B8, B10 | an alias not expanded; a declared source kind ignored | 3; 1 |
| B9, B13 | a url behind the junction unsaid; the `junction` object null | 4; 1 |
| B12, B14 | a link to a junction not followed; the options said twice | 4; 1 |
| B15 | a junction that `project.conf` reads given a bound | 6 |
| B16, B17, B18 | `*` crosses a directory; `**` does not; a set not read | 1 each |
| B19, B20 | a target through a junction to this project cut short; a stale default target dropped | 3; 1 |
| B21, B22 | the `bga-source-kinds` error raised; a cycle unread | 1 each |
| B23, B24, B25 | a url reading hides the path; `git@` no url; a symlink read as what it leads to | 1 each |
| B26, B27 | a url under another key of a source unread; a source that cannot be read unsaid | 1 each |
| B28, B29 | `elements/x.bst:y.bst` not read as `x.bst:y.bst`; a deleted file looked for from the root alone | 2 each |

### Deviation from the Required Fix

None.
