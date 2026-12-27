# Capturing a real third-party project

Every capture `bga` had ever been measured against, up to round 5, was
produced by a build this repository wrote itself. Round 5 pointed the
*structural* plane at a real project's graph for the first time
(`freedesktop-sdk`) and found `UX-52` immediately, because a real project
mixes `runtime` and `build` dependencies and no fixture here contained a
single runtime edge.

That left the sharper question open: everything downstream of the graph —
attribution, floors, occupancy, both efficiency signals, and all of
Plane 2 — had still only ever seen a timeline this repository produced.
This document records how a real one is captured, and why it is done the
way it is.

**This is a design and operations record, not a usage guide** (`UX-139`).
It was listed under `guides/` — "the documents that tell you what to
type" — while being an argument about *this repository's own* capture
workflow. A CI owner wanting to consume these captures needs the ref
scheme and `bga baseline`, both of which are in
[`docs/guides/ci-comment.md`](../guides/ci-comment.md); a reader wanting
to know why the workflow is shaped this way is in the right place.

## Why not simply build it locally

`freedesktop-sdk` cannot be built from the development container this
repository is normally worked on from, for two independent reasons. Both
were reproduced directly rather than inferred, and both are network
policy, not tooling:

**1. The bootstrap seed.** `bootstrap/base-sdk/binary-seed-x86_64.bst` is
an `import` element whose source is a 238MB OCI image. Its blobs are
served from `cdn.registry.gitlab-static.net`, which the environment's
egress proxy refuses at the tunnel:

```text
$ bst --no-interactive source fetch bootstrap/base-sdk/binary-seed-x86_64.bst
    [   fetch:bootstrap/base-sdk/binary-seed-x86_64.bst] FAILURE
    HTTPSConnectionPool(host='cdn.registry.gitlab-static.net', port=443):
    Max retries exceeded with url: /gitlab/docker/registry/v2/blobs/sha256/a1/...
    (Caused by ProxyError('Unable to connect to proxy',
     OSError('Tunnel connection failed: 403 Forbidden')))
```

The registry *API* host is reachable — `https://registry.gitlab.com/v2/`
answers `401`, the normal unauthenticated challenge — so this is
specifically the blob CDN, and specifically a `CONNECT` denial:

```text
$ curl -sS -o /dev/null -w "%{http_code}\n" https://cdn.registry.gitlab-static.net/v2/
curl: (56) CONNECT tunnel failed, response 403
```

**2. The project's own caches.** `freedesktop-sdk`'s `project.conf`
recommends `https://cache.freedesktop-sdk.io:11001` as both an artifact
and a source cache, which would have made the seed unnecessary. The
proxy allows `CONNECT` to that host and port (`HTTP/1.1 200 Connection
Established`), but the TLS handshake through the tunnel is reset:

```text
$ bst --no-interactive artifact pull bootstrap/base-sdk/binary-seed-x86_64.bst
  WARNING Failed to initialize remote https://cache.freedesktop-sdk.io:11001:
  Remote initialisation failed with status UNAVAILABLE: FetchBlob: 14:
  failed to connect to all addresses; last error: UNAVAILABLE:
  ipv4:127.0.0.1:42231: recvmsg:Connection reset by peer

No artifact caches available for pulling artifacts
```

Nothing in `freedesktop-sdk` avoids this. The only elements in the
project with no declared dependencies at all are config/import elements
(`components/hosts.bst`, `abi/reference-abi.bst`, and similar) which
perform no build work — building them yields a timeline with nothing in
it.

So the capture happens on a GitHub-hosted runner, which has unrestricted
egress, and the analysis happens here against the uploaded artifact:
`.github/workflows/real-project-capture.yml`.

## Why the capture is warm-then-cut

Two obvious approaches both fail, in opposite directions:

- **Build from source with caches disabled.** The bottom of
  `freedesktop-sdk` is a full compiler bootstrap. This takes many hours
  and does not fit a CI job.
- **Build with the project's cache enabled.** Everything is pulled,
  nothing is built, and the resulting timeline contains no build work at
  all — the thing the analysis is about.

The capture therefore does both, in order:

1. **Warm.** `bst artifact pull --deps all <target>` with the project's
   own remote cache enabled. Everything is pulled into the local CAS.
   Nothing is timed. `bst build` was the first run's verb and it
   finished in 7 seconds: it pulls only what it needs, and the target's
   artifact was already in the remote, so 101 dependencies stayed
   uncached.
2. **Cut.** Delete the artifacts of a bounded subgraph.
3. **Capture.** Rebuild with `--ignore-project-artifact-remotes`, under
   the dual-plane tracer, so exactly that subgraph builds from source on
   top of a cached base — with its real dependencies, real parallelism
   and real per-element durations.

