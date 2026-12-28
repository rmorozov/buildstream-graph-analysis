# A shared compile cache, then a compile farm

Designed 2026-12-24 (round 287) from Ruslan's direction of 2026-12-23: both a shared recc cache and remote execution, the cache first, and
the farm runs single compiles sent by recc, never whole elements. It serves R4 and R5. Every figure is from one 4-core container, with its
command in [commands.txt](../audits/data/round-287-recc/commands.txt); the servers ran on the same host, so the network was simulated.

A picture for the whole page: today each kitchen cooks every dish itself. The **shared cache** is a common freezer: a dish somebody has
cooked is taken out instead. The **farm** is a second kitchen: a dish nobody has cooked is sent out. Both add a corridor, and a
corridor has a length (the round trip) and can be blocked.

**The contradiction.** The cache removes work by adding a dependency, on every agent, on one server. With BuildStream's defaults
that dependency is harder than the work is: a dead cache fails builds that never use recc. So the first stage is less about the
hits, which work today with no code, than about losing the server cheaply. Resolving it brings the next one: once most compiles are
hits, the waits are network waits, and a pool that counts one token per core counts them as work (`UX-3183`).

**One machine stays whole.** Ruslan's condition, 2026-12-24: a build on one large machine must work as it does today, with no server and no farm.
So each stage is something a configuration adds: with no block in `buildstream.conf` bga opens no connection, says nothing and changes
nothing, and recc uses that machine's own cache. Each stage reads a build without it as an arm of its own.

## 1. The shared cache works today

A second machine (an empty BuildStream cache) took 257 of 257 compiles from the server and built `giant.bst` in 5.7 s against 10.6 s.
It is configuration alone: a `storage-service` and an `action-cache-service` in `buildstream.conf`, recc in cache-only mode.

**What a hit costs is distance.** A hit makes about three round trips (two to look up, one to fetch):

| round trip | second machine | against no server (10.6 s) |
|---|---|---|
| under 1 ms | 5.7 s | -46% |
| 10 ms | 7.8 s | -26% |
| 40 ms | 13.8 s | +30% |

So a hit pays when the compile takes longer than about three round trips. These units take 76 ms; C++ units take seconds. Put the cache in
the agents' own network and the question does not arise.

## 2. Which server

| server | cache | farm | for | against |
|---|---|---|---|---|
| **bazel-remote** 2.6.4 | yes, read here | no | one binary, Apache-2.0; S3, GCS or disk behind it; password, LDAP and mTLS, reads can be left open; counts hits | no farm; not BuildStream's artifact cache (its asset API is experimental) |
| buildbox-casd | yes, read here | a stand-in only | already in BuildStream's wheel | its own options name no TLS or login for clients |
| BuildGrid 0.9.9 with buildbox-worker | not run alone | yes, read here (section 5) | Apache-2.0, released 2026-12-21; its worker runs through buildbox-run, which knows the platform property a compile names its toolchain by | a scheduler to operate |
| Buildbarn | not run | yes | Apache-2.0; BuildStream documents its storage as an artifact cache | nothing read here says its worker knows that property |
| NativeLink | not run | yes | one binary for both | FSL-1.1: source-available, Apache-2.0 only after two years |

**Recommended: bazel-remote for the cache, twice**: one shared, and one on each agent in front of it. Moving to a farm later changes URLs and
costs one cold cache, since a farm reads and writes its own storage.

**Who writes.** An action result is trusted by its key, so whoever can write can change what everybody links. Recommended: CI builds of the
main branch write (`push: true`), review builds and developers read (`push: false`, 257 of 257 hits here), and the server enforces it.

## 3. When the server goes away

| the server | BuildStream's defaults | with a bazel-remote on the agent |
|---|---|---|
| is down at the start | every element fails after 9 s, one with no command too | the agent's own refuses to start: `UX-3271` sees it first |
| dies mid-build | each miss waits about 9 s twice, holding its token; 97 of 257 compiled in 200 s | the build finishes in 18.4 s |
| stops answering | 89 of 257 in 200 s | no better: 4 in 60 s |

