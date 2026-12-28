# UX-1800: no element carries how often its key changes, so blast is priced as if every element changed equally often

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's element-splitting thread, 2026-12-05 ([graph-narrowing.md](../../design/graph-narrowing.md); prototype in /mnt/project-files/element-splitting-2026-12-05/) | **Serves:** R3, R8 | **Topic:** analysis | **Area:** bga | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_commits_rekeyed_set_is_read_from_the_project.py`

## Motivation

`bga blast` and `exposure` (`UX-1578`) rank by how far a change reaches, never by how often one comes. On freedesktop-sdk's last year the widest-reaching elements were not the costly ones: interface elements re-keyed half the project in 13 of 226 such commits, build tools in 137 (Direction 21). The prototype `churn.py` replays a project's git log per commit: each changed file maps to the elements whose key it feeds (the `.bst`, its `(@)` includes, its `local` and `patch` paths), and the commit re-keys the union of their trigger sets. On fdsdk `cc867253` since 2025-12-05: 2,610 non-merge commits read, 12 tree-wide set apart, 2,598 replayed, 2,488 keying at least one element, 226 re-keying at least half of 1,102 elements, 454,547 re-keyed builds. Its first draft dropped `(>)` list directives and read `cmake-stage1`'s blast as 0 instead of 757.

## Decomposition

Surfaces: a new history reader in `bga/` beside `bga/sources.py`; the file-to-element map from `tools.bst_extract_run.build_source_inventory` plus the include files it does not cover; `compute_rebuild_triggers` (`bga/graph/edg.py`); a `bga` subcommand or a `blast` flag, the architect's call. Input classes: a `.bst` edit; an `(@)` include shared by several elements; `(>)`, `(<)`, `(=)` list directives; a `(?)` conditional on the target arch; a `local` or `patch` path; a tree-wide commit (`project.conf`, or over 400 files); a merge commit.

## Decision

Shaped 2026-12-22 by the architect against BuildStream 2.8.2's own keys (`bst show` at sampled commits and their parents).

Route:     New subcommand `bga churn [PROJECT] [--since DATE|REV] [--diff RANGE|-] [--target E]... [--option NAME VALUE]... [-f] [-o]`, contract `churn/v1`; `UX-1801` adds only `--run`. The graph is always a static YAML read of the checkout; the output says "today's graph, read from the .bst files", HEAD, the resolved options, and every unreadable include or condition by name.
Reader:    `bga/project_graph.py` composes as BuildStream does: true `(?)` branches, then `(@)` under the node (nested, any mapping), then `(<)` `(>)` `(=)`, for depends and sources. Option defaults come from `project.conf`, `arch` from the host, `--option` overrides; a condition it cannot evaluate takes the branch and is named. Reuses `discover_element_names`, `element_path`, `read_element_yaml` (copied, it is memoised), `resources_from_element` on the composed node, `_resolve_symlinked`, `declared_default_targets`. `patch_queue` joins `KEYING_BY_KIND` as content.
Junctions: junction and link kinds leave the population and the target list. `x.bst:y` keys its consumer by x's file; when x locally stages this project's element path, also by this project's y.
History:   `git log --no-merges --no-renames --name-only -z --relative`. A bare `--since` date is T00:00:00Z, a revision is REV..HEAD, the default is 365 days before HEAD's commit date; the resolved instant is printed. Counted and printed: merges skipped, commits outside the project, commits keying nothing, commits touching a path gone today, not judged by reason. A shallow boundary commit is dropped and the window says it is truncated.
Not judged: `project.conf`, its `(@)` closure, `project.refs`, `junction.refs`, or over 400 files (history only).
Diff:      RANGE goes to `git diff` (a leading `-` is rejected), `-` reads paths on stdin. stdout is one element per line, sorted; all else goes to stderr. Not judged prints the whole population and says so (`judged: false`). An empty answer prints nothing; docs show `| xargs -r bst build`. A RANGE not ending at HEAD is named.
Per commit: `landings[]` carries keyed elements, re-keyed count and widest element; the full set of one commit is `--diff SHA^!`. Masks stay in memory for `UX-1801`.
Cost:      `compute_rekeyed(graph)` in edg.py beside `compute_rebuild_triggers`: rekey[u] = build successors | OR over successors rekey[s], as ReachabilitySets. Files resolve by walking parent directories in a dict, never by scanning owners.
Rejected:  a `blast` flag (TARGET is required, blast/v2 answers one target); `bst show` as source (needs plugins, and the static read matched it); inverting the triggers (decodes every closure); expanding `build_source_inventory` (reads uncomposed YAML).
Files:     bga/project_graph.py, bga/churn.py, bga/cli.py, bga/schemas.py, bga/sources.py, bga/graph/edg.py, tests/unit/test_a_commits_rekeyed_set_is_read_from_the_project.py, tests/unit/test_every_emitted_contract_is_answerable.py, tests/unit/test_every_number_says_what_it_is.py, tests/unit/test_help_is_short.py, tests/installed_command_sweep.py, tests/quality_reference.json, docs/guides/cli.md, docs/guides/json-contracts.md, docs/guides/graph-owner.md, docs/README.md, docs/design/architecture.md, docs/design/graph-narrowing.md, docs/design/directions.md, docs/contributing/fixing-guide.md, docs/spec/specification.md, CHANGELOG.md
Size:      600
Guard:     tests/unit/test_a_commits_rekeyed_set_is_read_from_the_project.py - a git project built in tmp_path; expected sets written by hand; `compute_rekeyed` equals `bst_rebuild_set.rebuild_set` on every element
Mutation:  ignore `(>)` in depends; ignore it in sources; take the false `(?)` branch; skip a nested include; drop patch_queue; judge a project include; drop the self-junction edge; count junctions; print an empty list when not judged; drop the merge count; drop `--relative`. Each reddens its own test
Class:     product
Invariant: none, no shared state
Split:     one track
Question:  none