### The cut set has to be upward-closed

This is the part that is easy to get wrong quietly.

BuildStream decides to build an element when **its own** artifact is
missing. A cached dependent is never rebuilt, and therefore never asks
for its dependencies at all. Deleting a mid-level element alone changes
nothing observable: its cached dependents still satisfy the build, and
the deleted element is never needed.

So the delete set must contain every element whose cache key covers a
cut — up to and including the requested target, or the build stops short
of it and the capture is empty.

`tools/bst_rebuild_set.py` computes that closure from the same
`graph.json` `tools/bst_show_to_graph.py` already produces, which makes
the rebuild set a reproducible function of `(project, target, cuts)`
rather than a hand-maintained list that drifts. A key covers the build
dependencies and their runtime closure, recursively, so the closure reaches
an element along any path whose last edge is `build` (`UX-1688`); a
runtime-only dependent keeps its key and is not rebuilt.

```text
$ bga graph-from-show fdsdk components/libxml2.bst graph.json
Wrote graph.json with 126 elements, 699 dependencies

$ bga rebuild-set graph.json \
    --cut components/_private/python3-flit-core.bst \
    --cut components/openssl.bst --cut components/expat.bst \
    --cut components/bison.bst --cut components/icu.bst \
    --cut components/doxygen.bst --cut components/which.bst \
    --cut components/ninja.bst --cut components/libxml2.bst | wc -l
25
```

### Why this particular cut

The nine cuts were chosen so the resulting closure is **deep** rather
than merely numerous — depth is what the structural plane actually reads,
and a wide flat set of independent leaves would exercise almost none of
it. The 25 elements span 9 dependency levels and six element kinds
(`autotools`, `cmake`, `meson`, `pyproject`, `manual`, `stack`), with a
real chain running `python3-flit-core → python3-installer →
python3-build → python3-setuptools → meson → git-minimal → bison →
doxygen → libxml2`.

They are also bounded: the expensive elements in the set (CPython,
OpenSSL, ICU, Doxygen) are each minutes, not hours.

## Reproducing

The workflow runs on two crons — **weekly** (Sunday 03:00 UTC) and
**monthly** (day 1, 04:00 UTC) — and on `workflow_dispatch`, and on
nothing else. A `schedule:` trigger cannot supply workflow inputs, so
the mode is read off which cron fired: the monthly one is `cold`, every
other run `incremental` (`UX-96`).

It used to also run on a push touching the capture tooling, and that
trigger cancelled **17 of this workflow's first 24 runs** (`UX-90`):
each new push to a working branch killed the in-flight ~65-minute
capture through the concurrency group, several after 25–57
runner-minutes. The `paths` filter could not prevent it, because it is
evaluated across the whole pushed commit range — a docs-only push at
HEAD still fired a capture. The need it served, exercising
capture-tooling changes, is already met by CI's `bst-examples` job,
which traces a real sandboxed build of `examples/06` on every push, and
by `tests/unit/test_rebuild_set.py`.

`capture_mode` selects which of the two CI scenarios is captured
(`UX-86`). The default, `incremental`, is the warm-then-cut capture
described above — CI's pre-commit run. `cold` skips the warm and cut
phases and builds the target's whole closure from source with remotes
ignored, so `run_mode` comes out `full` and the whole-graph structural
findings mean what they claim. The two publish to separate pointers
(`captures/fdsdk-latest` and `captures/fdsdk-cold-latest`) and carry the
mode in their per-run ref names, because a cold and an incremental
capture of the same commit measure different builds — `bga compare`
refuses to compare them, and they must not land in one baseline set.

`trace_spine` (`UX-106`/`UX-108`) adds the ptrace process-event tracer
to the capture. Default off, and never set by the schedule: a spine
capture is a *different measurement* of the same build — it records more
processes and costs more wall clock — so letting the weekly trend pick
it up would widen the band with a tooling change rather than with noise.
The dispatch's choice is written into `capture-context.txt` as
`trace_spine=`, and `bga baseline` refuses a set that mixes the two.

A cold capture needs a target whose **entire closure** fits the job
budget, and whether the default's does was an open empirical question
— freedesktop-sdk roots everything in a full compiler bootstrap, so the
first cold dispatch chose the narrower `bootstrap/build/gcc-stage1.bst`
(18 elements, 2052.89s). The monthly cron settled it on 2026-09-01:
run `33490577715` built the default `components/libxml2.bst` from cold,
**126 elements in 13560.62s**, `traced_build_exit=0`. It fits. The job
still fails fast if it starts with anything cached — a cold capture
with a warm cache is not a cold capture.

