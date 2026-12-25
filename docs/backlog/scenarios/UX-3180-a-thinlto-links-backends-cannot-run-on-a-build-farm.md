# UX-3180: a ThinLTO link's backends cannot run on a build farm

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-3182` | **Found by:** Ruslan, 2026-12-23 (recc with a shared cache first, remote execution after it) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_dtlto_backend_runs_on_the_farm.py`

## Motivation

`--jobserver-lto=dtlto` (`UX-1651`, `UX-1652`) starts one clang per backend, each under a pool token, all on this host. An
LLVM-sized link is one job on the critical path, and its backends are the part a farm could take: lld hands the distributor a
JSON file with each job's command line, inputs and outputs (LLVM's `docs/DTLTO.md`), which is what a REAPI action needs.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`bga-token dtlto`), `wrappers/ld.lld`, the farm route `UX-3182` opens
inputs: every backend remote; some remote and some local; a farm that refuses or dies mid-link; no socket in the sandbox
gap: the distributor runs local processes only
track: judgement

## Owner's choice

Ruslan, 2026-12-23: the farm runs single actions (`UX-3182`), so a backend is one action of the link.

## Required Fix

An architect's Decision, attacked by the breaker before it is built (`UX-1904`), on three choices. Who submits the action:
`recc`, `trexe` (both in the pinned buildbox closure, neither tried on a `-fthinlto-index=` compile), or the distributor
itself. What bounds the backends in flight, since a waiting one needs no local token. Whether an action cache can hit:
job paths carry lld's pid ([graph-narrowing.md](../../design/graph-narrowing.md) §7).

## Out of Scope

Caching ThinLTO backends on one host (`UX-1814`). Making DTLTO the default.

## Acceptance Test

On a 12-module link against a second buildbox-casd as the farm (`UX-2278`): the output is byte-identical to the local
one, the backends run in the farm, the link holds one token while it waits, and a farm killed or failing mid-link ends in local
backends or a named error, never a hang (container).

## Notes

Round 287, 2026-12-24: what bounds the backends in flight has an answer to reuse. `UX-3182`'s Decision lends a waiting compile's token
against a farm token; the distributor holds one token a backend and can do the same.

round 321, 2026-12-25: `UX-1653` is no longer a dependency; its open arm measures the value on 16 cores, not the mechanism. A frozen farm is `UX-3391`.

## Decision

The third. The first lent a token per backend and the second drove recc; `## Attacks` holds what broke each. Read on a real link before it was built: `## Worth`.

```text
Route:     `bga-token dtlto` sends a backend with the `trexe` beside the project's own recc, on a lender's seat, never a loan.
Submit:    on a slot or token: `trexe --no-wait`. Its end frees the place; it prints the operation, or the cache has answered.
Wait:      `trexe --operation --wait` on the seat alone. Two launches: 27 ms CPU on a place, 24 ms off it.
Seat:      `T` on BGA_LEND, `g`/`n` at once; `n` while a compile waits or N is out. No answer in 1 s: said, never asked again.
           The connection holds it until the cancel ends.
Settings:  RECC_SERVER, CAS_ and ACTION_CACHE_SERVER, the INSTANCEs, certs, token path, retry and timeout values, ACTION_SALT,
           CAS_DIGEST_FUNCTION, REMOTE_PLATFORM_*. recc's own logs and metrics are ignored.
           Any other non-empty RECC_*, any recc.conf, no trexe, or no RECC_FALLBACK_TO_LOCAL: compiled here, said once.
Env:       the element's whole environment is the action's, less RECC_*, BGA_*, BST_TRACE_*, MAKEFLAGS, MFLAGS, MAKELEVEL and bga's
           LD_PRELOAD. Another LD_PRELOAD keeps the link here. Same working directory on both sides.
Allowed:   common.args: lld's own words, -O*, -march=, -mtune=, never `native`.
Outputs:   trexe writes to a directory of the link's own; the distributor renames a file once rc is 0 and all are there, not empty.
Bad end:   anything else runs here on a place and that counts; the link sends no more, said once; `seat_end` has `bad`.
Slow farm: nothing left to start and a slot idle: the last one sent also runs here. First good wins, the other is ended or cancelled.
Killed:    TERM or a failed link: waits are killed, operations cancelled, 2 s at most.
Tokens:    the link keeps its slots' tokens to its end; no signal to `run`.
Report:    `farm.seats`, `farm.seats_bad`; most_out counts seats; lent_nothing skips the element; the farm line says its CPU lacks them.
Rejected:  recc: slot byte, recc.conf, a list of variables; saves one launch
           trexe's log for the operation's name: one launch, but a log is no interface
           oldest first: likeliest to be running already
Files:     tools/jobserver/client/token.c
           tools/jobserver/lender.py
           tools/jobserver/ledger.py
           bga/disclosure.py
           tests/unit/test_a_dtlto_backend_runs_on_the_farm.py (new)
           docs/guides/jobserver.md
           docs/design/jobserver-protocol.md
           docs/design/recc-cache-and-farm.md
           docs/design/graph-narrowing.md
Size:      about 390 lines
Guard:     the new file: UX-3182's Rig and a stand-in trexe, one test per rule; a seeded KILL and TERM walk beside a make
Mutation:  free the place before the submission ends; grant past N or past a waiting compile; skip the empty check; let trexe write
           in place; drop a variable; allow an unknown RECC_*; keep sending after a bad end; no take-back; no cancel
Class:     product
Invariant: UX-1651's; seats + loans at work <= N; backends here + submissions <= slots + held; without both flags all as today
Proof:     may I start one: a byte I read from the vault, or a slot
           is it away: its submission is reaped at rc 0
           have I a seat: my open connection
           is the output good: its size in my directory, after trexe is reaped
Split:     one track; breaker first
Question:  none
```

