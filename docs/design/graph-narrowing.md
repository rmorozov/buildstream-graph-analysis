# Narrowing the graph: blast radius, element splitting, and what a key covers

Argued 2026-12-05 from Ruslan's design question: split interfaces (kernel
headers, libc) into their own elements, teach the git source to feed several
elements from one repository, cut the headers with a native script, and
refactor the project so few elements have a wide blast and every level is as
wide as it can be. [Direction 21](directions.md#direction-21-rebuild-only-what-really-depends-on-the-change)
is the argument in brief; this page carries the evidence, the mechanisms and
the frame. The rows it files are `UX-1800`..`UX-1816`.

**The finding.** The main contradiction is not *interface against
implementation*. It is **what an element's key covers against what its
output depends on**. Header splitting is one case of closing that gap.
Build-tool coupling and the missing early cutoff are bigger ones, and the same
bga machinery measures all three.

An analogy carries the whole page. A cache key is a **postmark on a parcel**:
consumers never open the parcel, they read the postmark, and a new postmark
means "redo everything that used this parcel". Splitting one parcel into two
envelopes helps only if the envelopes get different postmarks. A narrow
waist is a **mountain pass**: build the toll booth (the header cutter, its
rsync, its python) inside the pass and every repair of the booth closes the
pass. **Early cutoff** is a customs officer who opens the parcel and, finding
the cargo unchanged, does not re-dispatch the trucks below. BuildStream has no
such officer.

## 1. The measurement

freedesktop-sdk at `cc867253` (2026-12-04), x86_64, read by `bga churn`
(`UX-1800`, the command in §9): 1,094 elements that build or assemble, its
2,610 non-merge commits since 2025-12-05T08:00:00Z, 36 not judged, and the
other 2,574 replayed one by one (2,390 key at least one element). Each changed
file maps to the elements whose key it feeds (the `.bst`, its `(@)` includes,
its `local`, `patch` and `patch_queue` paths); a commit's cost is the union of
their blasts under the trigger rule of `compute_rebuild_triggers`
(`bga/graph/edg.py`): an element re-keys everything with a path to it whose
last edge is a build edge. Not judged means `project.conf`, a file it
includes, `project.refs`, `junction.refs`, a local plugin, a plugin junction,
or over 400 files. The first reading was a prototype's, kept with its
output in [`graph-narrowing/`](graph-narrowing/churn-out.txt): 454,547
re-keyed builds over 1,102 elements; `UX-1800`'s Acceptance Test itemises the
difference.

| Widest-touched element's class | Commits re-keying ≥ 50% | Share of 443,985 re-keyed builds |
|---|---|---|
| libraries and the rest | 61 | 52.1% |
| build tools (python3, pkg-config, rsync, cmake, meson, git-minimal, bpftool) | 137 | 39.2% |
| toolchain (gcc, binutils, seed, llvm) | 15 | 4.9% |
| interface (glibc, linux-headers, `*-headers`, libxcrypt) | 13 | 3.8% |

The library row is partly build-tool coupling: expat, sqlite, openssl and
libffi are the widest cause of 36 of its 61, and python3 build-depends on all
four.

**Early cutoff, upper bound.** A changed element's consumers in build scope
rebuild and come out byte-identical, so propagation stops there. It needs
reproducible builds; fdsdk runs `buildstream-reprotest`, and its
`vmlinuxh-pregenerated` import is the same cutoff done by hand:

The table is the prototype's (1,102 elements, its own 454,547).

| Cutoff applied to | Re-keyed builds | World commits |
|---|---|---|
| nothing (today) | 454,547 | 226 |
| interface elements | −0.8% | 222 |
| toolchain | −3.4% | 218 |
| build tools | −26.9% | 109 |
| every element | −59.7% | 62 |

**Which elements hold that ceiling.** `bga moves` prices a cutoff at each
element alone and replays the ones worth most together (`UX-1815`). Everywhere
it spares 272,026 of the 443,985 builds (61.3%); at the ten best elements
together 90,915 (20.5%), a third of it:

| Cutoff at one element | Builds spared, at most |
|---|---|
| `_private/systemd-base` | 19,173 (4.3%) |
| `python3-pygments` | 15,410 (3.5%) |
| `sdk-image` | 12,526 (2.8%) |
| `flatpak-minimal-image` | 11,236 (2.5%) |
| `os-release` | 10,558 (2.4%) |
| `platform-image` | 7,126 (1.6%) |
| `_private/avahi-base` | 6,107 (1.4%) |
| `linux-headers` | 5,934 (1.3%) |
| `python3-dbus-deviation` | 5,912 (1.3%) |
| `_private/pipewire-base` | 5,074 (1.1%) |

Five of them pass the best tie below (7,877). None is a build tool, and that is the point:
an edited tool does come out different, so the stop is at the elements it
builds. A cutoff at the 18 tool elements (python3, pkg-config, rsync, cmake, meson,
git-minimal, their stages and the stacks that carry them; [`cutoff_at_tools.py`](graph-narrowing/cutoff_at_tools.py)) spares 10,794 builds (2.4%); one at the 438 elements that
build-depend on them, 149,096 (33.6%). The tools' ceiling is real and thin: it is spread over 438
places, so it asks for a mechanism that covers all of them (output hashes in the
key, or one pinned snapshot of the tools), not for ten snapshots. The next
heading compares outputs for some of them.

Limits: the unit is element builds, not hours (durations exist for 126 of the
1,094); today's graph is applied to a year of history; each commit counts as
its own landing; the class is a name regex.

### How much of the ceiling is real

Read 2026-12-24 (round 303) on freedesktop-sdk `ab481abc`, one update at a time, on GitHub's 4-vCPU runner: the elements the update
re-keys were built before and after it, and `bga cutoff` compared the outputs.
[`cutoff_pair.py`](graph-narrowing/cutoff_pair.py) builds the pair and names the files that moved.
The commands, refs, element lists and pasted output are in [round 303](../audits/round-303.md).

| Update | Re-keyed | Identical | Skipped by a cutoff | Build work skipped |
|---|---|---|---|---|
| meson 1.13.0 to 1.13.1 | 63 | 60 | 42 | 41 of 53 min |
| meson 1.13.0 to 1.12.1 | 63 | 60 | 42 | 42 of 54 min |
| expat 2.10.0 to 2.11.0 | 69 | 67 | 33 | 43 of 90 min |
| cmake 4.4.5 to 4.5.2, the same targets | 72 | 69 | 32 | 37 of 97 min |
| cmake 4.4.5 to 4.5.2, 30 projects built with cmake | 61 | 33 | 11 | 15 of 129 min |

The elements repeat: built twice with nothing changed, 63 of 63, 69 of 69 and 72 of 72 outputs were identical. The updated tool or library
always moved, and `meson.bst` and `python3.bst` with it (python3 carries expat's version in two modules). What else moved:

- **27 projects built with cmake, by one line per exported file.** `install(EXPORT)` writes `cmake_policy(VERSION 2.8.12...4.2)`,
  whose upper end follows cmake's minor version; no other byte of the 27 differed. The year's 13 cmake updates hold three minor ones. An
  install step that rewrites that line would leave all 27 identical.
- **`linux-pam`, by its code.** It is identical under meson 1.12.1 and 1.13.1 and differs under 1.13.0, whose change to how a failed
  `cc.run()` check reads was reverted in 1.13.1. The likely cause is that check; the rebuild was needed.

[`cutoff_share.py`](graph-narrowing/cutoff_share.py) puts this back on the year. The ceiling reads 33.2% on this day's graph and window (33.6%
above). 91 of the 440 tool users were seen, 63 of them identical every time:

| Assumed of an element that moved once | Rebuilds spared |
|---|---|
| it moves at every change | 27.3% (25.4% to 29.1% over 40 draws) |
| it moves only when the file it moved for does | 31.7% |

So **about 27 to 32 points of the 33 are real, as far as this sample speaks for the rest**. Its limits: the targets were picked for being cheap to
build, not at random; the 91 seen carry 4.7 of the 33.2 points, and the 349 unseen are drawn at the rate of their kind; the second row takes every library
to behave as expat did; no update of python3 or pkg-config was read, and no image. What collects it is
[a lookup in front of the sandbox](early-cutoff.md) (round 311): it skipped what `bga cutoff` predicts on the meson and expat updates, 75 of 75.

**fdsdk already splits the kernel's headers**, by policy: `linux-headers` is
pinned at v6.18.41 while the kernel tracks v7.3.6. But the kernel's
`include/linux.yml` also feeds bpftool, perf and the config utilities, so
each of its 45 changes re-keyed about 260 elements. And `linux-headers`
build-depends on `bootstrap/build/rsync.bst`, which re-keyed the world 6
times, twice as often as the headers' own ref moved. The shared includes of
python3, pkg-config and rsync (14, 13 and 7 changes) were the widest cause of
31 world commits.

**Being the widest cause is not being the removable one.** `bga churn` replays
the window with one tie cut (`UX-1806`). A source file of its own for each of
the three bootstrap tools takes the 226 world commits to 221 and the re-keyed
builds down 1.5%, nearly all of it rsync's: the runtime python3 and pkg-config
are build tools too, and re-key 984 elements where their bootstrap twins re-key
1,042 and 1,047. The dearest ties, each cut alone:

| Tie | Changes | Reach | If cut | Builds saved of 443,985 |
|---|---|---|---|---|
| `include/linux.yml`, read by the kernel, bpf, perf and the config utilities | 46 | 262 | 87 | 7,877 (1.8%) |
| `python3-dbus-deviation` build-depends on `python3-sphinx` | 3 | 102 | 13 | 6,212 (1.4%) |
| `linux-headers` build-depends on `bootstrap/build/rsync` | 6 | 1,042 | 0 | 5,948 (1.3%) |
| `include/binutils-source.yml`, seven readers | 6 | 1,044 | 16 | 5,142 (1.2%) |
| `include/rsync-source.yml`, two readers | 6 | 1,043 | 52 | 4,955 (1.1%) |
| `include/cmake-source.yml`, two readers | 13 | 758 | 405 | 4,589 (1.0%) |
| `include/llvm.yml`, two readers | 12 | 380 | 18 | 4,344 (1.0%) |
| `include/python3.yml`, its two widest readers cut | 13 | 1,043 | 740 | 3,939 (0.9%) |
| `include/pkg-config-source.yml`, two readers (38th) | 12 | 1,048 | 985 | 756 (0.2%) |

A file stands for every file with the same readers: `include/linux.yml` is worth 7,352 without the patches it applies.

*Changes* are the tie's own: the file's, or those of the element depended on. An
edge also stops what came through it from further up, so its saving can pass
changes × reach: sphinx changed three times, and the python it is built with
more often. A saving takes the wide side never to move again, so it is an upper
bound.

**Taken together** (`bga moves`): the first four ties and cmake's clear a floor of 1%, and
all five take the 443,985 builds to 414,217 (−6.7%). `rsync-source.yml` is
worth 4,955 alone and next to nothing once `linux-headers` is off rsync.

**Cold width is a different objective.** The one cold capture (126 elements,
4 vCPU) has a critical path of 96.2% of its running time over 43 levels,
widest 15. The gcc bootstrap is 7,178 s of the 3.4 h path (58%); glibc
422 s. A perfect libc split takes at most 7 minutes off that chain. Blast
radius is an incremental objective (re-keys × rate); width is a cold one
(critical path against cores). A split serves the first far more than the
second.

## 2. The mechanisms, checked in source

BuildStream 2.8, buildstream-plugins-community at HEAD.

| Mechanism | What it narrows | What it keys on |
|---|---|---|
| `git_repo` | nothing; `directory:` says where it is staged | `{ref}`, the whole repository |
| `filter` | the files staged downstream | its parent's key, plus include, exclude, orphans |
| split rules in `public.bst` | which domain a file is in | the element's own key (`"public"` in the key dict) |
| `strict: true` on an edge | a rebuild in non-strict mode | that direct dependency's *weak* key |
| a `stack` | nothing | its dependencies' names, in the weak key |
| `remote-apis-socket` with recc | single compile commands | input file digests |

The strict key hashes the dependencies' strict keys, never their output, so
nothing stops a rebuild whose output did not change. **Sharing a source is
sharing a key** (`bga/sources.py` already says so per url).

## 3. The four contradictions

**Interface against implementation.** An interface element pays when its
output is stable across most source changes, its own build-tool closure is
tiny and slow, nothing gives it a runtime edge back to the implementation
(a build dependency's runtime closure is in the key), and, for libc, the
build tools do not run on the libc being split. gcc, make and sh link
against glibc and are staged in every sandbox, so a libc split pays only with
a sysroot or pinned bootstrap tools. The interface is headers plus link stubs
(glibc's `*.abilist`, `llvm-ifs`, `.tbd`), and its bytes carry version stamps
(`linux/version.h`, `__GLIBC_MINOR__`) that move at every release. *Next:*
decoupled versions drift, so a check element beside the graph compares the
cut interface with the full install and the stubs with the exported symbols.

**One repository, several elements.** Resolutions, cheapest first: separate
refs of one repository (fdsdk's linux-headers, no plugin code); a source
keyed on the git tree ids of declared paths, staging only those paths, which
makes the layout requirement self-enforcing; an output-addressed snapshot,
regenerated and re-pinned by a bot only when the bytes differ. *Next:* the
kernel's `headers_install` reads the top `Makefile` (whose `SUBLEVEL` moves
every stable release), `scripts/` and the syscall tables, so an honest subtree
key moves almost as often as the ref. Measure the footprint before writing
the plugin (`UX-1805`).

**The native header cutter.** Its tools join the narrowest waist's key, the
rsync lesson, and it is a second implementation of the upstream install that
drifts silently. Keep it out of the waist's key: run it in the snapshot bot,
or give it a closure of `cp` and `unifdef`, and pair it with the check
element. A builder that can produce the wrong tree without saying so cannot
witness anything (`UX-930`). The check element is the graph owner's recipe;
bga's part is to read the drift it reports.

**Strict against non-strict.** Non-strict trusts every ABI forever; strict
trusts nothing. A header split plus non-strict with strict interface edges
gives "rebuild when the interface moved", but `strict` is per direct edge and
a stack is name-only, so it needs about 950 direct edges on fdsdk or a small
core change. *Next:* non-strict artifacts are not release artifacts, so two
lanes: review non-strict, merge and release strict. Build type is already an
axis of the comparison class, so bga can read both lanes on one commit
(`UX-1816`).

## 4. The frame for a refactoring algorithm

**Objective.** Minimise the expected rebuild cost per period

> R = Σ_landings Σ_{x ∈ rekey(L)} d(x) + Σ_invocations T_pipeline(Σ closure) + Σ_built x t_overhead(x)

with the cold critical path CP secondary, under a maintenance budget M (new
elements, refs, verifiers). The second and third terms are §5's tax.

**Moves**, each a graph rewrite plus a change-rate rewrite:

| Move | What it does | Its evidence row |
|---|---|---|
| Split(e) | interface-only consumers move to `e-abi`, whose rate is its paths' rate minus stamps | `UX-1802`, `UX-1803`, `UX-1804` |
| Decouple(include) | elements sharing a source include get separate refs | `UX-1806` |
| Prune(edge) | an unread declared edge goes, behind its safety rules | `declared_vs_used` |
| Cutoff(e) | consecutive rebuilds with identical output get a snapshot or hash equivalence | `UX-1807` |
| Weak(edge) | review lane: tool and implementation edges weak, interface edges strict | `UX-1816` |
| Recc(e) | compiler-bound elements reuse unchanged translation units | `UX-1808` |
| DetachTests(e) | test-only dependencies and the second build move to a leaf check element | `UX-1809`, `UX-1810` |

**Loop.** Score every candidate by gain(m) = ΔR + w·ΔCP over cost(m) =
maintenance + risk; apply the best above a floor on paper; re-derive blast
and CP, because blasts overlap and gains do not add; repeat until the ratio
falls below the floor or M is spent; take the top one to three moves to a
two-capture A/B. A what-if is a hypothesis; a showcase is two captures. The
scorer is `bga moves` (`UX-1815`): it takes the best move on paper, prices the rest
again, and names Weak and DetachTests as unread until `UX-1816`, `UX-1809` and
`UX-1810` land.

**The likely first move** on a project shaped like fdsdk is Decouple, because
it is a policy change with no plugin, on the ties §1 prices: the kernel's
include and the rsync under `linux-headers`. It is cheap, not large: no tie is
worth 2% of the year's re-keyed builds. For the build tools' 39.2%, §1's cutoff
over them bounds the saving at 26.9%; a pinned version is the other way.

## 5. Scale: the per-invocation tax

Splitting adds elements, and BuildStream pays per invocation for the size of
the graph. Measured, BuildStream 2.8.2, no remote, warm no-op `bst build`,
`import` elements each depending on 4 earlier ones:

| Elements | No-op wall | Resolving | Query cache |
|---|---|---|---|
| 1,516 | 6.3 s | 3 s | 1–2 s |
| 6,061 | 27–53 s | 18–24 s | 7–28 s |

Six runs of the 6,061 case over the day: five read 27–35 s, and the first
run after the container idled read 53 s, its query cache 28 s
([`noop-6061.txt`](graph-narrowing/noop-6061.txt)). The cost follows
**Σ over elements of the runtime-closure size** (17.5
million closure visits at 6,061), not N alone. A first `bst show` reading on
an empty cache suggested N^1.7; it came from one flat 12,000-wide top stack,
and with nested stacks the same graphs scaled near N^1.1, so never benchmark
with one top stack. A warm no-op makes
no pulls; a cold runner pays at least one `FetchBlob` per element per index
remote (about 50–100 s at 5,000 elements and 50 ms, read from the source, not
measured). The fdsdk cold capture spent about 1 s per element staging,
integrating and caching (132 s over 126 elements).

So a split costs its own closure plus one entry in the closure of everything
above it: a waist under 1,000 consumers adds about 1,000 entries, a leaf
almost nothing. Moves that add no element (Decouple, Weak, Cutoff, Recc) pay
no tax. The cheapest lever on the tax itself is to resolve less: a review
build can target only the re-keyed set, or use `--deps build` or `--deps none`
where the rest is known cached; `UX-1800` prints that target list from a
diff. `UX-1811` (open) would fit the tax from `pipeline_overhead`.

## 6. Components built twice, tests on and off

*Sections 6 and 7 are read from source (BuildStream 2.8, buildbox 1.4.34,
LLVM release/22.x), not run, but for a figure that names its row.*

The same contradiction one level down: tests need more dependencies than the
library; in the library's key their churn re-keys everything above it, in a
second build the compile is paid twice. Resolutions, cheapest first:

1. **recc on both builds**, so the second's compiles hit the first's action
   cache. Needs `action-cache-enable-update`, `RECC_PREFIX_MAP` or
   `RECC_PROJECT_ROOT` (the build root embeds the element name), and a
   tests-on configure that leaves `config.h` and flags alone.
2. **A leaf check element**, either with installed tests (the library
   installs test binaries into a `tests` split domain, the GNOME layout) or
   out-of-tree tests compiled against the installed library. The heavy
   dependencies re-key only the leaf.
3. **The cached build tree**: `cache-buildtrees: always` plus a plugin that
   stages another element's build tree; no core or community plugin does.

*Next:* a leaf test is not a gate, so the merge lane targets a nested stack
of every `*-check`; failed builds are cached, so the gate needs
`--retry-failed --on-error continue`; installed and out-of-tree tests need
upstream patches per component.

## 7. recc and the jobserver

They compose: recc removes work, the jobserver redistributes what is left.
No remote deployment is needed. With `remote-apis-socket` and no remote,
BuildStream's own buildbox-casd serves the socket with an action cache on
disk that outlives `bst` runs on that machine.

| Level | Configuration | Gives | Catch |
|---|---|---|---|
| Local | `remote-apis-socket` with `action-cache-enable-update: true`; recc staged as a build dependency | a per-machine action cache | refused when the project has a remote artifact `storage-service` and no `action-cache-service` |
| Shared | plus an `action-cache-service` with `push: true` | hits across agents and CI | any REAPI server |
| Remote execution | plus an `execution-service` | compiles elsewhere | the jobserver traps below |

What the last two rows cost and gain, and what is built of them, is in [recc-cache-and-farm.md](recc-cache-and-farm.md). A ThinLTO link's
backends go to the same farm (`UX-3180`). Their job paths carry lld's pid, and so does the action, so a later link
is answered from the action cache only where its pid is the same.

Run recc **cache-only**: `RECC_CACHE_ONLY=1` and
`RECC_CACHE_UPLOAD_LOCAL_BUILD=1` (it defaults to 0, and nothing is stored
without it). recc is a child of make, so a miss compiles under the token make
already holds. A hit still runs `compiler -M` to find its inputs, so a hit
costs a preprocess and a miss a preprocess plus a compile; the win nets out
only above some hit rate, and C++ gains the most.

Two traps:

- **casd also serves execution.** BuildStream starts it with
  `--buildbox-run --jobs=builders×max-jobs`. A recc without cache-only sends
  compiles there, outside the sandbox tree Plane 2 hooks (`UX-1813`); each
  recc waits on its own token, so the pool still bounds them (`UX-2218`).
- **`RECC_USE_JOBSERVER` returns the token while casd compiles on the same
  host**: 13 compilers on 4 slots. It reads only `fifo:` auth, which a sandbox
  whose make is 4.4 or newer gets (`UX-878`, `UX-1862`). The capture turns it
  off in a sandbox that joins the pool (`UX-3181`).

**lld and DTLTO.** lld 22 already probes its own ThinLTO cache under DTLTO
and leaves cached backends out of the job list, so the distributor needs no
cache. What is missing is persistence: `--thinlto-cache-dir` dies with the
sandbox (`UX-1814`). A REAPI lookup would never hit, because job paths embed
lld's PID.

## 8. The rows

| Row | Feature | Needs a capture? |
|---|---|---|
| `UX-1800` | each element's key-change rate from the project's history | no |
| `UX-1801` | expected rebuild cost: blast × rate × duration, by cause class | durations |
| `UX-1802` | read-set classes per declared edge | Plane 2 |
| `UX-1803` | a split what-if | Plane 2 |
| `UX-1804` | interface churn and version stamps in a source repository: `bga interface-churn` | no |
| `UX-1805` | which source subtrees an element's build opened | Plane 2 |
| `UX-1806` | key-coupling lint | no |
| `UX-1807` | cutoff potential: identical artifacts under different keys | two captures: `bga cutoff` |
| `UX-1808` | recc potential (compile share × rate), then its hit rate and cost per element | Plane 2; recc metrics for the second half |
| `UX-1809` | test-phase read sets | Plane 2 |
| `UX-1810` | twice-built components paired | Plane 1 |
| `UX-1811` | the per-invocation tax fitted against the closure sum | several captures |
| `UX-1812` | a recc arm beside the jobserver: off, cold, warm | owner host |
| `UX-1816` | the non-strict review lane read against the strict merge lane | two captures of one commit |
| `UX-1813` | compiles that ran in casd's execution pool, flagged | Plane 2 |
| `UX-1814` | a ThinLTO cache that survives the sandbox, read beside `UX-1653` | pinned lld 22 |
| `UX-1815` | the move scorer: `bga moves` | no; more moves with them |

`UX-1800` and `UX-1806` need no capture and run on the project checkout,
`UX-1804` on an upstream clone; with `UX-1801` they are the first slice.

## 9. Readings

**How stable the kernel's interface is** (`UX-1804`), over a blobless clone of
`gregkh/linux`, `include/uapi/**` and the top `Makefile`:

| Range | Commits touching it | Releases touching it | Without the stamp |
|---|---|---|---|
| `v6.18..v6.18.41` | 81 of 10,600 | 41 of 41 | 28 commits, 15 releases (36.6%) |

The stamp is the `Makefile`, whose `SUBLEVEL` moves each time. So the declarations
of a kernel pinned to its stable releases hold still at about two updates of three, and the
split pays there only if the stamp stays out of the interface's key.

The fdsdk replay of §1, from a checkout at `cc867253`:

```console
$ bga churn fdsdk --since 2025-12-05T08:00:00Z
```

The prototype's replay, reproduced byte-identical to
[`churn-out.txt`](graph-narrowing/churn-out.txt) on 2026-12-05 (Python 3
with PyYAML; `--since` takes a time, so it is pinned to the original run's):

```console
$ git clone https://gitlab.com/freedesktop-sdk/freedesktop-sdk.git fdsdk && git -C fdsdk checkout cc867253
$ python3 docs/design/graph-narrowing/fdgraph.py fdsdk graph.json
$ python3 docs/design/graph-narrowing/churn.py fdsdk graph.json 2025-12-05T08:00:00Z rows.json > churn-out.txt
```

A bare date (`2025-12-05`) reads from that date at the current time of day,
so the window moves with the hour the command runs: run after 10:38 UTC it
drops two commits of 2025-12-05.

The no-op timing, BuildStream 2.8.2 in a venv, bubblewrap from apt:

```console
$ python3 docs/design/graph-narrowing/gen_noop_project.py 6000 4 c6000
$ cd c6000 && XDG_CACHE_HOME=$PWD/.cache bst --no-interactive build all.bst   # cold, once
$ XDG_CACHE_HOME=$PWD/.cache bst --no-interactive build all.bst               # the warm no-op
```

`6000 4` gives 6,000 `import` elements, each with `depends:` on up to 4
earlier ones, 60 stacks of 100 and one top stack: 6,061. `1500 4` gives the
1,516 case.
