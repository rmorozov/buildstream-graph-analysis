# Post the verdict where the reviewer will read it

> **R4's page** — the CI gatekeeper, who owns the regression gate
> ([the role model](../design/roles.md)). R6 lives with its false
> positives, which is why the band is where it is.
>
> **The CI owner's page** (`UX-139`). Gates, the baseline set, the
> capture and the comment used to live in four documents and a README
> summary; this is the sequence, in order. `bga`'s other entry point,
> [`real-project.md`](real-project.md), is the local optimizer's.

## The sequence

One screen, then the detail:

```bash
# 1. capture the candidate — one build, both planes
bga capture run --trace-opens --run-dir runs/candidate \
    "$PROJ" native.json -- bst build "$TARGET"

# 2. band-compare against the published baseline set (UX-96)
bga baseline --glob "captures/$PROJ/<commit>-incremental-b4j4-*" -n 3 \
    --candidate runs/candidate

# 2a. exit 6? the refusal names the odd capture — drop it and re-run
bga baseline --glob "captures/$PROJ/<commit>-incremental-b4j4-*" -n 3 \
    --exclude "<odd-run-id>" --candidate runs/candidate

# 3. gate on it — two independent verdicts, two exit codes
bga compare runs/baseline runs/candidate --fail-on-regression             # 4: slower than the machine explains
bga compare runs/baseline runs/candidate --fail-on-efficiency-regression  # 5: less efficient

# 4. and render the verdict for the reviewer
bga compare runs/baseline runs/candidate --format ci-comment \
    --native-report native.json
```

**Why a baseline *set* and not one run.** Three captures of the same
freedesktop-sdk commit, nothing changed, span **5.8%** against a default
significance rule of 1%. Judged against the band those three define, the
same pair is `NO SIGNIFICANT CHANGE` — which is the truth. `bga baseline`
assembles that set from published refs, refuses one whose captures are
not comparable (exit 6), and warns when they came from different `bga`
revisions. `--remote` names the remote (default `origin`) the captures
were published to, and `--workdir DIR` keeps the fetched run directories
instead of deleting a temporary one on exit.

**When it exits 6.** The ref name carries `<commit>-<mode>-b<builders>j<max_jobs>`
and nothing else, so a set differing on `target`, `trace_spine` or
`trace_opens` is separated by no `--glob`. The refusal names the odd
capture; `--exclude <run-id or ref glob>` drops it, and the set listing
says how many were dropped, because a band over a population the caller
edited is a different claim from a band over everything published.

**The seconds a review build owes, and where the band comes from**
(`UX-899`). A per-PR claim of "this change cost N seconds" needs a
population, not a predecessor: five captures of one unchanged
freedesktop-sdk commit span **33%**, so one build against one previous
build is a coin toss with a decimal point on it. Where the pipeline
keeps its runs in the project's own store, `--band-from-class` selects
that population itself — the last N runs declaring the candidate's own
`build_class` (`UX-898`), newest first, with the baseline and candidate
excluded so neither votes on the band it is judged against:

```bash
# the band is the last 10 review builds of this variant, not the last build
bga compare @class @last --band-from-class \
    --fail-on-regression --format ci-comment
```

The default window is 10; `--band-from-class 25` states another. Below
three runs of that class the gate **refuses** with exit `8` and names
the class and the count, rather than falling back to the fixed 1% rule —
that fallback is the cries-wolf comparison the band exists to replace.
The comment names the runs the band was drawn from, so a
reviewer can see a window that reached back across a toolchain bump.

### Which earlier builds count

One rule (`UX-4000`) picks the band's members, the baseline that
`@class` names (`UX-4020`), what `bga snapshot` compares with, and the
page's band. An earlier build counts when it

- **finished**: one that failed, was interrupted or spans a suspend has
  a time, and not a build's;
- **built something**, unless the candidate built nothing either;
- is of the candidate's **class**, compared exactly: a nightly does not
  enter a review build's band, nor a sanitizer build a release one;