## Worth

A real link: 326 bitcode files of LLVM 22 (`Support`, `IR`, `ProfileData` and seven more), up to 56 imports each, 4 cores split between the build and a
stand-in farm, no network. Every link's bytes are plain lld's.

```text
                          alone   with a farm   that farm        all 4 cores here
2 cores                    44 s   31-33 s       2 cores          22 s
2 cores, debug info        65 s   44-46 s       2 cores          32 s
1 core                     93 s   41-44 s       3 cores          22 s
```

## Attacks

Breaker, design pass, on the prototype; one run an arm, pool 4. Each line is an input of the first guard.

1. High, bytes. `CCC_OVERRIDE_OPTIONS="+-fno-function-sections O0"`: rc 0, x.so 57daef73 here, 67ce13a8 by the farm. recc does not
   send it. `RECC_REMOTE_ENV_CCC_OVERRIDE_OPTIONS="# O0"`: rc 0, 7c2fb818 against 67ce13a8.
2. High, tokens. TERM of lld with 9 loans out beside a make of 330 jobs: 13 jobs at once on a pool of 4 until the make ended, 15 s.
   The distributor returns its tokens, the clients leave as `owed`, and `gone` is collected only from a vault above the pool.
3. Medium, bound. Four links, N=2, 4 s an action: 60.6 s against 32.3 with no farm, no clang here 84% of the time. Two links: 25.0
   against 16.3, 35%. Each link's queued backends hold the host's tokens: the rejected "a full farm idles the host".
4. Medium, toolchain. `--thinlto-remote-compiler=./clang`, a compiler the element built: rc 0 here, rc 1 by the farm
   (`execvp ./clang`), with RECC_FALLBACK_TO_LOCAL too.
5. Medium, hidden files, through `--thinlto-remote-compiler-arg`. Outputs lost at rc 0: `-gsplit-dwarf` (.dwo),
   `-fsave-optimization-record`, `-fstack-usage`, `-save-stats`. Input missing: `-fbasic-block-sections=list=F`, rc 0 here, rc 1 there.
6. Medium, settings. RECC_INVALID_INPUT_PATHS_REGEX=.* with a wrapper cap of 2: 6 clangs here against 3; a dead farm with fallback
   the same. RECC_PASSTHROUGH also runs here, counted away. An empty RECC_DEPS_EXCLUDE_PATHS over a recc.conf that sets it: recc
   still excludes, `recc_has` reads "off" (traced), the link ends rc 1.
7. Medium, the report. Three backends on the farm: the element's CPU reads 0.11 s against 5.16 s and no finding says why. A recc with
   no child is `neither`, so `m_only` is 0; with metrics, "tree and metrics disagree: m_only-hits=0 vs execute_remote=3".

- low · `tools/jobserver/client/token.c` · identity · the final row reads `balanced: null` after a KILL, `true` with no farm · `KILL the distributor, N=4`
- low · `tools/jobserver/client/token.c` · capacity · a full local disk is booked as `farm_fault` · `a 700 kB build directory`
- low · `tools/jobserver/lender.py` · identity · loans go to a vault the link does not read · `make -j4 inside, its own jobserver`

