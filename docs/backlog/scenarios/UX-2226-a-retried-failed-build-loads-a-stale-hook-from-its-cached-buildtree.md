# UX-2226: a retried failed build loads a stale hook from its cached buildtree

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2225 | **Found by:** Ruslan, 2026-12-16: every sandbox of a retried failed build failed on `GLIBC_2.38` from `/tmp/.bst-native-trace/hook.so` under a correct prebuilt wheel; `bst artifact delete` cleared it | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_replayed_failure_is_named_as_an_earlier_builds.py

## Motivation

The bind at `/tmp/.bst-native-trace` is read-write and inside the sandbox root. A failed build's cached buildtree,
taken on retry, carried an older capture's host-compiled hook to that path, and the loader read it instead of this
capture's neutral one. Which BuildStream path stages it ahead of (or instead of) the bind is not yet measured.

## Decomposition

surfaces: the shim's bind arguments, the capture's preflight
guards: input classes - a fresh build, a retried failed build with a cached buildtree, a workspace build
gap: nothing checks that the hook a sandbox loads is the one staged
track: judgement: the staging order inside buildbox-run is unmeasured

## Decision

The session's, 2026-12-20, on main 5e09bdf53 (round 235, lane F), after the 2.8.0 retry in the Verification Log.

```text
Route:     the owner's stale `GLIBC_2.38` reads as a replayed cached failure: bst without `--retry-failed` reprints
           an earlier build's log and runs no sandbox. bst's Pipeline header states each element's cache state at
           session start; an element it lists as `failed` and that then ends in FAILURE is a replay (a fresh build
           lists it `waiting` or `buildable`). The Plane 1 converter reads that word beside the targets;
           `build_outcome.replayed_failures` lists those elements (always written, [] when none), and the report's
           failure headline names them first: "<element>'s failure was replayed from BuildStream's cache: it is an
           earlier build's error and no sandbox ran for it under this capture; `bst build --retry-failed` reruns it".
Rejected:  the START log name's date (a replay writes a new log named at replay time, 112930 for a session started
           11:29:30; the earlier date survives only nested inside the cache file); a nonce in the bind beside the
           hook, or the hook refusing a foreign bind (the hook is never loaded: no sandbox runs); Plane 2's "no
           sandbox ran" (absent under `--no-hook` and in a Plane-1-only extract).
Invariant: none
Files:     tools/bst_log_to_chrome_trace.py (the header's per-element state); tools/chrome_trace_to_bga_trace.py
           (`replayed_failures`); tools/bst_extract_run.py (`build_outcome`); bga/ingest/models.py;
           bga/disclosure.py (the new `build_outcome` key's class); bga/findings.py (`_run_blocking_findings`);
           bga/report/text.py; tests/unit/test_a_replayed_failure_is_named_as_an_earlier_builds.py
Proof:     the header is printed once, before any task runs, from each element's state at load; `failed` there means
           a cached failure bst will not rebuild without `--retry-failed` (measured: `failed` on the replay,
           `waiting` on the fresh failure, `buildable` under `--retry-failed`, 2.8.0 logs in the Verification Log).
Size:      120
Guard:     the converter on a 2.8.0-shaped log whose header lists `failed ... fail.bst` and whose fail.bst task ends in
           FAILURE lists it in `replayed_failures` and the headline says "replayed"; the same log with the header
           word `waiting` (and with `buildable`) lists none.
Mutation:  the `failed` word ignored lists nothing for the replay; dropping the field reds the headline test.
```

## Required Fix

Reproduce on bst-examples with a failing element built twice under two captures, find what places the stale file,
and either keep the bind's contents out of the buildtree or have the hook refuse a bind that is not this capture's
(a nonce in the bind beside the hook).

## Out of Scope

BuildStream's own buildtree caching policy.

## Acceptance Test

A failed element built under a source-wheel capture, then retried under a prebuilt one, loads the prebuilt hook, or
the capture stops naming the stale file (container).