## Required Fix

Given a project checkout and a revision window, publish per element: commits that touched its key directly, commits that re-keyed it through the trigger rule, and the window's length; and per commit: the elements it re-keyed. Tree-wide commits are counted and set apart, never dropped silently. The graph is today's, applied to the window, and the output says so. The same map run on one diff prints its re-keyed set as a target list, so a review build can resolve and build only that set (the per-invocation tax of Direction 21).

## Out of Scope

Per-commit graph reconstruction (the graph as of each commit). Durations, which `UX-1801` joins. Mapping upstream source repositories' history, which `UX-1804` reads.

## Acceptance Test

*Amended 2026-12-22: the filed figures (12, 2,598, 2,488, 1,102, 454,547) carried prototype defects, measured against BuildStream's keys; steps below.*

On fdsdk at `cc867253`, `--since 2025-12-05T08:00:00Z`, x86_64: 2,610 non-merge commits read, 36 not judged, 2,574 replayed, 2,390 keying an element, 226 re-keying at least half (547) of 1,094 elements, 443,985 re-keyed builds, `components/_private/cmake-stage1.bst` reaches 757. No CI test holds these; the Outcome pastes the command.

| From 454,547 | Builds |
|---|---|
| 8 `junction` elements leave the population: they stage most of the tree and never build | -12,196 |
| `sources: {(>): ...}` was dropped: `files/linux/fdsdk-config.sh` moved 49 keys in bst, 0 in the prototype | +1,650 |
| `project.conf`'s own includes are not judged: an edit to `include/flags.yml` moved 1,069 keys, 0 predicted | -608 |
| `x.bst:y` where x stages this project follows this project's y | +584 |
| a junction's `.bst` keys its consumers | +8 |
| a plugin junction's `.bst` or a local plugin is not judged: 11 more commits set apart, none of which keyed an element | 0 |

A committed three-commit fixture project in `tests/unit/` holds an include shared by two elements and a `(>)` list; a mutation that ignores `(>)` reddens it, and the fixture's last diff prints the two sharing elements and their trigger set as its target list.

## Outcome

**Gap.** At `aeaa62979` there is no command: `bga churn .` answers
`bga: error: argument COMMAND: invalid choice: 'churn'`.

**Close.** fdsdk at `cc867253`, a clone, wall 1.4 s on 4 cores (lines cut):

```text
$ bga churn fdsdk --since 2025-12-05T08:00:00Z
2,390 of 2,574 replayed commits since 2025-12-05T08:00:00Z re-keyed an element; 226 re-keyed at least 547 of 1,094 elements.
443,985 element builds re-keyed over 364 days. An upper bound per file: a comment-only edit counts.
Window: 2025-12-05T08:00:00Z to HEAD (2026-12-04T11:48:20Z).
Commits: 2,610 non-merge read, 313 merges skipped; 36 not judged (a local plugin 1, a plugin junction 11, an include of project.conf 14, project.conf 10).
Replayed: 0 outside the project, 184 keyed nothing; 156 touched a path gone today.
Unreadable include ostree-config.yml: is not a file here (included by elements/vm/config/ostree.bst)
Unreadable include secure-version.yml: is not a file here (included by elements/vm/minimal-secure/usr-image.bst)
commits edited   reach commits re-keyed  element
            17     757              129  components/_private/cmake-stage1.bst
```