Held: an empty object, also from the action cache on the next link (compiled here); a repeated pid with other content; a full disk
(rc 1); `-march=native`, plain or in an @file (recc runs it here); N=1; a pool of 1; KILL or TERM of lld, distributor, client; KILL
of recc; SIGUSR1; argv and environment without the flags.

Second pass, on the prototype with seats; one run an arm, pool 4.

8. High, bytes. recc reads `<prefix>/../etc/recc/recc.conf`; the distributor reads `<prefix>/etc/recc`. With
   `remote_env_CCC_OVERRIDE_OPTIONS=# O0` in the first: rc 0, x.so 281f025f by the farm, 81fb8787 here, nothing said.
9. High, bytes. The tree's `clang` is a script that adds `$EXTRA_CFLAGS`; the element sets it to -O0: rc 0, 281f025f here, 81fb8787 by
   the farm. The refused environment is a list of names, and a wrapper (ccache, nix) reads its own.
10. Medium, bound. N=24 on a farm that runs 2 at once, 4 s an action: 45.5 s against 8.1 with no farm, no clang here at all. The loss
    grows with backends / the farm's real width. With N=2 on the same farm: 12.6 s.
11. Medium, farm. KILL of four links at N=4: 4, 8, 12, 16 actions alive with no seat out; two TERMs: 4, 8. On a farm 4 wide the next
    link took 41.7 s against 11.0. It recovers once they drain. N bounds connections, not the farm's work.
12. Medium, width. lld keeps its threads after its slots' tokens went back. One link of width 3 beside a make: 6 runnable threads for
    2.3 s. Four staggered links with 300 MB of debug sections to compress: 7, over 4 for 4.9 s. No farm: 4, and 5 for 0.1 s.
13. Medium, policy. A recc that exits 130, which it does when the farm answers CANCELLED: with no RECC_FALLBACK_TO_LOCAL, 13 of 13
    backends reran here, rc 0, no `farm_fault` row.

- low · `tools/jobserver/client/token.c` · identity · `run` obeys the owner signal from any process, with no farm too: 7 clangs on a pool of 4, books balanced · `sigqueue(run, SIGRTMIN, 0x6261) six times`
- low · `tools/jobserver/client/token.c` · identity · the exe check also passes a `relay`, which passes the signal on and its make ends, rc 162 · `the same signal to a relay`
- low · `tools/jobserver/client/token.c` · ordering · one lost worker's 3 simultaneous faults stop the link's sending: 8 seats used against 16 · `the farm fails its first 3 actions`
- low · `tools/jobserver/lender.py` · scale · compiles queue behind seats with their tokens in hand, 11.6 s at most, no clang here · `N=4, 12 s an action, 20 recc compiles`

Held: attacks 1, 2, 4, 5, 6; reruns stay in a cap of 2; compiler by bare name; HOME and XDG clang configs; `-Ofast`; a hidden sample
profile (rerun here); a link refused seats while compiles wait; nothing let go with seats out.

Third pass, on the built code after the first attack on it (`f082156f9`); numbers go on. All closed, each in `## Outcome`.

14. Medium, capacity. Each waiting trexe has 15 threads. At `pids.max` 4 to 8, where the link alone ends with 0, it ended with 1: a fork of the
    distributor or of a compiler failed. A real link of 12 modules at N=12: rc 1 at 82.
15. Medium, signal. A copy that a terminal stopped (`stty tostop`), or that is deaf to TERM: the link hung with the farm's result in, after Ctrl-C too.
16. Low, identity. The KILL of a copy's group came after its leader was reaped, when the pid may be another's; the janitor's the same.
17. Low, farm. A cancel's own 2 s never came in an element that blocks SIGALRM.
18. Low, farm. An operation's name was cut at 255 bytes: neither waited for nor cancelled, nothing said.

- low · `tools/jobserver/client/token.c` · capacity · a trexe that cannot start a thread can hang its 30 s, so such a link is late, not wrong (32.9 s) · `pids.max 82, N=12`
- low · `tools/jobserver/client/token.c` · identity · the janitor of a KILLed link may end a group whose leader died in the same ms (reasoned) · `KILL of the link as its copy ends`
- low · `tools/jobserver/client/token.c` · ordering · a stop of the link's group does not stop the copies, which are in groups of their own (reasoned, not run) · `Ctrl-Z in bst shell`
- low · `tools/jobserver/client/token.c` · capacity · an output in another btrfs subvolume passes the rename asked and is a bad end later (reasoned, not run) · `-o sub/x.so, sub a subvolume`

