# UX-3360: a shared `build-root` shares one make version between every element

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** `UX-3064`'s design, round 295, 2026-12-24, pre-existing | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_each_sandbox_answers_for_its_own_make.py`

## Motivation

The shim keeps `make --version` per element in `make_probe-<element>.json`. Under a project-wide `build-root`, as freedesktop-sdk's
`/buildstream-build`, `extract_element_name` answers `buildstream-build` for all of them, so the first sandbox's make answers for the
rest of the capture: a bootstrap stage's 4.3 gives a 4.4.1 element the fd pair, and a 4.4.1 gives a 4.3 the path.
`UX-3064` keeps no answer there for ninja and for a wheel. make's file stayed, because the tracer reads it back for each row's
`sandbox_make` and `auth_style`; a wheel after a 4.3 there is reported "scrubbed to recipe -jN" while it holds the path.

## Decomposition

surfaces: `_probe_cache` in `tools/native_trace/bwrap_shim.py`; `write_decisions_with_sandbox_make` and `lto_preflight_warnings` in `tools/bst_native_build_tracer.py`
inputs: a shared root with two makes; the default layout; `x/y.bst` beside `x_y.bst`; one name in two projects
journey: turn the jobserver on for a project with its own `build-root`
gap: one file name stands for every sandbox
track: judgement

## Decision

`Route:` make's answer is kept in the shim's own process and in its decision row, and in no file.

- One shim process runs one sandbox. `probe_make` fills a dict that `main` makes; the second reader in that process (the auth's narrowing after
  the style's) takes it from there. A probe that timed out is not kept and is asked again, as today.
- The decision row is written after the argv is built and before the exec, not before the probe. It carries `sandbox_make`, the version's first
  line, and `auth_style`, `style_for_make_version` of the whole text, only where make answered: the make's own style, not the auth a forced element got. A sandbox whose shim fails before the exec has no row.
- The tracer reads both from the row: `write_decisions_with_sandbox_make` copies them, `lto_preflight_warnings` warns on `auth_style: fd`. Neither
  takes the FIFO's path any more. `_make_probe_cache_path` and `_read_make_probe` go.
- `lto_preflight_warnings` says each line once, not each element once: under a shared root one name stands for many elements, and a cmake's note
  would hide a cargo's warning. It says nothing of a forced row, or of a capture that injects nothing: neither was scrubbed.
- A tool's version in another charset is read with `errors="replace"`; it was a traceback, and the build failed on it.

ninja keeps its file per build root (`UX-3064`): nothing outside the shim reads it.
`Rejected:` a file per build root for make, as ninja has: a shared root still has none, so the tracer would still need the row. A second row after
the probe: two rows for one sandbox, and the broker counts rows. The probe moved ahead of the row: it would repeat the two conditions that decide
whether to probe at all.
`Files:` `tools/native_trace/bwrap_shim.py`, `tools/jobserver/shim_policy.py`, `tools/bst_native_build_tracer.py`, the tests that wrote the file,
`tests/unit/test_each_sandbox_answers_for_its_own_make.py`
`Guard:` `tests/unit/test_each_sandbox_answers_for_its_own_make.py`: two sandboxes over a stand-in bwrap, their rows copied out by the tracer
`Mutation:` keep the answer in one file; write the row before the probe; read the style off a constant; warn once per element
`Class:` product
`Invariant:` one sandbox's make never answers for another; a row names a make only if that sandbox's own answered; one row per sandbox, on the log
before its `bwrap` runs
`Proof:` the row of each sandbox and the auth in its environment, in both orders, under one build root

## Attacks

- Medium: the memory gate counts a sandbox by its row, so one whose make probe is running is not counted, up to 10 s at two timeouts.
  Accepted: a probe is one `bwrap ... make --version`, nothing of the sandbox runs yet, and ninja's probe already stands before the row.
- Medium, pre-existing: a make that prints another charset ended the build. Fixed.
- Medium, pre-existing: a forced auth was reported as scrubbed. Fixed.
- Medium: a row written only where something is injected would lose the rest. Holds; guarded with `BST_TRACE_NO_INJECT`.
- Low: a forced style and the row's `auth_style` differ. Stated above.

The code pass and the verifier, on the built head: nothing in this row's code above Low. 16 and 80 concurrent sandboxes under one root, two makes: the
base handed 9 of 16 the wrong auth, the branch none. The Lows are in the round document; one unguarded claim, the capture that injects nothing, has its test now.

## Required Fix

The shim writes the version it read on its own decision row, the tracer reads it there, and no answer is kept where no element is named.

## Out of Scope

Naming the element under a shared root.

## Acceptance Test

Two sandboxes at `/buildstream-build`, make 4.3 then 4.4.1, each get their own style and each row its own `sandbox_make`; the reverse
order too. Sharing the file reddens it.

## Outcome (session, 2026-12-24)

**Premise:** held. [`shared_root.py`](../../audits/data/round-305-shared-root/shared_root.py), bubblewrap 0.9.0, both sandboxes at `/buildstream-build`, `JOBS=-j4`; the same under either host style:

```text
                          handed, base     branch           sandbox_make on the rows, base   branch
make 4.3, then 4.4.1      none, none       none, path       4.3, 4.3                         4.3, 4.4.1
make 4.4.1, then 4.3      path, path       path, none       4.4.1, 4.4.1                     4.4.1, 4.3
```

make 4.3 stops on a path it is handed, so the base's second row is a failed build. `none` is the scrub of `UX-878`: the recipe's own `-j4` stands.

### Mutations verified red and reverted (11)

| mutation | failed |
|---|---|
| one file for every sandbox | 20 |
| write the row before the probe | 21 |
| write no row | 24 |
| keep no answer in the process | 22 |
| read the style off a constant | 18 |
| put the whole banner on the row | 21 |
| no row where nothing is injected | 1 |
| read the version strictly | 1 |
| warn once per element | 2 |
| call a forced row scrubbed | 1 |
| warn where nothing is injected | 1 |

### Deviation from the Required Fix

No answer is kept anywhere, named element or not: one shim process is one sandbox, so a file had no second reader left.
