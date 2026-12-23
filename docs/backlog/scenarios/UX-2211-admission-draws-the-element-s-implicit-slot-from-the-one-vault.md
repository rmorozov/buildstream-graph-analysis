# UX-2211: admission draws the element's implicit slot from the one vault

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** UX-2210, UX-1931 | **Found by:** Ruslan, 2026-12-15 (the BuildStream integration analysis) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_the_patched_pool_seeds_its_full_width.py

The guard covers the MVP slice, all of this row that landed.

**Partial:** the patched slice landed (`d6e50eb8f`: the patched seed is `max(0, capped_width-1)`); the unpatched half was retired by `UX-2611`.

## Motivation

`UX-1005`'s admission takes one token from its own FIFO, `BST_TRACE_ADMISSION_POOL`, sized to the jobserver
width, while the recipes' `make` draws from the vault: two pools metering one CPU. The vault cannot see a
`notparallel` element (pinned at 1, no auth, `UX-2016`), and the make inside an admitted sandbox still counts
an implicit slot the vault never lent. The single-jobserver goal needs one pool before any BuildStream patch.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py` (`run_admitted`, the admission client), `tools/jobserver/admission.py`,
`tools/jobserver/controller.py` (the seed), `tools/bst_native_build_tracer.py` (pool sizing),
`docs/design/jobserver-protocol.md` (the pool, the actors, the invariant)
guards: the jobserver harness walk extended with an admitted sandbox per kind (pinned, make, ninja)
gap: admission and the vault are two pools
track: from UX-2210's Decision

## Required Fix

The admission token comes from the vault and is the implicit slot of the element's top client; the vault seeds at
`ceiling`, not `ceiling - 1`, since every implicit slot is now lent explicitly; a pinned element holds its one
token for its sandbox's life. The separate admission FIFO goes.

**Invariant:** at every tick, tokens held by admitted sandboxes plus tokens held by their clients plus the vault
equal `ceiling` (the conservation row of `jobserver-protocol.md`, with admission inside it).

**MVP slice (Ruslan, 2026-12-15):** under `--bst-patch jobserver` the merge is built in: `UX-2213`'s builder token
comes from the vault, the shim's admission FIFO stays off and the vault seeds at `ceiling - 1` whatever `--builders`
says (bst's first build is the free implicit slot, so `ceiling - 1` tokens give `ceiling` slots; UX-2210's
Decision). The patched-mode seed
and the admission switch-off ride the MVP; admission drawing from the vault in unpatched runs comes after.

## Decision

Round 245, design only; the build waits for lane T (`UX-1931`), which redesigns signals and stdio in the same tracer.
Architect: the session (opus). Prototype on main 400aa292e, scratch tree: 169 lines added, 13 removed, 7 files.
Version 2: the breaker's pass (`## Attacks`) changed the lines marked `v2`. The owner's fork is its last line.

**The premise moved.** The Motivation's second FIFO is gone since `UX-1005`'s verifier fix: `BST_TRACE_ADMISSION_POOL`
*is* the vault. Two pools remain in the accounting, five ways, each measured on main:

```text
1 hang     Broker lends to an element whose decision row exists, and the shim writes that row before it is admitted:
           every token sits in the proxy of a sandbox still waiting for one. Real Pool, real shims, fake bwrap, 15 s bound:
             width 8, 2 elements  6/6 HUNG   admitted 0  proxies {'e0.bst': 7}  vault 0  pool 7
             width 4, 2 elements  2/6 HUNG   admitted 0  proxies {'e0.bst': 3}  vault 0  pool 3
             width 8, 16 elements 4/6 HUNG   admitted 0-6
           pool == ceiling - 1, so no tick adds and nothing ends the wait. This shape fits UX-2355's 82 minutes.
2 width    every implicit slot is lent and the vault still opens and caps at ceiling - 1: one core never used
3 own      own = pool + J counts each admitted sandbox twice, and each waiting one once: own 23 at pool 7, target 8
4 memory   MemoryGate's jobs = pool + live + 1 + 1 counts the admission token and its sandbox: 17 jobs where 9 run
5 loss     the token has no acquire row: TERM or KILL to an admitted shim: vault 0/1, no row, never refunded
```