Fourth pass, on the third's fixes alone (`e04487433`). 19 to 22 closed, 23 known; each run on stand-ins.

19. Medium, ordering. A real error had its second try after every backend that came back: 12 jobs, 11.4 s to fail against 2.4.
20. Medium, identity. A backend that never went to the farm is in no group. A KILL of its script alone left the compiler writing beside the
    second try: rc 0 with an empty object, from a compiler that writes in place.
21. Medium, signal. Attack 15 again: a stopped copy, and another copy that failed: the link hung though the farm would have answered.
22. Medium, narrow. A link that got no seat failed at the one `pids.max` where its janitor was the process too many.
23. Medium, capacity. Two links under one `pids.max`: one with no client of its own fails beside the other's (76 and 78 of 70 to 80, N=4). A link cannot
    see another's clients.

- low · `tools/jobserver/client/token.c` · ordering · a submission that ends late in the quit's 2 s has its cancel KILLed, so the farm runs that action for nobody · `SUBMIT_S a little under 2 s, a copy that fails`
- low · `tools/jobserver/client/token.c` · scale · the quit waits for the longest copy: 3 of 4 slots idle for 14.5 s, 7 backends queued (16.9 s against 15.8 without the wait) · `one copy of 15 s, another that fails`

Fifth pass, on what closed 19 to 22 (`96c391f89`). Closed.