## Verification Log

Round 229, 2026-12-18, BuildStream 2.8.2 + buildstream-plugins 2.8.0, bwrap 0.9 (Ubuntu 24.04), main `3f39e7b1`. A
failing `manual` element on a static busybox runtime prints the bind's hook; capture 1 compiles plain, capture 2 with
`CC` adding `-DHOOK_PID_ONLY` (another binary). No class reproduced the stale hook:

```text
fresh build             capture 1   hook.so 36464 B  42467ee8...  bind .bga/tmp/trace-aqk4ocmh/bind
--retry-failed          capture 2   hook.so 36296 B  9f96d675...  bind .bga/tmp/trace-<new>/bind   (the new hook)
workspace, retried      capture 1   36464 B;  capture 2 "Incremental build", 36296 B                (the new hook)
$ find ~/.cache/buildstream/cas -type f \( -size 36464c -o -size 36296c \)                        (nothing)
$ bst shell --build --use-buildtree fail.bst -- ls -la /tmp /tmp/.bst-native-trace
ls: /tmp/.bst-native-trace: No such file or directory                                       (/tmp is a tmpfs)
```

BuildStream caches a failed build's whole sandbox root (`element.py`, `buildrootvdir = sandbox_vroot`) and stages it
only for `bst shell --use-buildtree`; an incremental workspace build imports the build-root alone. The CAS never held
either hook's bytes. UX-2225's Outcome reads Ruslan's error text as a hook linked against libc: a capture-time compile
or a pre-0.7.1 prebuilt. Open: the capture's own line on that run ("Using the wheel's prebuilt trace hook" or
"Compiling the trace hook"), its bga version, and the exact retry command.