```text
Route:     One client, one vault, no second queue. Under admission the shim's first act, before it writes any row, is to
           exec `bga-token admit --pool VAULT --ledger L --element E -- <the shim, its argv>` in its own pid. admit waits
           for one byte with no deadline, writes `acquire` (tool `admission`, tokens 1), forks the shim, writes `release`
           at its exit, then writes the byte home, by token.c's existing order. The forked shim is today's unadmitted
           shim, unchanged. So a decision row, an invocation row or a `.done` marker exists only for a sandbox that
           holds its token, and every reader of those files (Broker, MemoryGate, joined_load, Plane 2) is right with no
           change of its own (the ledger's readers are not: Files, v2). The held token is the implicit slot of the element's top client; a pinned element holds
           it alone. The vault opens at max(1, floor(ceiling x share)) and moves in [1, ceiling]: at 1 a sandbox always
           runs, as stock's implicit slot gives; a typed seed is floored at 1 too (v2). own = pool, target = capacity
           (patched: pool + 1). MemoryGate takes its implicit count as a number: live (stock), 1 (patched, UX-2610), 0 (admission).
           Ranking goes: AdmissionBroker, requests.jsonl, the admission proxies, structural and cached-log ranking.
           v2: a shrink while sandboxes wait uses UX-2221's withdraw ticket: admit, at release, takes one and keeps the
           byte. The controller TERMs the waiters at close; admit handles a TERM ignored on entry, and refuses a parent
           that is pid 1 or the capture's keeper. BGA_ADMITTED carries admit's `pid:start`, checked against the ppid.
           Admission refuses `--plan` and `--jobserver-pool fixed` (exit 2), as the patch does.
Rejected:  - Reorder only (the decision row after the grant, the rest kept). It ends the hang and leaves 2, 5 and the
             hoard: the Broker still lends a running element max_jobs - 1 tokens it may not use, for its sandbox's life.
           - Rank admissions and recipe draws in one Broker queue. Tokens still pass through per-element FIFOs, so a
             token is idle in one while another waits; ranking has lost on each reading taken (Graviton 202-217 s against 182 s,
             x64 +33%), and the surface kept producing rows (UX-1527, 1645, 1880, 1884, 2355).
           - Free slot for the first sandbox, seed ceiling - 1 (the patch's form). bst has one scheduler to know who
             is first; N shims would need a second shared counter.
           - Keep the client in Python. Signals land between its read and its row; token.c already closes those windows.
           - Release before the sandbox ends, or lend a pinned element more than one: neither names a slot in use.
Files:     tools/jobserver/client/token.c (admit), tools/native_trace/bwrap_shim.py (the exec; run_admitted,
           _admitted_via_broker and the request writers go), tools/jobserver/controller.py (floor, most, own,
           the quiescent refund), tools/jobserver/memory.py (implicit), tools/jobserver/_io.py (open_jobserver's
           most), tools/jobserver/lifecycle.py, tools/jobserver/shutdown.py, tools/jobserver/admission.py (deleted),
           tools/jobserver/cached_logs.py (deleted), tools/jobserver/__init__.py, tools/jobserver/ledger.py
           (admission waits from the acquire rows' wait_s; the per-tool waits leave tool admission out),
           v2: tools/vcpu/checks.py (C2, C3), the width, hold and by_element readers (tool admission apart),
           tools/jobserver_preflight.py (one fd set), tools/bst_native_build_tracer.py (seed, refusals; ranking out),
           docs/design/jobserver-protocol.md (version 9), docs/guides/jobserver.md, tests/jobserver_harness.py
Size:      about 300 added, 600 removed
Guard:     tests/unit/test_admission_draws_from_the_vault.py: the seeded walk with an admitted sandbox per kind (pinned,
           make, ninja) and the faults below, V + H_admission + H_clients + D == pool <= ceiling at every step; the two-
           element race above at widths 1, 4, 8 completes; no decision row without an open admission hold; and the
           quiescent refund fires on a lost last token, and a healthy walk (0.05-0.1 s sandboxes, 1500 idle processes)
           writes no `leaked` row
Mutation:  open at ceiling - 1; write the decision row before the exec; a second FIFO; own = pool + J; floor 0; the
           release row after the byte; the refund without the child test, the
           switch count, or the open-hold veto; BGA_ADMITTED as a bare 1. Each must redden one named case
Class:     product
Invariant: V + H + D + X == pool, 1 <= pool <= ceiling, H the open acquire rows' tokens (admission and clients), X the
           tokens a KILL took between a read and its row (v2: X is not zero; `final` reports it, `balanced: false`); and every
           live sandbox is the child of one live admit that holds one token. So jobs running <= ceiling
Proof:     who holds an admission token: the admit process, by its own acquire row, keyed (pid, pidns, start). Only it
             writes its release; the audit refunds it once that pid with that start is gone (kernel state).
           has its sandbox ended: a killed admit takes it along. The forked child sets PR_SET_PDEATHSIG KILL and checks
             getppid before its exec; buildbox-run passes bwrap `--die-with-parent`. So pid gone means sandbox killed.
           does a waiter outlive its build: admit sets PDEATHSIG TERM on itself, held like any signal: with nothing
             held it leaves, with a token it sends it home.
           is a token lost for good (a KILL between the read and its row): only the last one is repaid, so a loss costs
             width and never a hang. v2, all four, on three audits in a row, 1 s apart: the ledger was read and no hold
             is open; the vault reads 0; every admit (by /proc/pid/exe's dev:ino) is in state S with no child; and they
             are the same admits with unchanged context switches. A waiter that took a token has run, so its count
             moved, however the scan raced it. On a full disk no row exists and the last three carry it.
           can admission deadlock: an admitted sandbox waits for no second token (its top client runs on this one, a
             wrapper's wait has a deadline), so it ends, and its token goes home. Not covered: bst's
             failure prompt STOPs the running groups, and its (s)hell then waits for a token; main waits there too.
Split:     A token.c admit and its fault cells (opus, medium); B controller, memory, seed, refusals (after A);
           C the ranking's removal and the documents (sonnet, after B). In sequence: all three write the tracer or its
           harness. After lane T lands; A re-reads its signal ownership first.
Question:  build this, or retire unpatched admission and keep `--bst-patch jobserver` as the one single pool. The
           architect recommends retiring it: the reading below. Retiring deletes `BGA_ADMISSION`, admission.py,
           cached_logs.py, run_admitted and the Broker's admission half, and closes UX-2355, 1880 and 1884 as moot
```