- is of its **kind**: a build with an empty cache is not put beside one
  on top of a cache;
- ran on its **host** (`UX-1285`): the same CPU model, CPU count and
  memory, unless `--allow-cross-host` is passed. A run with no host
  manifest is kept.

The search goes past the others until the window is full, and the
comment and the refusal say how many it passed and why
(`baseline_band_passed_over` in `--format json`). Only builds begun
before the candidate count, so a verdict does not change when later
builds land.

A build slower than the band that the others draw is no baseline
(`UX-4160`), and it does not excuse the next one, where a build inside
the band built all of the same elements: a slow change fails each time
it is built. After a slowdown that you accept, the builds that follow
fail too until about half the window is as slow, five builds of ten.

**Reviews that build different elements are judged poorly by their total
time.** One that builds more than the others takes longer with nothing
slowed. An earlier one as slow excuses it, but the first of its kind
fails. Judge such a class by its elements.

### Judged by what it built

`--elements-from-class [N]` (`UX-4143`) puts each element that the build
built beside that element's own times in the last N builds of the class,
15 by default, taken from the store or from `--bundles`:

```bash
bga compare @class @last --elements-from-class --band-from-class \
    --fail-on-regression --format ci-comment
```

- **CPU time decides** (`UX-4221`): what the processes in an element's sandbox computed, from its
  Plane 2 report. The clock runs on while an element shares the machine, so it also counts what was built beside it.
- **The clock decides** where this build has no CPU times, or fewer than 10 earlier ones have, as with Plane 2
  off, or where the elements that have them are too few or took under half of the time. It is then the time of an element's successful build tasks. The headline and the row say which of the two judged.
- **The usual time** is the median over the builds that built the element, and counts as 2 s where it is less (`UX-4280`). An
  element that takes under 2 s now is left out.
- **The machine** is taken out: its speed is the median, over the elements, of
  time here over usual time. So builds from every kind of machine count.
- **The gate** fails (exit `4`) when the elements together took over 1.10 times the CPU time that this
  predicts, or by the clock over 1.15 times the time; `--regression-threshold PCT` states another limit for both.
- **It needs** 10 earlier builds that finished with the same settings, and 3
  elements that usually take 2 s or more. With fewer the row says `not applied`, and
  stderr that this is not a pass.
- **Low confidence** in the baseline alone, as after a build of seconds, stops the gates on the total and on efficiency and not this one, which does not read
  the baseline (`UX-4341`). In the candidate it stops all of them.
- **A single element** is named that took at least 5 s over its usual time, more than in each of 3 or more earlier
  builds, and 1.25 times its usual CPU time or 1.75 times its usual time by the clock. That alone fails nothing.
- **What used the added CPU time** (`UX-4381`) names the program behind each named element, for example ``in `libcamera.bst` `cc1plus`
  +883.9s (244 runs, usually 244)``. As many runs as usual mean that each does more, as with a new compiler flag or a larger header; more runs
  mean more work, as with a new test. It names the programs that hold half of the added time, three at most, and says so where it is
  spread wider than that. An element that links with `lld` gets no such line beside builds of an older `bga`, which did not count the linker (`UX-4321`).
- **By the clock alone** is said of an element that CPU time does not name: it waited, or ran on fewer cores
  because it lost its `-j`. One that only queued for a CPU beside more others than usual is not named (`UX-4301`). Where the captures do
  not hold its queue, or miss most of its CPU time, as with Go's compiler, the line gives every cause.
  Where its CPU time grew as well, by too little to be named or by no more than in an earlier build, the line says that it may have done more work.

The total is then judged only beside builds that built the same elements, on this
kind of machine: `--band-from-class` takes no others, and where it finds
fewer than 3 besides the baseline the total is not judged. `@class` prefers such a build as the baseline.

It cannot tell a change that slows half of the elements or more from a slower machine;
where the median element took longer than in every earlier build, in CPU time or by the clock, a line says so.