Shorter retries alone are not enough. With them all 257 units compiled and the element still failed, readers included, because
BuildStream hands the element's own output to the dead server at the end. The agent's bazel-remote takes that output, answers misses and
uploads in the background. What was left, a server that hangs, is met by the health-checked proxy of
[the guide](../guides/shared-recc-cache.md#bound-the-wait) (`UX-3274`).

## 4. What bga measures

Per element, from recc's own file, beside the hits and misses it has:

| figure | from | row |
|---|---|---|
| lookups that failed | blocks less hits less misses: recc counts a failed lookup as neither (100 of 257 above) | `UX-3272` |
| time on the corridor | `query_action_cache`, `download_blobs`, `upload_*`, today unread | `UX-3272` |
| CPU saved | hits × the element's own CPU per miss, less what recc and `-M` spent; with no miss in the capture, priced from a named earlier one, or said to be unpriced | `UX-3272` |

Per build: **shared hits against local ones** (`UX-3273`). recc cannot tell them apart. casd stores one file for each result it did not have, so new
files less misses is the shared hits. **Bytes** come from the host's network counters: recc reports none, and casd's own metrics are off
under BuildStream.

**Time saved is never a sum of hits.** CPU saved is a sum. Wall time saved is two captures compared, or a what-if on the critical path.

bga runs no server. The cache and the farm are interventions, so they stay behind the boundary the jobserver has: an example, a guide, a
check before the build, and the figures.

## 5. The farm: single compiles

The Decision is in [`UX-3182`](../backlog/scenarios/UX-3182-an-element-built-here-cannot-send-its-compiles-to-a-build-farm.md). In short:

1. **Route.** The BuildStream patch keeps each element here and sends the toolchain tree ahead, by asking casd which of its files the farm
   lacks: casd uploads them as it answers. An empty farm took 1.0 s and 477 MB, once.
2. **Slot.** recc must not touch the pool, and neither may the process that waits for it: killed, it would leave the pool one token over for
   good. bga itself owns the loan. A small client around recc holds one connection; when recc starts to wait, bga puts one token in the
   pool, and takes one back when the client asks. If its connection closes, bga writes the loan off, and takes a token for it only when the pool
   shows one too many. Like a library desk that keeps the card, whoever loses the book.
3. **The second pool** (`UX-2278`) is bga's count of farm tokens. A loan needs one, so at most the farm's width plus the host's tokens are in
   flight, and the host's tokens bound what runs here, except for a while after compiles are killed or a loan is let go. A new loan pays the oldest finished one, so tokens are not carried back and forth.
4. **Fallback.** When the farm refuses and the project allows it, the client waits for its token and compiles here.
5. **Failures.** BuildStream keeps an element's failure in the cache and answers the next build from it. A farm's fault must not be kept so,
   and only the farm knows it for certain, so under the flag no failure of an element with a `remote-apis-socket` is kept. Its own errors are
   then built again too, and leave no build tree
   ([read](../audits/data/round-297-recc/farm/faults.txt), eight kinds of element).

An element for another CPU cannot build here, so it alone still goes to the farm whole, and the capture names it. Ninja before 1.13 gains no
width, and where it keeps every token until it exits its last compiles wait to be let go one by one: two ninjas took 11 s against 5
with nothing lent, and a minute where memory was short ([read](../audits/data/round-297-recc/farm/stuck.txt)). With such a ninja leave the flag off. How to switch it on: [the
jobserver guide](../guides/jobserver.md#compiles-on-a-farm).

Built, under a real BuildStream, bga's own pool of 4 slots and a stand-in farm that adds 1 s to each action
([commands](../audits/data/round-297-recc/farm/commands.txt)); one run an arm, `giant.bst` and `relay.bst` with 386 compiles between them beside
an element with no recc:

| | wall, s | reccs at once | compilers here at once | lent / closed | the books |
|---|---|---|---|---|---|
| no execution-service, so all here | 49.5 | 4 | 4 | none | balanced |
| the execution-service without the flag: whole elements | 99.2 | 20 | 1 | none | balanced |
| 24 farm tokens | 44.1 | 28 | 3 | 386 / 386 | balanced |
| 1 farm token | 114.5 | 6 | 3 | 364 / 364 | balanced |
| the farm fails every action | 29.7 | 4 | 4 | 386 / 386 | balanced |
| the farm fails from action 60 on | 31.5 | 27 | 4 | 385 / 385 | balanced |
| a lending client, then its make, KILLed | - | 33 | 4 | 262 / 257, 5 owed | balanced |

The seconds are no price of a farm: its compilers ran on the same four cores and each action waited 1 s more. The table reads the width and
the books.

"Farm refuses" ends in local compiles because the project allows it. Without that, the element fails, and
the next build builds it again. A plain make that is KILLed loses the tokens it held, and the books say so; it is the same with no farm.
With no flag, or no farm in BuildStream's configuration, a build is the same as before the flag existed: the same environments, files,
report keys and ledger rows ([read](../audits/data/round-297-recc/farm/off.txt)). The design was attacked three times and the build three times (35 findings on the design, each answered
in the row).

**Against a real scheduler** (`UX-3275`, [lines](../audits/data/round-316-grid/grid.txt)): BuildGrid 0.9.9 with a buildbox-worker of 1.4.32, on the same host, three
repeats an arm, every finished build's books balanced.

| | wall, s | |
|---|---|---|
| no farm | 52 | |
| 24 farm tokens | 70 to 75 | 28 reccs at once, 3 compilers here; each action waits 1 s more, on the same cores |
| the same, a worker that runs 2 at once | 312 to 316 | a full farm is slower than none: nothing sends its queue back here |
| one of two workers KILLed | 101 | BuildGrid gave it up after 30 s; after its default of 600 s, 674 |
| no worker at all | no end | with a queue limit of 20 s in BuildGrid each compile came back and ran here, 362 |

So whether the farm is a gain is decided by the farm: how many it runs at once, and how soon its scheduler admits that a worker is gone. Two real hosts
and a real network are still open in that row, and `UX-3391` is to say on the terminal that nothing comes back.

**ThinLTO backends** (`UX-3180`) lend nothing. A loan a backend broke the pool's width when the link was killed, and a link whose backends all waited held
the host's tokens for them. So a backend holds a *seat*: one of the N with no token in it. Its submission runs on a slot or token of
the link, which is free again after some 30 ms (read against a farm on the same host: a network adds the time to send its files), and its wait costs a process that sleeps. Three designs were attacked in turn; the row has what broke
each. recc is not used for it: it sends a list of variables, reads files of its own and holds its slot; `trexe`, of the same release, does what it
is told. The action carries the element's whole environment, secrets too: [the guide](../guides/jobserver.md#a-thinlto-links-backends-on-the-farm)
says so, with the readings.

## 6. The order

| stage | rows | gives |
|---|---|---|
| 1. a cache that is safe to lose | `UX-3270`, `UX-3271` | an example with two agents, the guide, the check |
| 2. what it was worth | `UX-3272`, `UX-3273`, `UX-3274` | the figures of section 4, the hang |
| 3. the farm | `UX-3182`, `UX-2278`, then `UX-3275` | compiles leave the host, the books balance |
| 4. links | `UX-3180` | ThinLTO backends on the farm |

`UX-3183` runs beside stage 2: it decides how much of a warm build's gain the jobserver keeps.