The weekly schedule exists because trend data cannot accumulate if a
human has to click (`UX-81`), and because the tool's own documented CI
usage needs a baseline *set*: measured same-commit noise on this project
is **2.9%** against `bga compare`'s fixed 1% significance rule (superseded: a third
capture widened this to **5.8%** — `UX-137`), and the
band that replaces it (`--baseline-run … --band-k`) needs at least three
runs of the same shape.

The capture leaves the runner two ways, and both are needed. The
`actions/upload-artifact` upload is for humans; it is **not** reachable
from this development container, because workflow artifacts are served
from `*.blob.core.windows.net`, which the same egress policy that blocks
the `freedesktop-sdk` CDN also refuses with `403` to `CONNECT`. So the
job additionally pushes the capture to a branch, which is fetchable, and
which makes each capture a versioned object rather than something that
expires in fourteen days.

**Every capture gets its own ref, and none is ever force-pushed**
(`UX-81` — the branch used to hold exactly one capture, each publish
destroying its predecessor). The ref name carries the tuple that has to
match for two captures to be comparable, so a baseline set is
discoverable with one command and no index file to keep consistent:

```text
captures/fdsdk/<fdsdk-ref-short>-<capture-mode>-b<builders>j<max-jobs>-<run-id>
```

`captures/fdsdk-latest` remains a moving pointer at the newest *good*
capture, so every document that references it keeps working. A capture
whose traced build failed is still published as data at its own ref — it
is a real result — but does not become what `-latest` points at.

Fetch a capture ref explicitly rather than expecting the clone to carry
it (`UX-189`): the documented clone is `--single-branch`, so
`refs/remotes/origin/captures/*` does not exist locally and
`git show origin/captures/fdsdk-latest:...` fails with *invalid object
name*. Both forms below work in either clone shape — `FETCH_HEAD` for a
one-shot read, the `src:dst` refspec when you want the ref to stay.

```bash
# The newest good capture
git fetch origin captures/fdsdk-latest
git show FETCH_HEAD:capture.tar.gz > capture.tar.gz

# `run/` is committed uncompressed too, so a checkout is analysable
# with no untar step at all
git fetch origin captures/fdsdk-latest
git checkout -q FETCH_HEAD -- run
bga analyze run

# Keep the ref around instead of consuming FETCH_HEAD
git fetch origin captures/fdsdk-latest:captures/fdsdk-latest

# Every capture of one shape - the baseline set
git ls-remote origin 'refs/heads/captures/fdsdk/953683fb-incremental-b4j4-*'
```

Assembling a baseline set from those refs is one command (`UX-96`) — it
discovers the newest N, fetches and untars them, refuses a set whose
captures are not comparable, and band-compares:

```bash
bga baseline --glob 'captures/fdsdk/953683fb-incremental-b4j4-*' -n 3 \
    --candidate candidate/run --band-k 3.0
```

The refusal names the remedy that applies. The ref name carries
`<commit>-<mode>-b<builders>j<max_jobs>` and nothing else, so a set that
differs on `target`, `trace_spine` or `trace_opens` cannot be separated
by any `--glob` — those are dropped by name instead, and the listing
says how many:

```bash
bga baseline --glob 'captures/fdsdk/953683fb-incremental-b4j4-*' -n 3 \
    --exclude 32223468993 --candidate candidate/run
```

<details>
<summary>The manual assembly it replaced</summary>

Three fetches, three checkouts and a five-path `bga compare`. Kept only
because a reader may meet it in an older CI job:

```bash
for ref in <run-id-1> <run-id-2> <run-id-3>; do
  git fetch -q origin "captures/fdsdk/953683fb-incremental-b4j4-$ref"
  git --work-tree="baseline-$ref" checkout -q FETCH_HEAD -- run
done
bga compare baseline-<run-id-1>/run candidate/run \
    --baseline-run baseline-<run-id-2>/run \
    --baseline-run baseline-<run-id-3>/run --band-k 3.0
```

</details>

With fewer than three, `bga compare` says so rather than silently falling
back to the fixed rule:

```text
No noise band: 2 baseline run(s) supplied, 3 required - 1 more of the same shape
would replace the fixed 1% significance rule used here
```

Contents (uploaded and published on success *or* failure):

**This is the CI field-capture bundle, not a snapshot** (`UX-381`). It
is a separate artefact with a separate producer, and it names two files
differently: `native-report.json` is what a snapshot calls
`plane2.json`, and `native-trace.log` is `plane2.log.gz`. A reader who
finds this table and goes looking for `native-report.json` inside a
`.bga/runs/<stamp>/` directory will not find it. `bga analyze` and `bga view`
of `run/` use `native-report.json` where it lies when it is that run's, and say
why when it is not (`UX-1680`). The capture directory
`bga snapshot` writes is specification 32.6
(`capture-layout/v1`), declared as `run_store.CAPTURE_LAYOUT`.

