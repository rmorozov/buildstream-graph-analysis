# UX-2187: a junctioned element's jobserver decision and annotation keep its project

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** junction docs audit (2026-12-15) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_junctioned_decision_keeps_its_project.py`

## Motivation

The shim reads only `<element>` from `--dir buildstream/<project>/<element>`, so two places still
key a junctioned element by its short name after UX-1320 re-keyed Plane 2's processes:

1. `jobserver_decisions` rows carry `element: pkgs/zlib.bst`, `project: None`, and
   `bga/correlate.py`'s per-element join reads Plane 1's qualified uids against them. On the
   three-project stand-in under `--jobserver auto`, the shim wrote 12 decisions, every cmake
   element `joined` or `pinned`, and the report's Jobserver table read all 11 junctioned rows
   `unknown_kind`; the three `pkgs/zlib.bst` collapsed into one `held` row.
2. A `public: bga: jobserver-auth: off` annotation on the bottom project's `pkgs/zlib.bst` was
   silently dropped: `_claim_short_names` gives the short spelling to the top project's element,
   no row was forced, all three ran `fifo`, and `forced_auth_summary` said nothing.

## Decomposition

Input classes: a top-level element; one junction; nested; one relative name in three projects; an
annotation on each; a build-root override (no project in `--dir`); a capture with no project map.
Journey: `bga snapshot --jobserver auto`, the Jobserver table and the forced-auth summary.

## Required Fix

The shim records the build root it already reads from `--dir`; the host, which knows each element's
expanded `build-root` from the jobserver `bst show`, re-keys the decision rows it copies out and
resolves annotations by root. Decision v2 below; v1 (keyed by project) fell to two Highs in Attacks.

## Decision

v3 (v1 keyed by project fell to pass 1; v2's build-root keying held in pass 2, and v3 closes how it was written).

```text
Route:     one normalizer build_root_key(path) = "/".join(non-empty segments), no normpath, in
           tools/jobserver/shim_policy.py (shim by splice, tracer by import). The jobserver show reads
           every _cmd_targets target; each record's build-root from a YAML parse of its %{vars}
           (_parse_yaml_mapping) -> kinds.build_roots = {root: [full names]}. When the show produced a
           root, BST_TRACE_ELEMENT_AUTH_BY_ROOT is always set (tmp/, `{}` when empty); the flat env var
           only when it produced none; both popped at teardown. A root maps to a style only when every
           owner declares that style. Shim: by-root env set -> that table only (unreadable, null root,
           miss force nothing); unset -> the flat map. Command-line globs still match the shim spelling.
           qualify_decisions: every row gets dir_tag; a root one name owns sets element to it; shared ->
           element null, candidates [owners]; missing / non-string -> element null, candidates [],
           counted. Probe read by the shim spelling before the re-key. JobserverReads records invocations
           per raw-log name; report_block drops tokens of a name seen in two or more, counted.
           bga/cli.py 413-417 counts a pinned row's candidates as pinned.
Rejected:  a missing root left on its short name (joins the top-level namesake); `if map: set else: pop`
           (an empty table lets the flat map force both duplicates); nulling agreeing duplicates; held
           uniqueness over decision rows (a failed write hides a sandbox); a regex for build-root (quoted
           roots); normpath (bst passes `..` through on both sides). Own rows: kinds by root in the shim;
           Broker, proxy FIFOs, _make_probe_cache_path; held attribution through invocations.
Files:     tools/jobserver/shim_policy.py, tools/native_trace/bwrap_shim.py, tools/bst_native_build_tracer.py,
           tools/jobserver/ledger.py, bga/cli.py, tests/unit/test_a_junctioned_decision_keeps_its_project.py,
           docs/design/jobserver-protocol.md, docs/guides/jobserver.md
Size:      ~370 (shim_policy+shim ~18, tracer ~80, ledger ~6, cli ~3, guard ~250, docs ~10)
Guard:     tests/unit/test_a_junctioned_decision_keeps_its_project.py - v2's fixture plus a two-target
           command, duplicates as the only annotation, a quoted root, a `//./..` root, a failed decision
           write. No uniquely-rooted junctioned cmake element unknown_kind and no null row joins a uid; the
           bottom annotation forces only its own zlib; the summary names a null row `<dir_tag> (shared
           root)` / `(root not in show)`; globs match dir_tag; unforced skips pinned / no-inject /
           command_line; the shared-root warning prints a count; a shared-root pinned element is refused advice.