Against BuildStream 2.8.2's full keys, `--diff PARENT..COMMIT` with the
commit checked out, over the 21 sampled pairs whose keys exist (10 more
failed in `bst show`): **missed 0**. 13 pairs match exactly; 6 name one
element more (`kernel-conf-utils/compare.bst`, whose `bst` key is `????`);
2 changed `project.conf` or its include, moved no key and list all 1,094.

The landings' widest elements, classed by the prototype's names, give build
tools 39.2%, libraries 52.1%, toolchain 4.9%, interface 3.8% of 443,985.

Added past the Decision, each guarded: a junction staging a subproject of its
own keys its consumers by those paths; `overrides:` targets key them too; a
`link` passes its target's key on; anchors, over-deep YAML, paths outside the
project and NUL bytes are refused by name.

**Mutations**, each against the whole guard (61 cells, the last against 62); all red.

| mutation | red | mutation | red |
|---|---|---|---|
| ignore `(>)` in depends | 4 | ignore `(>)` in sources | 2 |
| ignore `(>)` onto a list | 8 | take the false `(?)` branch | 2 |
| skip a nested include | 4 | drop `patch_queue` | 1 |
| judge a project include | 1 | drop the self-junction edge | 2 |
| count junctions | 9 | empty list when not judged | 1 |
| drop the merge count | 1 | drop `--relative` (log) | 7 |
| drop `--relative` (diff) | 21 | runtime edges re-key | 9 |
| `eval` a condition | 2 | allow anchors | 1 |
| no depth cap | 1 | read outside the project | 1 |
| no cycle refusal | 1 | keep the shallow boundary | 1 |
| accept a `-` range | 1 | never name a range end | 1 |
| no gone-path count | 1 | ignore `--target` | 2 |
| own no junction paths | 1 | no override edge | 1 |
| no include through a junction | 1 | junction include keys no `.bst` | 1 |
| symlinks not followed | 1 | ignore default targets | 1 |
| non-mapping `defaults` | 1 | non-mapping `variables` | 1 |
| a date as an option default | 1 | NUL reaches `realpath` | 1 |
| NUL path owned | 2 | NUL source kept | 1 |
| raw names on stdout | 1 | drop the kept masks | 1 |
| stdin read as strict UTF-8 | 1 | | |

**After two verifiers**, each cell red without its fix; the 21 pairs still miss 0.

| mutation | red | mutation | red | mutation | red |
|---|---|---|---|---|---|
| merge spec as is | 1 | root spec as is | 1 | `element_path` unset | 85 |
| mapping include stringified | 1 | plugins judged | 3 | junction sources not plugin | 1 |
| default `elements` | 1 | nested project walked | 2 | junction include unread | 1 |
| its nested include at root | 1 | quoted path as is | 1 | prefix kept | 1 |
| unmatched uncounted | 1 | symlink unfollowed | 1 | conf include unresolved | 1 |
| `--max-age` | 2 | no filter for old git | 1 | failed git as no checkout | 1 |
| `_REFS` empty | 2 | include order | 1 | `WINDOW_DAYS` | 1 |
| `>` for `>=` | 1 | `(<)` onto `(<)` | 1 | absolute stdin | 1 |
| arch first listed | 1 | `reach` unmasked | 1 | `MAX_FILES` 10**9, `>=` | 1, 1 |
Left: stdout to `/dev/full` and a closed stdin still raise, as elsewhere. The
second pass's three (a `link` to a plugin junction, a junction's own options,
a two-way stdin path) are in `UX-1801`'s table.

**Deviation.** 1,200 lines against the Decision's 600: plugin origins, links and the input refusals were not in it.
The shared `element_path` default is wrong for every other caller: `UX-2510`. A closed or full stdout still raises.
**Codex** (r5016881053): `bga-source-kinds` set in a `project.conf` include is read, and an unmapped kind keys a `path` the project holds; two mutations, 1 red each.