Round 235, 2026-12-20, BuildStream **2.8.0** + buildstream-plugins 2.8.0 (the owner's version), same failing element,
capture 1 `cc` (40632 B, 21710463c066), capture 2 `CC="cc -DHOOK_PID_ONLY"` (40472 B, c397060525c9). 2.8.2 matched
every class. One class shows a stale hook, and it is not a load:

```text
fresh build, capture 1        HOOK 40632 21710463c066  bind .bga/tmp/trace-fxlyb7wh/bind
bst build (no flag), cap 2    HOOK 40632 21710463c066  bind trace-fxlyb7wh (capture 1's)  "processed 0, skipped 1, failed 1"
bst build --retry-failed      HOOK 40472 c397060525c9  bind trace-5i9d6ql6 (new)
workspace, cap 1 then cap 2   40632, then 40472 (new) twice
bst shell --build --use-buildtree   /tmp is an empty tmpfs; /tmp/.bst-native-trace: No such file or directory
find <cache> -type f -size 40632c -o -size 40472c   0 files
```

The no-flag run started no sandbox (its `--argv-log` was never written): bst printed `failed <key> fail.bst` in its
targets and replayed the cached failure into a new log named at replay time (`b7650ea4-build.20261220-112930.log`, session
11:29:30; capture 1's own log is `-112924`). Every sandbox's argv is `--bind <staged root> /`, then `--tmpfs /tmp`, then the shim's fresh per-capture
bind, so no root or buildtree content can sit under the hook's path. 2.8.0 and 2.8.2 differ in CAS name checks,
`_filebaseddirectory.py`, `_sandboxbuildboxrun.py`'s action-result read and `_artifact.py`'s size; nothing touches
buildtree staging, failed-build caching or `/tmp`. `bst artifact delete` clearing the error fits a replay: it deletes
the cached failure.

Owner's run, confirmed 2026-12-20 19:01Z: the retry was a plain `bst build`, without `--retry-failed` - the replay
class above, not a stale load.

## Outcome (round 235, 2026-12-20) — 🟢 Done

**Premise:** falsified — the stale hook is not loaded: bst without `--retry-failed` replays the cached failure and runs no
sandbox (Verification Log, 2.8.0). The Acceptance Test's first clause has nothing to reproduce; the second ("the capture stops
naming the stale file") is met as the report naming the replay.

### The gap, measured

```text
$ git grep -c replayed_failures 5e09bdf53 -- bga tools | wc -l
0
$ extract_run on the three real 2.8.0 logs (/tmp/claude-0/ux2226/arm280/, graph stubbed), build_outcome before: no such key
```

No producer or report read the Pipeline header's `failed` state, so a replayed cached error read as THIS BUILD FAILED.

### After

```text
c1       (fresh failure, header `waiting`)   failed_elements ['fail.bst']  replayed_failures []
c2noflag (no flag, header `failed`)          failed_elements ['fail.bst']  replayed_failures ['fail.bst']
c2retry  (--retry-failed, `buildable`)       failed_elements ['fail.bst']  replayed_failures []
$ python3 -m pytest -q tests/unit/test_a_replayed_failure_is_named_as_an_earlier_builds.py
5 passed
```

`build_outcome.replayed_failures` is always written; the failure headline, the Key Findings entry and the text report's
"DID NOT FINISH" block lead with "<element>'s failure was replayed from BuildStream's cache ... `bst build --retry-failed`
reruns it". `bga/disclosure.py` carries the key as class A; no JSON schema or Part 32 text names `build_outcome` keys.

### Mutations verified red and reverted (13)

| # | mutation | reddened |
|---|---|---|
| A1 | header `failed` word ignored (`bst_log_to_chrome_trace.py`) | 4 failed, 3 passed |
| A2 | `replayed_failures` dropped from `build_outcome` (`bst_extract_run.py`) | 6 failed, 1 passed |
| A3 | every failure called a replay (`bst_extract_run.py`) | 4 failed, 3 passed |
| A4 | headline lead dropped (`findings.py`) | 3 failed, 4 passed |
| A5 | text-report line dropped (`report/text.py`) | 2 failed, 5 passed |
| A6 | analyzer violation loses the field (`analyzer.py`) | 3 failed, 4 passed |
| A7 | singular branch forced for several (`replayed_failure.py`) | 1 failed, 6 passed |
| A8 | cap of 3 widened to 4 | 1 failed, 6 passed |
| A9 | the ", ..." past the cap dropped | 1 failed, 6 passed |
| A10 | a junction name cut at its colon | 1 failed, 6 passed |
| A11 | the header regex without its trailing `\s*` (guard audit: real logs) | 2 failed, 5 passed; the self-written header guard: 7 passed |
| A12 | the header's `failed` word ignored, on the real logs | 4 failed, 3 passed |
| A13 | `c2noflag.txt`'s header word `failed` -> `waiting` | 2 failed, 5 passed |

All thirteen discriminate; each reverted from a copy and re-run green (7 passed). Guard audit: the single-element cases
read `tests/fixtures/replayed_failure_280/{c1,c2noflag,c2retry}.txt`, bst 2.8.0's own logs cut from the capture console
(`/tmp/claude-0/ux2226/arm280/log-*.txt`; paths to `/work`, keys and hook shas to repeated digits, trailing spaces kept);
the five-element case (four replays, one `junction.bst:sub/x.bst`) and the single-junction case stay synthetic.

`dev_sizes.py --check` was red on the first commit (10 grown cells); the sentence moved to `bga/replayed_failure.py`
(findings.py +2 lines, models.py 0) and the 8 cells left are adopted by hand in `tests/quality_reference.json`
(file_lines: analyzer 2911, disclosure 958, findings 3798, text 2101, bst_extract_run 1364, bst_log_to_chrome_trace 950;
longest_function: bst_extract_run 403, bst_log_to_chrome_trace 134), plus the new file's row.

### Deviation from the Required Fix

The Required Fix (find what stages the stale file) was replaced by the Decision's replay detection; the log-name rule it
first named was rejected by the real logs (a replay's START name is dated at replay time, 112930).