CPU times are comparable only where they were measured alike, so an earlier build captured with another
`--trace-spine` setting gives none.

A review runner that holds only the candidate reads the band from the
bundles CI kept instead (`UX-1286`) — no `project.conf`, no `.bga` left
behind; the tree is read through a temporary store deleted on exit, and
the comment names it as the band's source:

```bash
bga compare "$BASELINE" "$CANDIDATE" --band-from-class \
    --bundles kept-bundles/ --fail-on-regression --format ci-comment
```

**Which gate to reach for.** `--fail-on-regression` asks "did the change
make it slower" (what unchanged elements show the machine did is taken out, `UX-3424`, and the elements the change re-keyed are judged by themselves, `UX-3425`), which a growing project fails legitimately.
`--fail-on-efficiency-regression` asks "did it get *worse*" of two builds that built the same elements (`UX-4142`), and
`--fail-on-inefficient-additions` asks it of the diff alone — the one
that stays sensitive as the project grows, since dispatch occupancy is a
whole-build average. Exit codes and thresholds:
[`cli.md`](cli.md#exit-codes).


`bga` can already decide. `bga compare --fail-on-inefficient-additions`
exits 5 when a change serialized the work it added, and
`--fail-on-regression` exits 4 when the build got slower than its limit and than the machine explains.
What a CI owner got back was an exit code and, if they asked, a JSON
blob.

That gap is not cosmetic. **A gate that fails with a wall of JSON gets
its threshold loosened; a gate that fails by naming the element gets the
element fixed.** `bga compare --format ci-comment` renders the verdict
the gate already reached as markdown a reviewer reads in the pull
request.

It computes nothing. Every number in it is a field of the comparison
`--format json` already publishes, and every gate verdict comes from the
same predicate the exit code is derived from — so the comment and the
pipeline's decision cannot disagree.

## What it looks like

Rendered from two real builds of
`examples/06-macro-micro-optimization/optimized`, the second with two
libraries added serialized behind the existing fan-out:

```markdown
<!-- bga-ci-comment -->

### Build efficiency

**REGRESSED** — wall-clock 17.5s → 20.4s (+2.9s, +16.7%)

judged against the fixed 1% rule (no baseline set supplied)

| Gate | Result | Why |
| --- | --- | --- |
| Marginal efficiency | FAIL | 6.0s of the 6.0s this change added landed on the critical path (stretch 1.00 > 0.50) |
| Whole-build efficiency | pass | occupancy 65% (-0.8pp) |
| Wall-clock regression | FAIL | +2.9s (+16.7%) — outside the fixed 1% rule |

**Elements added or moved since the baseline**

| Element | Duration | Critical path | Declared, never read |
| --- | ---: | --- | --- |
| `lib-g.bst` | 4.0s | yes — new on the path | `core.bst`, `lib-f.bst` |
| `lib-h.bst` | 2.0s | yes — new on the path | `core.bst`, `lib-g.bst` |
| `lib-f.bst` | 6.0s | yes — moved onto the path | `codegen.bst`, `core.bst` |

**Cache** — churn not measured: the candidate is a caches-off run, so every element rebuilt by instruction - an unchanged cache key there is the intended behaviour, not waste.

<sub>baseline 2026-08-19 12:58:14 UTC · candidate 2026-08-19 12:58:52 UTC</sub>
```

The last column is the one that turns a verdict into a fix:
`lib-h.bst` declares a build dependency on `lib-g.bst`, and Plane 2
observed nothing in its sandbox opening a file `lib-g.bst` staged. The
edge that cost 2.0s of critical path is not carrying anything.

## Reading it

- **"Element times"** is a gate row that is there only with `--elements-from-class`. Where the total is not judged the headline is
  this row's answer, and the lines about the total are left out.
- **Over the band and passing** (`UX-4144`): the wall-clock row names the earlier build that took as long, and does not say
  "within the band".
- **The headline** is the band verdict: `improved`, `regressed`, `no significant change`, `within the baseline set's own observed range`, `no change beyond host speed` (`UX-1579`, `UX-2850`: the hosts differ and the total moved with them, or the total is not clear of what the elements that kept their cache key did on their own (`UX-3415`), so no direction is claimed; a line says which; the gate takes out what those elements did too, `UX-3424`; on two hosts the direction can be the [opposite of the total's](cli.md#the-verdict-can-differ-from-the-totals-sign)), or `different work` (`UX-1323`: the runs built different element sets, so the total moved only through work one run did, and a line names each side's elements; or one run took stored output for elements that the other built, and a line gives the [range](cli.md#elements-one-build-reused), `UX-3621`). With `--baseline-run` supplied
  three or more times (or via `bga baseline`, or selected by
  `--band-from-class`) the second line names the measured noise band
  instead of the fixed 1% rule, and then names the runs it was computed
  from (`UX-899`) — "band from 10 runs" does not say *which* ten.
- **Every gate appears, every time.** A gate the invocation did not ask
  for reads `not requested`; a gate that could not run — no
  `occupancy_share` in a run, or a change that added no measured work —
  reads `not applied`, with the reason. Neither is a pass. A comment
  that showed only the gates which fired would read as a clean bill of
  health from a pipeline that checked nothing.
- **The element table** lists the elements that are new in the project since
  the baseline, and those that moved onto the critical path, capped at eight
  rows with the rest collapsed. Where the two runs did not build the same
  elements the paths are not compared (`UX-4380`): what is on them follows what
  was built, and `@class` often names a baseline that built other elements.
- **The `Declared, never read` column only exists with Plane 2 data.**
  Without `--native-report`, or where the capture recorded no opened files,
  it is absent and the comment says so —
  "nothing was staged and never read" and "nobody looked" are different
  claims, and an empty column would assert the first.
- **"Why the candidate looks like this"** (`UX-229`) is the candidate
  run's diagnosis with the chain behind it: the fields it was read
  from, their values, and the named threshold they were compared
  against. Folded, because a reviewer who believes the verdict should
  not scroll past the reason they did not ask for. It is *cited*, not
  re-derived — the same published record `bga analyze RUN --explain`
  prints and the page draws — so the comment and the report cannot
  explain one build two ways. The paths in it are into the candidate
  run's `analyze/v7`, which the block says out loud.
- **The trailing line is the run instance** (`UX-95`), not the run
  identity. Two pushes of the same tree produce identical identity
  hashes; only the instant tells the two comments apart.

## Comparing across machines (`UX-186`)

Every capture records a **host manifest** — CPU model and count, memory,
kernel, distro, and the `bst`/`bwrap`/`cc` versions — under
`host_manifest` in `run-context.json`. `bga compare` reads both runs'
manifests and classifies the pair:

| the two runs | what happens |
|---|---|
| same machine | today's behaviour, unchanged |
| **different machines** | the comparison prints with a caveat naming the differing fields and their values, confidence is capped below `high`, and any `--fail-on-*` gate refuses with **exit 6** unless `--allow-cross-host` is passed |
| one has no manifest | `host unknown` — a caveat only. Captures taken before this existed still compare |

Only CPU model, CPU count and memory decide the classification. Kernel
release, distro and toolchain versions are recorded because a human
reading a refusal wants them, but a point release of `bwrap` is not why
a build took 12% longer, and refusing on it would make the check noise.

```bash
# A farm of uniform runners opts in once, deliberately:
bga compare baseline/run candidate/run --fail-on-regression --allow-cross-host
```

The flag accepts the hosts and the low confidence that follows from them, so the gates run (`UX-3560`); a second reason for low
confidence, such as a run's own, still fails open. If the runners turn out not to be uniform, `--fail-on-regression` takes out what
five or more unchanged elements measured, as on one host; with fewer, a slower runner fails, unless `--discount-shift=proven` is passed too: the gate then takes out the median element's ratio, as the verdict does. `--blend` does the same for two build classes. A gate that did not
read the pair says `refused` (exit 6) or `not applied` (exit 0) in its row, or `FAIL` where `--fail-on-low-confidence` was passed.

The durations and deltas shown are **not** normalised across hosts. That would
be a model dressed as a measurement, which is the `UX-129` lesson. Only the
verdict on the total takes the machine's ratio out, and the line under it says
so with both numbers (`UX-1579`). `bga baseline` warns when a set spans machines
rather than refusing — a band across a fleet is a real thing to look at,
it is just not the thing the band's arithmetic claims to be.

## Comparing like with like (`UX-898`, `UX-903`)

The machine is half a comparison class. The other half is what the
build *was*, and the pipeline declares it because nothing in a log can
infer it:

| axis | says | examples |
|---|---|---|
| **type** | when and why the build ran | `night`, `review`, `guard` |
| **variant** | what it did — several true at once | `arch=aarch64`, `sanitizer=address`, `coverage=on` |

Both are free text. No enum here fits a pipeline nobody has seen, so
the cost is that a typo makes a third class rather than an error —
which is why every refusal below prints both values it saw. Comparison
is exact and case-sensitive: `Nightly` and `nightly` are two
declarations, not one.

Declare it on either run-context producer, or in the capture's
environment, which is what `bga snapshot` carries through:

```bash
export BGA_BUILD_TYPE=review
export BGA_BUILD_VARIANT=arch=aarch64,sanitizer=address
bga snapshot -- bst build "$TARGET"
```

| the two runs | what happens |
|---|---|
| same class | today's behaviour, unchanged |
| **different type or variant** | the comparison prints with a caveat naming both values, confidence is capped below `high`, and any `--fail-on-*` gate refuses with **exit 6** unless `--blend` is passed |
| one declares, one does not | a caveat only |
| neither declares | nothing is printed and nothing refuses — every capture taken before this existed compares exactly as it did |

`bga snapshot --aggregate` applies the same rule to a store: two
classes are two populations, so it publishes the per-class figures and
refuses the blended one. `--blend` there has meant "I take the mixed
claim myself" since `UX-234`, and it means the same word on `compare`.

A report from a capture that declared a class names it in the header,
so a reader who opens one knows whether the durations in front of them
are a sanitizer's.

**Which release it was** (`UX-4007`). Declare it beside the class, from the
build number without its last part, so `27.1.0.200` is marked `27.1.0`:

```bash
export BGA_RELEASE="${BUILD_NUMBER%.*}"
```

The capture and its bundle keep the name and `bga analyze` prints it. It
changes no comparison. Set it now: a capture taken without it can never be
counted to a release. A developer's own build needs none.

[`bga release-trend --type night`](cli.md#bga-release-trend) then says what each
release costs to build and what made it dearer (`UX-4008`). It needs three
finished nights of a release, and a release outlives a pruned store, so keep a
small bundle of each night:

```bash
bga bundle --export @last --no-plane2 -o "nights/$BUILD_NUMBER.bga-bundle.tar.gz"
```

## Wiring it into GitHub Actions

The comment carries a marker, `<!-- bga-ci-comment -->`, as its first
line. Find the existing comment by that marker and edit it, rather than
posting a new one on every push — otherwise a branch with ten pushes
carries ten comments and the reviewer reads the stale one.

```yaml
- name: Capture the candidate build
  run: |
    bga capture run --trace-opens --run-dir runs/candidate \
      "$PROJ" native.json -- bst build "$TARGET"

- name: Compare against the published baseline set
  id: compare
  run: |
    # The gate's exit code is captured, not acted on yet: the reviewer is
    # told why before the check goes red.
    SHORT_COMMIT="$(echo "${{ github.sha }}" | cut -c1-8)"
    set +e
    bga baseline \
      --glob "captures/$PROJ/$SHORT_COMMIT-incremental-b4j4-*" -n 3 \
      --candidate runs/candidate \
      -- --format ci-comment --fail-on-inefficient-additions > compare-output.txt
    rc=$?
    set -e
    cat compare-output.txt
    sed -n '/<!-- bga-ci-comment -->/,$p' compare-output.txt > comment.md
    echo "rc=$rc" >> "$GITHUB_OUTPUT"

- name: Post or update the comment
  uses: actions/github-script@v7
  with:
    script: |
      const fs = require('fs');
      const body = fs.readFileSync('comment.md', 'utf8');
      const marker = '<!-- bga-ci-comment -->';
      const { owner, repo } = context.repo;
      const issue_number = context.issue.number;
      const existing = (await github.rest.issues.listComments({
        owner, repo, issue_number,
      })).data.find(c => c.body.startsWith(marker));
      if (existing) {
        await github.rest.issues.updateComment({
          owner, repo, comment_id: existing.id, body });
      } else {
        await github.rest.issues.createComment({
          owner, repo, issue_number, body });
      }

- name: Re-apply the gate's verdict
  run: exit ${{ steps.compare.outputs.rc }}
```

Two details that are load-bearing:

- **`rc=$?` reads `bga`, not `sed`.** The gate's status is captured
  from the command itself and the extraction happens afterwards against
  a file. Piping `bga` into `sed` and reading `$?` would report *`sed`'s*
  exit code, which is 0 whatever the gate decided — the same
  `tee`-swallows-the-status trap `UX-97` recorded in this repo's own CI.
- **`sed -n '/<!-- bga-ci-comment -->/,$p'`** — `bga baseline` prints
  its own set listing (which refs it fetched, which fields it had to
  assume, whether the capture tooling drifted) before handing off to
  `bga compare`. That belongs in the job log, not in the comment.
- **The exit code is re-applied last.** Posting the comment and then
  failing gives the reviewer the explanation *and* the red check. A job
  that fails before commenting gives them only the red check, which is
  the situation this whole feature exists to end.

The capture step above is already dual-plane: `--run-dir` (`UX-126`)
writes the run directory from the same `bst` invocation that produces
`native.json`, so one build feeds both. Pass that report to `compare`
and the comment gains the never-read column:

```bash
bga compare runs/baseline runs/candidate \
  --format ci-comment --native-report native.json
```

Two builds would put the never-read column on a different build from the
one the verdict describes, and the join would correlate one build's
sandboxes against the other's timeline. If you do not want Plane 2 at
all, drop `--trace-opens` and `native.json` and use
`bga wrap` + `bga extract` instead — the run directory is the only thing
`compare` needs.

## Attaching the full report (`UX-195`)

The comment is the headline; the detail is a file. Beside the comment
step, and optional:

```bash
bga view runs/candidate --export bga-report.html
```

One self-contained page — the run's JSON inlined, the Perfetto timeline
inlined as a `data:` URL, no port and no network. A reviewer downloads
it from the run's artifacts and opens it; nothing has to be deployed for
a viewer to exist. Measured on `tests/fixtures/macro_micro/run`, the
fixture a guard can re-run: **428 KiB** (a real 46 s capture with both
planes read **82 KiB** on 2026-08-21, `UX-195`; that capture is not in
the tree).

```yaml
      - name: Attach the full report
        if: always()
        run: bga view runs/candidate --export bga-report.html
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: bga-report
          path: bga-report.html
```

`if: always()` because the report is most wanted when the gate failed.
A run whose timeline would blow the file's size ceiling drops the
timeline and says so in the output rather than silently — the report is
still the report.

## What it deliberately does not do

- **No new metrics and no new thresholds.** If a number is not already
  in `bga compare --format json`, it is not in the comment.
- **No forge beyond the example.** The markdown is the product; the
  `actions/github-script` step above is one way to deliver it.
- **No summary of the whole repository.** The comment judges the change.
  `bga analyze` is where the repository's own shape is reported.

## See also

- [`cli.md`](cli.md) — every flag and exit code, including the gates
  this renders.
- [`real-project.md`](real-project.md) — capture, read, fix, prove, gate,
  end to end.