24. Medium, capacity. A backend that a signal ended was not tried again (20's first fix), so a memory limit that only the farm's clients exceed failed
    the link: 170 MB, a compiler of 150: rc 1, 0 with no farm.

Sixth pass, on what closed 24 (`25bf3bf77`). Closed.

25. Medium, identity. Where a sandbox refuses `waitid` the janitor hears of no group's end: after 16,000 backends it KILLed 32 of 318 groups that were not
    the link's, one a pid that came round.
26. Medium, signal. A backend here that reads the terminal was stopped (SIGTTIN), and the link hung.

- low · `tools/jobserver/client/token.c` · signal · a copy whose wrapper is a dash with job control on, on a terminal, stops itself; with no good result of the farm's the link waits · `set -m in the wrapper, a farm that fails`
- low · `tools/jobserver/client/token.c` · identity · a compiler wrapper that starts `setsid` leaves its first try beside its second: 8 compiles for 4 jobs, right objects · `exec setsid in the wrapper`
- low · `tools/jobserver/client/token.c` · ordering · a janitor with no CPU for some 139 backends may miss that a group ended (measured on the socket, not seen) · `278 messages unread`

## Outcome

**Gap, measured.** At `a1ca0be3b` the distributor starts local processes only: the 326-file link of `## Worth` on 2 cores beside an
idle farm of 2 takes 43.2 s and sends nothing.

**Close, measured.** The same link on this build, one run an arm, 4 cores split between the build and a stand-in farm (casd 1.4.7), no
network, `RECC_ACTION_SALT` new each time so nothing is cached. `SP/meas/arm.py`'s copy:

```text
plain lld, 4 cores                 20.4 s                            506a0f9ae3f5
alone, 2 cores                     43.2 s                            506a0f9ae3f5
2 cores + a farm of 2, N=4         31.7 s   110 seats, 0 bad         506a0f9ae3f5
the same, bga's own LD_PRELOAD     31.5 s   110 seats, 0 bad         506a0f9ae3f5
alone, 1 core                      88.0 s                            506a0f9ae3f5
1 core + a farm of 3, N=12         39.9 s   218 seats, 0 bad         506a0f9ae3f5
```

Books balanced in all. **Mutations** (count: tests reddened, most of 133 tests):

```text
free the place before the submission ends 8   keep it while the farm works 14       grant past N 3
grant past a waiting compile 1                loans past the seats 1                 a second seat on a connection 1
take an empty object 2                        trexe writes in place 26               the copy beside writes in place 10
the losing copy is not ended 1 (*)            drop a variable 13                     drop empty ones 3
allow an unknown RECC_* 21                    ignore recc.conf 4                     one of a pair is not the other's 5
any UTF-8 3, length 1, name twice 1           any LD_PRELOAD 1, refuse bga's own 1   any flag 9, any file 5
no fallback asked for 1                       send on after a bad end 7              no take-back 3
a submission has no end 1                     a cancel has no end 1                  the seat ends before its cancel 2
cancel nothing 9, not a broken wait 4         TERM waits for the farm 1 (*)          no janitor 3
the directory outlives the link 1 (*)         trexe outlives a KILLed link 2         `B` not said 6, not counted 7
ask a mute lender again 1                     open with no lender 2                  report keys always there 1
lent_nothing names a link that sent 1
```

(*) green at first; the test that reddens it was added.

**Deviations.** 1. 452 lines of code in the three files before the attack below, not about 390 (comments and blanks not counted). 2. The prototype refused
any LD_PRELOAD list, so no captured build would have sent a backend; bga's own list now passes. 3. The link also stays here when a
backend's command does not name its outputs, an output is absolute or holds `..`, or an input holds `:`.

**Not covered.** No real farm and no network. A KILLed distributor cancels nothing on the farm (attack 11), nor does a submission
ended before it said its operation. Attack 12's threads of lld are as they were.

**The attack on the built code.** One High, seven more, and guards that no mutation reddened. On real links of 12 modules with a compiler that is a
shell script, a stand-in farm of 2 and one slot: a KILL of the copy ended the link with 1, now 0; a copy that lost still wrote after its
link's directory was gone, now nothing is left; `-o` on another filesystem stays here and says so. x.so is plain lld's in each, 9115cd810104.

```text
the copy here was ended by its pid, not with its children   a group of its own, TERM, then KILL of the rest; the janitor after a KILL
a copy that fails failed the link                           one more try here, no bad end of the farm (one rule with attack 14 now)
an output on another filesystem                             asked by a rename that cannot succeed; the link stays here
`inputs`, `outputs` were read with no farm                  only where BGA_LEND is set
a cached action's stdout was taken for an operation         the outputs first
a cancel outlived a KILLed distributor                      an alarm of 2 s
RECC_SERVER as host:port; RECC_REQUEST_TIMEOUT on a wait    http:// as recc adds; not told to the wait
seats took the last descriptors                             8 are kept; no file for the answer is no bad end
```

**Its mutations**, as above; the first two and the headroom were green until their test was made to see them, and all are red now: TERM to the leader alone 1,
no group 3, no janitor's KILL 1, it is a bad end 3, no rename asked 1, lists read with no farm 16,
stdout first 1, no alarm 1, no `http://` 6, the timeout told 1, no headroom 2, no file is a bad end 1, a seat never closed 1, `farm/recc` not skipped 6, `common.inputs` not
sent 1, the oldest taken back 1, an absolute input under the cwd 1, `:` in a common input 1 or the cwd 1, `B` with no seat 1, each `seats` key undisclosed 1.

**The third pass.** One rule for 14, `farm_quit`: a backend here that fails beside a client of the farm, or a fork that fails while the link has any process of
the farm's, is not yet the link's failure. The link sends no more, ends its clients in 2 s, starts nothing until they, the copies and the janitor are gone, then
runs that backend once more. It ends as the link alone does at `pids.max` 2 to 8 on one slot and 8 to 13 on four; real links of 12 modules, N=12, at `pids.max` 60 to 88
with 0 and plain lld's x.so. The 326-file link in turn with `f082156f9`'s: 37.8 s and 36.8, 120 seats and 106, 506a0f9ae3f5 both. 246 random links and ends: 0 bad. Mutations:

```text
14  beside a client 8, no process of the farm's and tried again 2, a fork 4, tried for ever 1, starts beside
    clients 7, waits go on 8, the janitor stays 2, the other copies end too 1, a wait's fork 1, a cancel's 1, unsaid 1, a bad end of the farm's 2
15  no KILL 1, no TERM on a stop 2       16  after the reap 5, no KILL 1, the janitor not told 5       17  left blocked 1
18  255 bytes 1, a cut name used 1, one past 131059 bytes (trexe's longest argument) unsaid 1
```

**The fourth pass.** 19: what comes back goes below the one that failed. 20, 24: every backend here is in a group of its own while the link
has a process of the farm's, so its second try starts beside nothing. 21, 26: a copy ignores
SIGTTOU and SIGTTIN. 25: such a link stays here. 22: the janitor counts as a process of the farm's. A TERM in the quit leaves a copy its 2 s. Each undone reddens its test, 1, and 20's 4. 259 random links and ends, 121 of
them leaving the farm: no hang, wrong byte, process or token left. 179 tests, 26 s on three processes. The PR's review: `RECC_CAS_DIGEST_FUNCTION` read one entry past `FARM_SET`; a bounds trap
in the tests' build reddens 1. Not seen red: a backend that the farm still ended well just after its copy had failed is not compiled again.