| file | what it is |
|---|---|
| `run/` | the `bga`-ready run directory (`graph.json`, `trace.json`, `run-context.json`) |
| `native-report.json` | the Plane 2 report |
| `native-trace.log` | the raw `LD_PRELOAD` trace (and the ptrace spine's records too, when the dispatch set `trace_spine`) |
| `native-trace.head.log` | over 40 MB, the first 4 MB kept instead — format by eye, never anything time-based |
| `element-cpu-samples.jsonl` | the per-element CPU samples, in the artifact only: excluded from the branch tarball (`UX-1681`) |
| `native-trace.log.omitted` | the note saying the full log was dropped, how big it was, and the command that re-derives the report from the run's artifact (`UX-1681`) |
| `native-report-traced-only.json` | `native-report.json` renamed when the traced build failed and a plain retry produced `run/`: the two planes then describe different builds, so nothing joins on it |
| `build.log` | the wrapped-format Plane 1 log |
| `build-traced.log` | the traced build's own log, kept under this name when the plain retry rewrote `build.log` |
| `invocations.jsonl` | one record per hooked sandbox invocation |
| `bwrap-argv.jsonl` | the `bwrap` argv of each one |
| `graph-declared.json` | the declared graph, extracted before any build |
| `rebuild-set.txt` | the exact elements deleted |
| `state-after-warm.txt`, `state-after-delete.txt` | `bst show %{state}` either side of the cut |
| `beyond-cut.txt` | up to two uncached elements outside the cut, built anyway (UX-1361) |
| `analyze.txt`, `analyze.json`, `correlate.txt` | the analysis as run on the runner |
| `bst-element-logs.tar.gz` | BuildStream's own per-element logs, `_casd/` excluded |
| `doctor.txt` | `bga doctor` against the real project, run before the build |
| `capture-outcome.txt` | `traced_build_exit`, and `plain_build_exit` plus `planes_describe_different_builds` when there was a retry |
| `hang-witness.log` | `tools/hang_witness.py`'s dumps - every process's wait channel, its FIFOs and the pool's unread tokens - once the host stays quiet ten minutes; absent when it never did (UX-905) |
| `capture-context.txt` | commit hashes, `bst` version, core count, memory, disk |

Some rows are conditional. A capture whose traced build succeeded has
no `build-traced.log` and no `native-report-traced-only.json`; one
whose raw trace stayed under 40 MB has no `native-trace.head.log` and
no `native-trace.log.omitted`, and one over it has no
`native-trace.log`.

The run's `fdsdk-capture` artifact, kept 14 days, holds the whole
directory before that cut: the full `native-trace.log` and
`element-cpu-samples.jsonl`, the per-element CPU samples no branch carries.
`capture report` on the two, with `invocations.jsonl` and `build.log`,
re-derives the report's trace-side keys after a tracer change without a
re-capture (`UX-1681`); `capture-context.txt` names the command.

`graph-declared.json` carries whatever the captured project's own
`project.conf` declares foundation (`UX-683`): `variables:
{bga-foundation: "a.bst,b.bst"}`, a comma-separated string —
BuildStream 2.8 rejects both a top-level `bga:` key and a list-valued
variable. Read by `_read_bga_foundation`
(`tools/bst_extract_run.py:222-260`) and validated against the
extracted graph's own uids; a declared name the graph does not have is
a warning, never a crash:

```text
$ cat project.conf
variables:
  bga-foundation: sink.bst,not-in-graph.bst

$ bga extract PROJECT build.log run/
...
warnings: ["declared foundation element 'not-in-graph.bst' is not in the graph"]
```

(`extract_run("proj", "build.log", "out", ...)` against a graph of
`a.bst`/`b.bst`/`sink.bst`/`pred*.bst`, real code, no real `bst` — the
same harness `tests/unit/test_the_foundation_tier_is_declared.py`'s
`test_a_name_not_in_the_graph_is_a_diagnostic_not_a_crash` uses.)
`freedesktop-sdk`'s own captured `project.conf` declares none today;
what changes on the page once one does is in
[`docs/guides/cli.md`](../guides/cli.md#declaring-a-foundation-tier-ux-683).

After publishing, the job trends itself against its own history: `bga
baseline -n 8` over the retained refs of the same shape, then `bga
cache-trend`. It is `continue-on-error` — a degrading cache is a finding
to read, not a reason to fail the job that produced the data.
