# Early cutoff: how to stop at an output that did not change

Designed 2026-12-25 (round 311). [Graph narrowing](graph-narrowing.md#how-much-of-the-ceiling-is-real) found that 27 to 32 points of a
year's rebuilds on freedesktop-sdk repeat work whose inputs came out identical. This page chooses what collects them. Nothing here is a
bga command yet; the scripts are prototypes. Ruslan chose the route below on 2026-12-25, to be built now (round 315).

A picture: a parcel comes with a postmark. BuildStream reads only the postmark, so a new one reopens every shop downstream. A **non-strict**
build stops reading postmarks at all. An **early cutoff** is a clerk who opens the parcel and, finding what was in the last one, hands
out the work already done with it.

**Recommended: the clerk stands in front of the sandbox**, as a `buildbox-run` placed first on `PATH`. BuildStream stays strict and
unpatched. On two real updates the clerk answered exactly the elements bga had predicted, 75 of 75, and every output
equals a full build's of the same update. Whether Ruslan's own project gains is not known: `bga cutoff` on two of its builds says so.

## 1. BuildStream already has a cutoff, in one mode

Strict keys hash the dependencies' keys, never their output, so a key cannot stop anything. One level lower the picture differs. BuildStream
describes each sandbox command as an *action*: a digest of the whole input tree, the command and its environment. Two builds of an element
whose dependencies came out identical make the same action, whatever their keys.

With remote execution BuildStream looks that action up before it runs it (`_check_action_cache`, `sandbox/_sandboxremote.py`, 2.8.2). The local
sandbox does not, and its documentation says so: without remote execution the action cache is "currently only used for REAPI clients in the
sandbox, not for BuildStream element build jobs". So the missing piece is one lookup, not a new way to compute keys.

## 2. The routes, tried

A five-element project ([script](../audits/data/round-311-cutoff/mechanisms.sh), [output](../audits/data/round-311-cutoff/mechanisms.txt)): `gen` runs
a tool, `app` puts `gen`'s output and a header together, `top` copies `app`. Each command sleeps 3 s. BuildStream 2.8.2, one container; the
last column is what `top` holds at the end, where a right build has `B` and `abi=2`.

| Route | The tool changes, its output does not | The header changes | The tool's output changes | `top` at the end |
|---|---|---|---|---|
| strict, today | 9 s | 6 s | 9 s | `Bab abi=2` |
| `--no-strict` | 1 s | 1 s | 1 s | `Aab abi=1`, **wrong** |
| `--no-strict`, `strict: true` on the header | 0 s | 0 s | 0 s | `Aab abi=1`, **wrong** |
| remote execution, configuration only | 4 s | 6 s | 9 s | `Bab abi=2` |
| the wrapper on `PATH` | 4 s | 7 s | 10 s | `Bab abi=2` |

The first build takes 10 to 11 s everywhere. Both cutoff routes run `gen` again, see the same output and stop.

### Non-strict is fast because it does not look

On round 303's builds, what a non-strict lane would have done, from `bga cutoff`'s rows: it skips every element re-keyed only through a dependency.

| Update | Build work | A cutoff saves | Non-strict saves | Outputs non-strict leaves wrong |
|---|---|---|---|---|
| meson 1.13.0 to 1.13.1 | 53 min | 41 | 53 | 1: `linux-pam-base` |
| expat 2.10.0 to 2.11.0 | 90 min | 43 | 90 | 1: `python3` |
| cmake 4.4.5 to 4.5.2, the same targets | 97 min | 37 | 76 | 2 |
| cmake, 30 projects built with it | 129 min | 15 | 98 | 26 |

"Wrong" means different from what the merge lane will build. The bigger saving is mostly the first level, the elements that use the changed
tool: the very ones a review build is there to test. Two more things count against it:

- **It can hold another branch's output.** A weak key names the latest build of any branch. In the toy project a branch whose tool writes
  `B` was built first; another branch, whose tool writes `A`, then built `--no-strict` and got `B`.
- **`strict: true` does not repair it.** It moves one direct consumer's key. In the table that consumer was not even rebuilt,
  because what sat above it was cached.

So it serves a developer trying one element, not a gate. The lane of `UX-1816` stays a possible reading; it is no longer the way to collect this.

### The routes not taken

| Route | Why not |
|---|---|
| **Remote execution as it is** | works today with no code, and suits a team that has a farm. But whole elements leave the host, which bga's capture and job pool cannot follow, and [the farm design](recc-cache-and-farm.md) sends single compiles instead |
| **The same lookup patched into BuildStream** | about 40 lines; the prototype gave the wrapper's results. It must be checked against each BuildStream release, as `--bst-patch` is, and gains nothing over the wrapper. It is the right shape upstream |
| **Output hashes in the strict key** | keys would be unknown until dependencies are built, so `bst show` and the pull at the start of a build stop working, and every cache starts cold |
| **An artifact looked up by its dependencies' outputs** | saves the 3 s of staging too, but a plugin may read more of a dependency than its files (variables, environment, sources), and each such read must be known or the answer is wrong |

## 3. On freedesktop-sdk

Round 303's meson and expat updates again, now with the wrapper, the same 60 targets on GitHub's 4-vCPU runner
([meson](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51720434481),
[expat](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51720436942)). *Before* fills the cache; *again* rebuilds it with every
artifact deleted; *after* is the update.

| | meson | expat |
|---|---|---|
| before, wall | 1,162 s | 1,612 s |
| again, wall | 52 s | 59 s |
| **after, wall** | **342 s** | **1,168 s** |
| elements re-keyed | 63 | 69 |
| `bga cutoff` predicted skipped, from round 303 | 42 | 33 |
| **answered from the cache** | **42, the same ones** | **33, the same ones** |
| build work, before and after | 61 and 14 min | 82 and 44 min |
| outputs that differ from before | 3, round 303's three | 2, round 303's two |

So `bga cutoff` predicts what this mechanism collects, on these targets. **The outputs are right**: round 303 built the same two updates without the
cutoff, and the captures record a digest of each element's files and public data. All 211 elements are equal in both updates, the 63 and 69 re-keyed
among them; against round 303's *before* the same check finds the 3 and 2 that moved.

**The 27 to 32 points are not a forecast for another project.** They count element builds, not hours; they come from targets picked for being cheap,
with python3 not read; and a distribution's tool updates are not a product's review builds.

**An answered element still costs about 3 s** (median; under 7 s at most): BuildStream stages its dependencies and caches the result; the lookup itself is
0.03 s. An element that builds in less than that gains nothing. The dependencies must also be on the machine, so a fresh agent still pulls them.

**The cache adds little on one machine.** Outputs of 61 elements hold 0.4 GB, which the artifacts hold anyway. Three elements run a command over
the integrated system and record all of it, 2.6 GB each; those files are mostly their dependencies' own.

## 4. What it trusts, and where it stops

On one machine it trusts what the artifact cache trusts already: a command's output depends on its inputs. **A shared cache is one more thing to trust**:
an entry says "this action gave this output" with no signature, so whoever may write can plant a wrong one. The prototype stores every success; the
tool must read only unless told otherwise, and the server must enforce who writes.

| Case | What happens | Read |
|---|---|---|
| an output that never repeats (a date) | consumers run: slower, never wrong | by design |
| a stored output evicted from the cache | no answer, the command runs | yes |
| a second machine, one shared action cache | answered 3 of 3 with no artifact of its own | yes |
| under a bga capture, with and without `--jobserver` | answered as without | yes |
| another `--max-jobs` | an element whose environment names the job count runs again | yes |
| a failed command | not stored | by design |
| a bind mount from the host | passed through, never answered: the action does not name it | by design |
| **a reproducibility check** | **a deleted artifact comes back from the cache, not from a build.** Such a build must turn the wrapper off | yes, *again* above |
| **a stored output that is bad** | today a deleted artifact or a changed key clears it; here neither does, so one entry must be removable | by design |
| a command with network, or with the cache's socket inside the sandbox | the prototype answers it; the tool must pass it through | by design |
| the shared server is slow or gone | as in [the shared cache's table](recc-cache-and-farm.md#3-when-the-server-goes-away); not read here | no |

**The next contradiction is bga's own.** Skipped work looks like fast work. Today a capture of an answered element shows a short build with no
processes in it, and lists its commands as "named, not observed". Comparing such a build with an earlier one would show a speedup nobody
made, and the review gate could pass a real slowdown behind it. So the capture has to name what was answered before anybody uses the cutoff in a gated lane.

## 5. The order, and what it costs

Steps 1 and 2 were built in [round 315](../audits/round-315.md): `bga reuse`.

| Step | What | Cost |
|---|---|---|
| **1** | [`UX-3620`](../backlog/scenarios/UX-3620-a-rebuild-whose-inputs-came-out-identical-still-runs.md): the wrapper as a separate tool behind bga's boundary | one round with step 2, attacked as systems code |
| **2** | [`UX-3621`](../backlog/scenarios/UX-3621-a-capture-does-not-say-which-elements-an-action-cache-answered.md): the capture, the report and the gate name answered elements, and a comparison gives a range where one run reused | the same round |
| **3** | `bga cutoff` on Ruslan's own project: two builds around one update, no wrapper. It says whether outputs repeat, and what share of the build time a cutoff would save | his host, two builds |
| **4** | the python3 update, before and after, as its test: the largest one not read | two free runner jobs, about 340 min of build work an arm |
| **5** | offer the lookup to BuildStream. The configuration for it exists already; accepted, it replaces the wrapper | a public message, so only on Ruslan's yes |

An advisor asked by Ruslan would have taken step 3 first, and built only if at least 10% of review build minutes repeat identical work. Ruslan chose to build now.

Sharing it between agents needs no server of its own. The one [recommended for recc](recc-cache-and-farm.md#2-which-server) stores the same kind of
record, with the same rule: main-branch builds write, review builds read. It then answers at two depths: whole elements first, and single compiles
in the elements that do run.

**What would change the recommendation.** If BuildStream takes the lookup soon, drop the wrapper and keep the rest. If builds move to a farm that takes
whole elements, its action cache already does this. If Ruslan's own project does not repeat its outputs, `bga cutoff` on two of its builds shows
it first, and nothing here is worth building.