Mutation:  shim omits build_root; miss or unreadable table falls back to flat; empty table pops the env;
           missing root keeps its short name; show reads only the first target; shared root re-keyed to its
           first owner; agreeing duplicates unforced / disagreeing forced; regex for YAML; normpath in the
           normalizer; probe after re-key; summary skips null rows / globs on full names; held uniqueness
           from decision rows; cli drops candidates; kind_mismatch removed; live decisions file re-keyed.
Class:     product
Invariant: for every Plane 1 uid U built in a sandbox: its copied row is keyed U iff U alone owns its
           build-root in an all-targets show; no row is keyed to another uid and a null row joins none;
           U's annotation forces U's sandbox iff every owner of its root declares that style; U is credited
           held tokens only when its raw-log name appears in exactly one invocation; the live decisions file
           keeps the shim's element byte for byte. Caveat: for rows the shim wrote - a sandbox may relabel
           its row to another existing root (UX-1528, unchanged). Seeded walk: v2's plus the five shapes.
Proof:     "is this annotation mine?": the sandbox's own first --dir through build_root_key into the tmp/
           table, written once before bst starts, bound by no sandbox. "which uid is this row?":
           {root: [owners]} in host memory from the pre-build all-targets show. "is this held token U's?":
           the raw log's per-invocation names, which the hook writes per process.
Split:     one track, sonnet high; breaker pass 3 on v3 first; a new High in the keying itself means a
           different mechanism, not v4 (UX-1905).