**The reading** (this container, 4 vCPU, bst 2.8.2, `--builders 16`, 3 interleaved repeats, all 30 rc 0, the 24
with a pool balanced; other fault drivers ran beside the first repeat, so it was not a quiet host; wall s, then the giant's mean width). `today` is main's `BGA_ADMISSION=1`, `one` the version 1 prototype:

```text
                 off                 auto                today                one                 patched
21-grant-order   37.2/41.8/37.7      50.7/52.4/46.6      67.4/75.7/63.7       50.0/50.1/45.3      49.1/51.3/47.4
   giant width   2.9                 2.4-2.8             1.0-1.3              2.8-2.9             2.8-2.9
13-mixed-graph   57.1/46.8/49.6      61.7/49.7/50.9      121.1/95.2/112.5     63.5/61.3/52.2      56.7/52.1/50.6
```

One pool wins back what today's admission loses, and is no faster than plain `auto` or the patch. Nothing beats `off`
on wall here. What it would add is the ceiling held on a bst the patch refuses. The pool opened at 3 of 4 (cgroup share).

### Reproduce

`docs/audits/data/round-245-one-pool/` holds the prototype and every driver as patches on `400aa292e`: `1-prototype`
(version 1, the tree the timings used), `2-first-refund` (what the breaker attacked), `3-refund-v2`, and `drivers`.
Only the machine's own paths were replaced, by `$S`, `$R` and `$REPO`. The trees, `$R` a checkout and `$S` a scratch directory:

```text
$ D=<this checkout>/docs/audits/data/round-245-one-pool; export S R
$ for t in base v1 p v2; do git -C $R worktree add --detach $S/$t 400aa292e; done
$ for t in v1 p v2; do git -C $S/$t apply $D/1-prototype.patch; done
$ for t in p v2; do git -C $S/$t apply $D/2-first-refund.patch; done
$ git -C $S/v2 apply $D/3-refund-v2.patch; cd $S && git apply $D/drivers.patch
```

**The timings.** `$R` at `400aa292e`; apt `bubblewrap busybox-static fuse3`; then:

```text
$ python3 -m venv $S/venv; $S/venv/bin/pip install buildstream==2.8.2 buildstream-plugins; (cd $R; $S/venv/bin/pip install -e '.[nix]')
$ (cd $R; PATH=$S/venv/bin:$PATH; bash examples/stage_runtimes.sh; bash examples/stage_cpp_toolchain.sh)
$ for i in 1 2 3; do for ex in 21-grant-order 13-mixed-graph; do for a in off auto adm one patched; do
    $S/one-pool/arm.sh ${ex%%-*}-$a-$i $ex 16 $a; rm -rf $S/cache-* $S/data-*; done; done; done > reading.txt
```

`arm.sh` holds the build command (`bga capture run ... bst --option giant_lines 1800 --builders 16 build all.bst`) and the
extraction from the report's JSON; `one-pool/reading.txt` is its output, one line a build, as `element:span/peak/mean`.
In the table `adm` reads `today`. The builds were not run again for this section.

**The faults**, rerun from the patches alone on 2026-12-22 (`cd $S`; `breaker/` drivers from `$S/one-pool/breaker`):

```text
$ python3 one-pool/hang.py $S/base 8 7 2 8 0.5 15       # width seed elements max_jobs sleep bound; six runs a shape,
    HUNG 2/6; `4 3 2 4 0.5 15` 3/6; `8 7 16 8 0.5 15` 6/6      the three shapes at once: 11 of 18, against 12 above
$ python3 one-pool/hang.py $S/v1 8 8 32 8 0.5 15        # also `8 8 2 8`, `4 4 2 4`, `1 1 4 1 0.3`: all done, balanced
    done 3.4s left 0/32, peak admitted 8, final pool 8 vault 8 balanced True
$ REPO=$S/base python3 one-pool/maink.py                # defects 4 and 5, and UX-2610's 17
    signal 15 vault 0/1 rows False    signal 9 vault 0/1 rows False    patched, pool 7: rss 1073741824x17 > 12 GiB
$ gcc -O2 -static -o bga-token v1/tools/jobserver/client/token.c; python3 one-pool/admit.py ./bga-token
    TERM waiting 0/0, TERM running 1/1, KILL running 0/1 with its acquire row, ledger ENOSPC 1/1
$ python3 one-pool/lost.py $S/v1 4 4 6                  # and v2: all four tokens stolen, six waiters
    v1 left 6 of 6 in 20.0s    v2 left 0 of 6 in 6.4s, leaked [1]
$ REPO=$S/p python3 race.py 1 6 0.1 1500 30             # attack 1: width workers sandbox_s idle_processes bound_s
    597 sandboxes, quiescent refunds 2, peak 3, surplus 2, balanced False
$ REPO=$S/v2 python3 race.py 1 6 0.1 1500 25
    248 sandboxes, quiescent refunds 0, peak 1, balanced True
$ sed -i 's/holds = None if self._holders is None else self._holders.refresh()$/holds = {}/' $S/v2/tools/jobserver/controller.py
$ REPO=$S/v2 python3 race.py 2 8 0.05 1500 30           # the hold veto cut out
    1150 sandboxes, 18 of 29 scans "none runs", quiescent refunds 0, balanced True
$ REPO=$S/p python3 say.py; REPO=$S/p python3 dbl.py emfile        # attack 2; v2 unmutated: one leaked row, 1 running
    leaked ['quiescent', 'pid'], 2 sandboxes at width 1, in both
$ REPO=$S/p python3 part.py 4 3 16 1                    # attack 3; 0 lost 4.0s, 4 lost 18.1s
    16 sandboxes of 1s in 16.0s, quiescent refunds 0, balanced False
```

Attack 3's `killwin.py` and attacks 4 to 8 are the breaker's own runs, not repeated here: `orphan.py 10 40 80 150 400`, `parents.py`, `shell.py`,
`psishim.py 4 12 0.5 15`, `c3.py`, `read.py`, `seed.py`, each with `REPO=$S/p` (or `$S/base` for main).

## Attacks

One breaker pass (opus, high, round 245) on version 1 and its prototype: 1 new High, 7 Mediums, 6 Lows. No pass has
read version 2; it is owed before any build.

```text
1 High    the quiescent refund mints with nothing lost: a waiter takes the token during the /proc scan. 1500 idle
          processes, 0.1 s sandboxes, width 1: 2 refunds, 3 sandboxes at once, surplus 2
          v2 prototyped, same driver: 0 refunds in 250, 1358 and 964 sandboxes; with the hold veto cut out, so that only
          the switch count stands: 0 in 299, 1156, 1356 and 1355, though 12-24 of 28 scans read "none runs"
2 Medium  the refund and the holder's own refund pay for one token (release row refused with stderr full; EMFILE)
          v2 prototyped: an open or unread hold vetoes; both drivers, 1 refund, 1 sandbox at width 1
3 Medium  partial loss is never repaid: 3 of 4 lost, 16 one-second sandboxes take 16.0 s against 4.0 s; 51 tokens lost in
          4000 KILLs at random instants. Accepted and named (X): a KILL in that window comes from outside the capture
4 Medium  a waiter outlives its build: parent dead before getppid, bst KILLed under a live buildbox-run, TERM ignored
          v2 answers in the Route, not run. On main the waiter always survives
5 Medium  bst's failure prompt: holders STOPped, the shell waits. Pre-existing, simulated; named in Proof
6 Medium  memory pressure cannot shrink the pool under waiters: 68 of 69 ticks `withdraw_held`; main 70 of 72
          v2 takes UX-2221's ticket, not run
7 Medium  readers: C3 passes a pool never drawn from once one admission pair exists; hold and width figures move
          v2 names the files, not run
8 Medium  a typed seed 0 can hang: v2 floors it, not run
Suspects  setuid bwrap clears PDEATHSIG before its own prctl; a cgroup-frozen admit may read S; bst under another uid
Held      exit code, SEGV, TERM, KILL waiting and running, ENOSPC, STOP/CONT; KILL of admit under real bwrap; two captures
          at once; 1000 waiters
```

## Out of Scope

The BuildStream patch. (The Decision removes `UX-1005` track C's ranking, which this row first left alone.)

## Acceptance Test

`tests/unit/test_admission_draws_from_the_vault.py`: a seeded walk with injected faults (`UX-1492`) over admitted
pinned and make sandboxes holds the invariant at every tick; mutation: seed at `ceiling - 1` or read admission
from a second FIFO, and the walk reds (container).

## Outcome (UX-2211 track, MVP slice only, 2026-12-15)

**Premise:** held for the MVP slice (the patched seed; the admission FIFO was already off, `bst_patch_refusal` refuses
`BGA_ADMISSION=1`). Admission drawing from the vault in unpatched runs, the rest of this row, is not done.

### The gap, measured

The guard run on `7b54da8bf`'s code (16 cores, `--builders 16`, max-jobs 8, `--bst-patch jobserver`):

```text
$ python3 -m pytest -q tests/unit/test_the_patched_pool_seeds_its_full_width.py     (at 7b54da8bf)
9 failed, 6 passed     patched seed 0 at share 1.0 and 0.5 (want 15 and 7); without --builders, 7 at 1.0 (want 15)
```

### The close, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_the_patched_pool_seeds_its_full_width.py tests/unit/test_the_auto_seed_opens_at_bsts_own_max_jobs.py
24 passed
```

Patched `--builders 16` and none: 15 / 7 / 0 at share 1.0 / 0.5 / 0.05; unpatched `--builders 16`: 0 and 0; unpatched
without: 7 and 3; a typed seed (5) and `n` (11) unchanged; `take_snapshot` seeds "0" unpatched, "15" patched.

### Mutations

| Mutation | Reddens |
|---|---|
| keep `cores - builders` under the patch (`cli.py` headroom) | 9 failed, 8 passed |
| keep the max-jobs clamp under the patch (`tracer.py` `seed_width`) | 2 failed, 15 passed |
| drop the 0 floor (`_io.opening_seed`) | 2 failed, 15 passed (share 0.05 reads -1) |
| `take_snapshot` drops `patched=` | 1 failed, 16 passed |
| `--jobserver=auto` spelling drops `patched=` | 2 failed |
| `--bst-patch=jobserver` spelling not read | 2 failed |
| `--jobserver auto` spelling drops `patched=` | 5 failed |
| `allow_abbrev=False` dropped on the tracer's `run` parser, or on the snapshot parser (verifier finding) | 2 failed, 15 passed (each) |

### Deviation

An abbreviated `--bst-p jobserver` is refused (exit 2) by `allow_abbrev=False` on both parsers, since `bga.cli` reads the flag as a token.

`opening_seed` takes no `patched` parameter: `main` passes `args.jobserver` where it passed `project_max_jobs`, so
`_io.py` is untouched. `seed_bound` reads "cores" (not a new value) when the share does not clamp, "cgroup" when it does.

## Outcome (round 248, 2026-12-23)

The unpatched half closes by removal. On the Decision's `Question:` the owner chose to retire `BGA_ADMISSION=1` and keep
`--bst-patch jobserver` as the one pool over builders and recipes (2026-12-22); `UX-2611` removed the mode. The Route above
was prototyped and never landed; its patches are in `docs/audits/data/round-245-one-pool/`. The patched slice stands.