Question:  none
```

Amendments after pass 3 (no new High; each repaired inside the build-root mechanism):

- The key is the element's **work directory**, not its build-root: `cwd` when its `%{vars}` has one
  (script elements), else `build-root` + `/` + `command-subdir` when set, else `build-root`; all
  through `build_root_key`. Ownership is computed over every claim; a key claimed twice is shared; a
  `cwd` that normalizes to empty claims nothing.
- Held tokens: name N is credited to uid N only when its single invocation's qualified row is keyed N,
  never when another full name in the show has N as its short name.
- A show that produced no roots (a wrapper command, a failed show) leaves every row untouched and
  marks the copy `qualified: false`; the Invariant holds when the show produced roots.
- Accepted: a pinned shared-root row refuses advice to every owner; a pinned row with a missing root
  refuses none.

## Attacks

Design pass 1 (on Decision v1) (breaker, 2026-12-15, base 336d4d30; scripts r1-r10 kept outside the tree). Two new Highs:

1. **High, reproduced** - an ambiguous project re-keys to `project/rel`, which is a top-level element's
   name (`elements/acme-base/pkgs/zlib.bst`); both junctioned rows read `unknown_kind` and the top one
   takes either decision by completion order. Ambiguity must be per `(project, rel)`, a re-keyed name
   must be one of the show's full names, an ambiguous row keeps the shim's spelling and is counted.
2. **High, reproduced** - the flat map still forces every element of a relative name (top annotates,
   or the first junction claimant annotates). With a known project the shim reads the by-project table
   only; an unreadable table forces nothing, no fallback.
3. Medium, reproduced - under a `build-root` override `(project, rel)` from `--dir` names the wrong
   element; alternative: key by the expanded `%{vars}` `build-root` string itself (covers 1, 5, 6, 7).
4. Medium, reproduced - `forced_auth_summary` reads the live short-name file, globs would miss full
   names, and pinned / no-inject rows carry no `forced_by`.
5. Medium, reproduced - freedesktop-sdk's `build-root: /buildstream-build` gives no project: count it,
   warn that an annotation cannot apply.
6. Medium, reasoned - `junctions: duplicates`, two versions of one project with different styles.
7. Medium, reproduced - the top project's own name junctioned again renames top-level rows.
8. Medium, reproduced - `BST_TRACE_ELEMENT_KINDS` stays short-keyed: a re-keyed row can carry another
   project's kind.
9. Medium, reproduced - held tokens stay short-keyed and move onto the top element.
10. Medium, reproduced - the probe lookup must use the shim's spelling.
11-15. Low - forged non-string `element`/`project` crash the copy; a rewritten `project`; the new env
   var popped in both branches; the guard fixture needs a junction named unlike its project, a
   subdirectory junction, a nested prefix, a project named like a directory; no map gives a counted reason.

Design pass 2 (on Decision v2, real bst 2.8.2 argv and show; scripts r11-r15). The build-root keying held:
`--dir` is the override string minus its leading slash in all 6 cases tried, `%{vars}` expands per
junctioned element. Two new Highs, both gaps in how v2 is written, so the lane went back (UX-1905):

1. **High, reproduced** - a root missing from the show (`bst build pkgs/zlib.bst j.bst:pkgs/zlib.bst`:
   `_cmd_target` passes only the first target) leaves the row on its short name, which joins the
   top-level namesake. A missing root must null `element` like a shared one; the show takes every target.
2. **High, reproduced** - an empty by-root table (`duplicates` the only annotation) under the existing
   `if map: set else: pop` pattern unsets the env var, and the shim's flat map forces both duplicates.
   Set the env var whenever the show produced roots, `{}` when empty.
3. Medium - the summary's `if row.get("element")` drops null rows; command-line globs still force
   shared-root sandboxes, so "forces nothing" means annotations only.
4. Medium - a failed decision write hides a sandbox from "rows that ran": test spelling uniqueness on
   the raw log's per-invocation names, which the held tokens come from.
5-10. Low - `%{vars}` quotes some build-roots (parse with YAML); one shared normalizer, no normpath;
   a shared-root pinned element loses its max-jobs refusal (cli 413-417); a forged root caveat in the
   Invariant; identical duplicates nulled even with equal styles; the shared-root warning prints a count.

Design pass 3 (on Decision v3; real bst 2.8.2 on `manual`, `script`, `compose`, `command-subdir`). No new
High; all ten pass-2 findings closed. Medium: a `command-subdir` element's `--dir` is
`build-root/<subdir>` (row nulled, annotation lost); a `script` element's `--dir` is its `cwd`, which can
name another element's build-root (wrong uid); a held name unique in the raw log can still be a
junctioned element whose top-level namesake has a fetch task; a show with no roots would null every
row. Low: counting a pinned row's candidates over-refuses. All folded in as the amendments above.

## Out of Scope

A `--jobserver-auth-override` glob syntax that names a project.

## Acceptance Test

On the stand-in under `--jobserver auto`, the Jobserver table reads no junctioned cmake element
`unknown_kind`, and the bottom project's annotation forces only its own `pkgs/zlib.bst` (container).

## Outcome (round 221, 2026-12-15)

**Gap measured.** `make-acme.sh` stand-in, bst 2.8.2, fresh `XDG_CACHE_HOME`, at `1aeaf7739`:
`bga snapshot --jobserver auto -- bst build pkgs/zlib.bst junctions/platform.bst:pkgs/zlib.bst
junctions/platform.bst:junctions/base.bst:pkgs/zlib.bst groups/all.bst` read 11 junctioned rows `unknown_kind`,
every cmake one included, one `pkgs/zlib.bst held` row for three elements, and no forced-auth line: the bottom
project's `jobserver-auth: off` was dropped.

**Close measured.** Same command at `d29c79c36` (verifier, sonnet):

```text
Jobserver auth: junctions/platform.bst:junctions/base.bst:pkgs/zlib.bst forced to off by its public: annotation
all three zlib rows `yes`; every junctioned cmake element held, yes or pinned; unknown_kind only on import/stack
plane2.json: 12 decision rows, each with dir_tag; jobserver_tokens_withheld: 1 (pkgs/zlib.bst, 3 invocations)
tests/unit/test_a_junctioned_decision_keeps_its_project.py: 47 passed; 16 jobserver/ledger files: 985 passed
```

| Mutations | Red |
|---|---|
| implementer's 22 (shim omits `build_root`, by-root miss falls to the flat map, empty table pops the env, missing root keeps its short name, show reads one target, shared root to its first owner, YAML -> regex, `command-subdir`/`cwd` dropped, teardown pop removed, ...) | each |
| breaker pass 1: F1 credit on a failed read, F2 reused pid, F3 no-work-dir annotation dropped, F4 rootless as missing, F5 forged `candidates`/`dir_tag` kept | each |
| breaker pass 2-3: alias filter dropped, top-level twin silenced, no-roots strip dropped, raw `dir_tag` in the glob read | each |
| verifier: credit skipped (22), summary's `no_inject` (26) / `build_roots` (28) / filtered map, copy-out's roots and kinds (27), names onto one element kept by order | each |
| `report_block`'s `"held_invocations"` literal on the capture's main path set to `None` (23) | survives: only a real capture reaches it; the close above read it live |

Deviation: production grew ~246 lines against the Decision's ~120 (`dev_sizes` cells adopted with reason UX-2187).
Rows marked `qualified: false` (no roots from the show) still credit held tokens by the shim's spelling, the pre-fix
behaviour; nothing says so on that path. Still keyed by short spelling, outside this row: the Broker, proxy FIFOs,
`_make_probe_cache_path` and admission waits (named in the round document's next-round list).
