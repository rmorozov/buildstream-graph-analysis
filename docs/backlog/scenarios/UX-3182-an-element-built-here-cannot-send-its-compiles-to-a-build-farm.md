# UX-3182: an element built here cannot send its compiles to a build farm

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2218`'s reading, round 282, 2026-12-23 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_compile_on_the_farm_lends_its_token.py`, `tests/unit/test_a_farm_is_used_only_where_one_is_configured.py`

## Motivation

BuildStream 2.8.2 with an `execution-service` builds every element whole on the farm: `element.py:2900` takes
`SandboxRemote` for each one. Without it, the compiles recc sends to casd's socket run on this host. No setting keeps the
element here and sends its compiles away, which is what widens one large element past one machine.

A stand-in farm, 4 vCPU container, examples/19 (257 units), `--jobserver auto`: a second buildbox-casd on TCP, 64 jobs, 1 s
added to each action, its CPU this host's too; BuildStream called with `allow_remote=False`, the farm's CAS given the
toolchain tree by hand.

```text
recc's slot while it waits    recc in flight  giant.bst s  tokens idle  pool's books
held (recc's default)                      5         99.7         0.91  balanced
returned (RECC_USE_JOBSERVER)             66         43.9         0.09  surplus 1, not balanced
```

Commands: [3](../../audits/data/round-282-recc/commands.txt).

## Decomposition

surfaces: `tools/jobserver/bst_patch.py` or a patch point beside it, `tools/native_trace/bwrap_shim.py` (`UX-3181`'s
variable), the pool's audit
inputs: a farm; a farm that refuses; a remote action cache with local execution; the jobserver off; make 4.2's fd pair
gap: BuildStream routes the whole element or nothing
track: judgement

## Owner's choice

Ruslan, 2026-12-23: the farm runs single compiles sent by recc, not whole elements.

## Decision

The fifth design: the third with its attack's answers in it (`## Attacks` 23 to 35), and the forgiving rule redesigned after the breaker's
passes on the build.

On: `--bst-patch jobserver --jobserver-farm N`, and an `execution-service` and an `action-cache-service` in BuildStream's configuration: without
the second recc sends nothing. Lacking any of them nothing here acts, and a `--jobserver-farm` with no such service is said once. There is no default N.
Route: hooks of their own, in a file and a digest table that are read with `--jobserver-farm` alone, so a moved source never refuses a build
without a farm. `Element.__sandbox` is called with `allow_remote=False` for every element this host can build (the local sandbox's own
check of os, arch and ISA), with recc or without. One it cannot build goes whole, as today, and the capture names it. Before an element
with a `remote-apis-socket` runs, each digest in a `RECC_REMOTE_PLATFORM_*`, `RECC_COMPILE_REMOTE_PLATFORM_*` or `RECC_LINK_REMOTE_PLATFORM_*` variable
is walked with `missing_blobs_for_directory(digest, remote=re_remote)`: casd uploads what the farm lacks as it answers. A blob still missing, and any
other remote error there, is raised as `SandboxError`, which BuildStream never caches. So is every failure of such an element that
BuildStream is about to record (`Element.__set_build_result`), its own errors too: no word from a sandbox proves whose fault it was, since a compile
may miss the wrapper and a row may be lost. The exit code reaches the plugin as under stock, and a cached failure is read as ever. The text and
detail are the element's own, then the farm's part where a `farm_fault` row has the build root. The price: such an element is built again, with no build tree kept.
Consent: the patch writes one byte on the lender's own pipe once it has read the specs and found both services. Until then the lender answers
every ask with "no loan", so a cache-only configuration, whose recc also says `Execute()`, compiles here on its own slot.
Loan: owned by the capture, never by the process that waits. A lender thread in bga listens on a unix socket beside the pool's FIFO, which a
sandbox reaches without a network. `bga-token lend -- recc ...` holds one connection for one compile. When it asks, the lender takes a farm token,
writes its `lent` row, then puts one token in the pool. When it hands back, the lender takes the next token from the pool, writes
`returned`, and answers; only then does the client exit or compile here. A connection that closes with its loan out waits for nothing:
the loan is closed at once with an `owed` row, and its token is counted as `gone`. One is taken for it only when the vault alone holds more than the
pool and every claim on it, which proves it lives on; never from a survivor. So a killed make costs the pool only what it held of the pool itself. A signalled client passes the signal on and ends as recc does, within 2 s, and recc dies with it (`PR_SET_PDEATHSIG`).
Pairing (A): while a finished compile waits, the next ask pays it: the new loan takes the old one's token over, one `lent` and one `returned`
row, and nothing passes through the pool. A farm token is free from the hand-back on, not from the payment.
Forgiving (B): the controller counts the ticks that find the pool empty while a loan waits; any payment of a waiting loan sets the count to 0, and
nothing else does. At the bound it closes the oldest one with a `forgiven` row and books one token more than its pool (`extra`); the next token it
finds unread with nobody waiting is taken back, one a tick, before any other move. The bound is 2 ticks, then 16 with an `extra` out, on a calm host
(fewer cores busy than the pool's jobs fill or the host has but one, room in memory for one more job); else 16, doubled by each `extra` out (twice at
most while so few are busy), so compiles here that hold every token for minutes add few. The state is
read at the bound alone, so it lengthens a wait and never forbids or restarts it: a deadlock always ends, and a pool that pays lets nobody go.
This unlocks clients that hold tokens while they wait for one, and it needs no count of who is alive. Its price: work
that sleeps can pass the width (5 of 4 where the farm stops under 28 compiles), and so can what killed clients lent to a make that lives.
Slot: `UX-3181`'s empty `RECC_USE_JOBSERVER` stays. The client sets it for its child alone, on a private FIFO, and recc's byte there says that
`Execute()` starts. The client answers at once and leaves the byte where it is, since recc takes its own back. It lends nothing
under `RECC_CACHE_ONLY` or `RECC_RUNNER_COMMAND` (environment or `recc.conf`), nor without a jobserver in `MAKEFLAGS`. Only a command with `-c`
is wrapped: a link needs the pool it was given. The wrapper stands in a directory of its own, on `PATH` with a farm alone.
Second pool: the lender's count of farm tokens, N: this is `UX-2278`'s pool, governed. A compile that finds none keeps its slot and waits, so at
most N plus the pool are in flight.
Books: vault + held = pool + loans out + extra + gone, under one lock for the lender's moves, the controller's surplus and its final row.
Fallback: only where the project sets `RECC_FALLBACK_TO_LOCAL`. It is emptied for the child, since recc would compile before the token is
back; on recc's exit 101 or 102 the client hands back, waits for the answer and compiles here. A cancelled call is 130 and fails, as under recc.
The lender's end: an error on one connection ends that connection. If the lender itself fails, it lends no more, the final row names the loans
out and the books read unread, never balanced. A client that reads end of file goes on without waiting. At shutdown it stops after bst's tree and
before the final row.
Limits: `poll`, not `select`; connections are counted against `fdlimit.py`'s room, and one past it is answered "no loan". The socket is bound
through `/proc/self/fd/<dir>`, since a unix path stops at 107 bytes and the project's path is in it.
Rejected: a client that moves the tokens itself (1 to 4). Debts ahead of the living, and builds held back by the loan count (16, 18). A count of the
living and its `refilled` row (23 to 25). No loan under a make that minted its own pool (32). recc on the pool's FIFO (109 in flight, no record). A pool of
farm width for the whole make: a link or a `-M` would run on a farm slot. A second casd for the farm behind the shim.
Files: tools/jobserver/bst_patch.py
    tools/jobserver/bst_farm.py (new)
    tools/jobserver/lender.py (new)
    tools/jobserver/lifecycle.py
    tools/jobserver/controller.py
    tools/jobserver/ledger.py
    tools/jobserver/shutdown.py
    tools/jobserver/fdlimit.py
    tools/jobserver/client/token.c
    tools/jobserver/client/farm/recc (new)
    tools/native_trace/bwrap_shim.py
    tools/bst_native_build_tracer.py
Guard: `bga-token lend` around a stand-in recc over a real pool, controller and socket: exits 0, 1, 101, 102 and 130; KILL and TERM of the client
at each step, of its make and of the lender while a loan is out; a stand-in that takes its byte back at once; two clients that hold what they wait for; the
hooks over a stub `re_remote`; one line of `## Attacks` is one input
Mutation: the row after the byte; no debt on a closed connection; an answer before the token; a loan that starts pays nobody; nothing forgiven;
`extra` never taken back; a loan or `extra` left out of the surplus; consent assumed; a farm error raised as the element's
Class: product
Invariant: with no `--jobserver-farm`, or without both services, nothing here acts, so a build on one machine is what it is today; vault + held =
pool + loans out + extra + gone; a loan is out from its `lent` row to its `returned`, `forgiven` or `owed` row, and only bga writes any of them
Proof: the arms in Measured and the third pass's table under `--jobserver auto` with bga's own pool, the controller, the relay and bst's scheduler,
one client and one make killed and the farm stopped mid-build: conservation balanced, no more compilers here than tokens, more reccs
in flight than tokens

### Measured

The route and the slot with a client that moves the tokens (`slot.c`), make's own pool of 4, 24 farm tokens, an empty farm
([commands](../../audits/data/round-287-recc/commands.txt) 3):

```text
arm                                     s      compiled      reccs   compilers outside casd   lent / returned
no tree sent                            -      none                                           "The tree is not available ..."
tree sent, recc returns the slot     23.9      257 farm        109                       -    no record
tree sent, the client lends it       21.6      257 farm         28                       1    257 / 257
the farm loses its runner 7 s in     14.7      53 + 204 here    28                       4    252 / 252
```

The lender (`lender.py`, commands 4), 60 stand-in compiles, 0.5 s on the farm and 0.1 s here, make 4.3 on a pool of 3 it did not mint,
three runs an arm:

```text
arm                                         s   waiting   local   pool after   owed
24 farm tokens                        2.5-5.6        28       4       3 of 3      0
8 farm tokens                         4.8-5.3        12       4       3 of 3      0
24, each client in its own network
  namespace (bwrap)                   2.5-5.0        28       4       3 of 3      0
24, three clients KILLed              3.2-6.2         -       4       3 of 3      3
24, three clients TERMed                  6.2         -       4       3 of 3      3
two makes, one KILLed whole, the other ends after:
  the second design              never (20 s)                         0 of 3     26
  this one                            4.4-4.8                         3 of 3  12-13
```

Rules A and B ran over bga's own pool, controller and audit in the third pass (`## Attacks`); bst's scheduler met its loans in the Proof (Outcome).

Not covered: a farm whose storage dies too (the element fails when BuildStream uploads its output); a farm that accepts and never answers keeps its
loans out, since recc has no deadline by default (`UX-3274`).

## Attacks

The breaker's design pass, 2026-12-24, on the first Decision (the client moved the tokens). Reproduced unless marked.

1. high · signal · a killed client leaves the pool one over and the farm one short: `kill -9` of a lending client under `make -j4 -k`, "Exiting with 5 jobserver tokens available; should be 4!". Answer: the lender owns the loan and collects the debt
2. high · ordering · a loan that meets a resting pool closes the books unbalanced: pool 3, vault 3, `surplus` 1, `balanced: false`. Answer: Books
3. high · ordering · recc takes its own byte back before the client reads it, and the client hangs: 1 in 400 with an `Execute()` that fails at once. Answer: Slot, no blocking read
4. high · signal · a client that waits for its token cannot be stopped: TERM at 0.3 s, gone at 6.0 s. Answer: it exits, the lender is owed
5. high · unrun-mode · the route brings every element here: one for `aarch64` on x86-64 cannot build, one with no `remote-apis-socket` leaves the farm. Answer: the first goes whole, as today; the second is the owner's choice
6. medium · unrun-mode · under a make with its own `-jN` the loan goes to a pool that make minted. Answer: no loan there, so no gain either; named in the capture
7. medium · unrun-mode · `RECC_CACHE_ONLY` with `RECC_RUNNER_COMMAND` runs here while its token is lent. Answer: no loan
8. medium · unrun-mode · make 4.2 and 4.3 give a plain recipe line a closed fd, so it never lends. Answer: the client needs no fd of the pool; 4.3 is what Measured ran
9. medium · unrun-mode · exit status misread: 130 on a cancelled call has no fallback; a tool that exits 101 runs twice. Answer: accepted, recc's own behaviour and one repeated failure
10. medium · unrun-mode · a compile falls back in a project that did not ask for it. Answer: Fallback, only where the project sets it
11. medium · ordering · bst's scheduler starts another element on a lent slot, and the lender waits for that whole build. Answer: accepted, see 18
12. medium · capacity · the farm's width does not bound what is in flight: farm 1, `-j4`, 5 at once. Answer: the bound is N plus the pool, as Second pool says
13. medium · unrun-mode · ninja before 1.13 fixes its `-j` at the tokens it took, so it gains no width. Answer: accepted; other elements use the tokens
14. low · identity · `xargs -P8` in one recipe lends 8 tokens for one job. Answer: accepted, bounded by N, and in the ledger
15. low · unrun-mode · a tree named by another variable is not sent (from source, not run). Answer: Route reads both prefixes; a script's own export is counted, not seen

Second pass, on the second design (a lender, its debts first, bst held back by the loan count):

16. high · signal · one killed make stops every other element: its lent tokens are gone and the debts take each token that comes; 3 runs of 3 never ended. Answer: Loan, the living first and the count of the living; 3 of 3 end
17. high · signal · the lender's own death mints every loan: pool 3 -> 6. Answer: Loan, the lender's end; an answer to a client that left no longer raises
18. medium · ordering · bst starts no second element while a wide one lends: the vault was above the loans in 8 of 1,406 samples. Answer: that rule is gone, and 11 is accepted
19. medium · ordering · a link takes lent tokens and a finished compile waits 3.7 s for it. Answer: accepted; the host is at work, and the wait is on the row
20. medium · capacity · 1,100 connections pass a descriptor limit of 1,024 and end the lender. Answer: Limits
21. medium · capacity · a project path over 107 bytes leaves the socket unbound. Answer: Limits; a 120-byte directory ran
22. medium · unrun-mode · an element brought here that never lends gains nothing. Answer: the owner's choice; the capture names it as lending nothing

Third pass, on the third design (round 297, [scripts](../../audits/data/round-297-recc/design/rp.py)). **Verdict: change it, do not build it as written.**
The route and the lender stay; the count of the living and the `refilled` row go. Two rules replace them: (A) a loan that starts pays the
oldest loan that waits, and no token moves; (B) the controller forgives one waiting loan when the vault is empty and the host is under
`capacity - 1` for two ticks, books it as one extra pool token, and takes it back when one lies unread.

```text
arm                                       as written        with A and B      (3 runs an arm, width 4, 24 farm tokens)
two ninjas                                stuck 3 of 3      2.3 s, balanced
a dead make beside a relayed one          stuck 3 of 3      2.9 s
a client with no ledger row               mints 4 to 6      vault 3 of 3, balanced
300 units                                 6.3 to 7.5 s      4.0 to 4.1 s
links that burn CPU, at once              4                 4
links that only sleep, at once            4                 11, the price of B
```

23. high · capacity · two ninjas deadlock: one started while the other lends holds lent tokens until it exits, and its last compile waits for one only it holds. Answer: B
24. high · identity · the count of the living counts a relayed make twice and never refills: stuck 3 of 3. Answer: the count is gone
25. high · identity · the count mints for a client with neither a row nor a make (cargo, ninja 1.13): vault 7 of pool 3. Answer: the count is gone
26. high · unrun-mode · an `execution-service` without an `action-cache-service` sends nothing: 0 of 24 on the farm, 24 counted `execute_remote`. Answer: the route needs both; else as today, and said
27. high · unrun-mode · a cache-only block still brings recc's `Execute()` byte, so the lender would lend for compiles here. Answer: the patch writes one byte once it has read the specs; none, no lending
28. high · unrun-mode · a farm fault becomes a cached failure of the element under its normal key (stock: `SandboxError`, retried). Answer: a nested farm error is raised as `SandboxError`
29. medium · ordering · a finished compile holds a farm token and a slot, so both hosts idle. Answer: A
30. medium · signal · a plain make writes no row, so the audit refunds nothing when it is KILLed, with or without a farm. Answer: the sentence is wrong and goes
31. medium · unrun-mode · a new `wrappers/recc` wraps every recc without a farm too (4 ms a call), and a new row in `OBJECTS` can refuse a farm-less `--bst-patch`. Answer: its own directory, and the farm's objects checked with `--jobserver-farm` alone
32. medium · identity · "a make that minted its own pool" cannot be told on make 4.3, and shuts out the relay, which lends well. Answer: the rule goes
33. medium · unrun-mode · a link under `CC="recc gcc"` inherits the private FIFO and loses its width, 4 to 1. Answer: only a command with `-c` is wrapped
34. low · unrun-mode · `RECC_LINK_REMOTE_PLATFORM_*` is a third prefix (read). Answer: read it too
35. low · capacity · N does not bound the connections, and `select` ends at 1,023 (read). Answer: `poll`, and connections are counted

## Required Fix

An architect's Decision, attacked by the breaker before it is built (`UX-1904`). It settles:

1. The route. `allow_remote=False` alone fails: `Execute()` answers "The tree is not available in the local CAS or
   incomplete", since only `SandboxRemote` uploads the toolchain tree the action names as its root.
2. The slot. A recc waiting on a farm returns it, so `UX-3181`'s variable is on for such a sandbox and off for the rest. recc
   writes and reads the FIFO itself, so the books see a surplus; and nothing bounds the reccs in flight but the farm.
3. The fallback. casd's `--exec-hybrid-queue-limit` and `--exec-fallback-to-local` run actions on this host with the slot
   already returned.

## Out of Scope

Whole elements on a farm: BuildStream does that today, and the local pool has no part in it. ThinLTO backends (`UX-3180`).

## Acceptance Test

The table above again without the hand-given tree: more reccs in flight than tokens, no more compilers on this host than
tokens, the books balanced, and a farm that refuses ends in a local build or a named error (container).

## Outcome

The gap, on `0f4af8215`: with an `execution-service` BuildStream sends elements whole (`noflag` below), and no setting lends a slot.

The close. BuildStream 2.8.2, bga's pool of 4, its controller, the relay and the lender, a casd with an empty store as the farm on the same 4 vCPU
container (1 s added an action), examples/19 as `giant.bst` (257 compiles, make), `relay.bst` (129, `make -j16`) and `neighbour.bst`
(no recc), one run an arm ([commands 1](../../audits/data/round-297-recc/farm/commands.txt),
[lines](../../audits/data/round-297-recc/farm/farm.txt)):

```text
arm                                          s  reccs  compilers here  on the farm  lent / closed   books
24 farm tokens                            44.1     28               3            9  386 / 386       balanced
  beside 3 processes that burn CPU        53.7     28               3            9  386 / 386       balanced, none let go
1 farm token                             114.5      6               3            3  364 / 364       balanced
a client, then its relayed make, KILLed   34.9     33               4           11  262 / 257 + 5   balanced, the 5 owed
the farm fails from action 60 on          31.5     27               4            9  385 / 385       balanced, the rest compiled here
the farm fails every action               29.7      4               4            0  386 / 386       balanced, all compiled here
the same from 60, no fallback             12.0     28               1           11   60 / 60        balanced, "a compile sent to the farm failed ..."
  then the same build, the farm up        24.1     28               4           10  197 / 197       balanced, giant.bst built again
an aarch64 element beside giant.bst       27.9     28               2           12  257 / 257       balanced, other.bst named as whole
a plain make KILLed                       22.7     28               4           12  130 / 129 + 1   3 of 3 left, 1 lent one gone: balanced false
that make KILLed, no farm at all           6.4      4               2            0  none            0 of 3 left, balanced false
no execution-service, the flag given      49.5      4               4            0  none            balanced, said once
the farm without the flag                 99.2     20               1           19  none            balanced, no element here
```

The seconds are no speed-up: the farm's compilers used these four cores too. The plain make's loss is Attack 30's, with or without a farm.

What stays in the cache of a failed element, `bst show`'s state after the build ([lines](../../audits/data/round-297-recc/farm/faults.txt)):

```text
the farm fails: bga's wrapper, make -j1, notparallel, full path, kind manual, command-subdir, own build root   7 of 7 buildable
  the farm up, the same build                                                                                  7 of 7 cached, built
the elements' own errors, the flag given: syntax, no recc, no source, a file for a directory                   4 of 4 buildable
the same, no flag                                                                                              4 of 4 failed, kept
two on one build root, one at fault itself, the farm fails the other                                           2 of 2 buildable
the farm's casd sent TERM, or KILLed, in the middle of a compile                                               buildable, named the farm's
failures already in the cache, read with the flag                                                              4 of 4 failed, as without
a plugin that goes on after its command's `exit 1`                                                             cached, built, as without
```

The forgiving rule was redesigned after the breaker's passes: it let everyone go at once, then was forbidden under pressure and paid the dead
from the living, then was forbidden on a busy host, then let one more go every 16 s beside long compiles. After the last one the session
redesigned the wait itself (`UX-1905`) and measured it below. A farm that stops under 28 compiles, most compilers here on a pool of 4
([lines](../../audits/data/round-297-recc/farm/forgive.txt)): 5, 5 with 8 farm tokens, 3 under memory pressure; one let go in each.
Real ninja and make, a stand-in recc, seconds ([lines](../../audits/data/round-297-recc/farm/stuck.txt)):

```text
                                                              the rule before     this one            nothing lent
2, 4, 8 ninjas, a calm host                                   38.7, 165.9, 2.2    10.7, 25.7, 2.2     4.7, 3.9, 3.7
2, 4, 8 ninjas, memory pressure all along                     106.1, 137.6, 137.2 62.0, 77.5, 77.2    4.7, 3.9, 3.7
3 ninjas beside 3 processes that burn CPU                     300 s: no end       125.7               4.3
a make beside a KILLed one; 11.6 with pressure from then on                       13.0, 6.6, 3.5      43.7, 43.7
  the pool of 3 after it                                                          0, 1, 3             1, 1
12 clients KILLed, their make lives: most at once here                            17, 17, 17
an hour of 30 to 120 s compiles here, most at once (hold.txt)  6; 120 at 64 ticks  11
```

The prices: a ninja before 1.13 waits for the bound, a minute or two on a strained host; and what the dead lent lives on, since no one may take it from a survivor.

Off ([commands 2](../../audits/data/round-297-recc/farm/commands.txt), [read](../../audits/data/round-297-recc/farm/off.txt)): one real build of this
tree with no flag, and one with the flag and only an action cache, against main at `6f3dd45ff`, without the lane. The same exit, 256 variables of
bst's environment, 42 lines of the sandbox's environment, `PATH` and shared directory, 373 key paths of the report, kinds and keys of the ledger's
rows, 29 objects hashed and most threads. The one difference is the line that says the flag does nothing.

Mutations: 81, each on a copy, 81 red ([lines](../../audits/data/round-297-recc/farm/mutations.txt)): the Decision's nine, and

```text
nothing forgiven 13; a busy or unread host forbids 11; memory forbids 11; unread ticks do not count 7; a strained host waits as a calm one 17
the wait stops doubling 5, doubles for ever on an idle host 1; a narrow pool's own jobs read as calm 1; a payment does not set the count to 0 11
one core is never calm 1; a link to recc not followed (Codex) 3; a client that left counts as a payment 1; ticks count beside an unread token 1; a loan for a client that left 1, for a refused row 1
gone: collected from a survivor 5, beside loans out 2, never 7; left out of the books 41, out of the surplus 11; a client that left waits on 16
the consent FIFO in the sandbox's directory 1; its name left to bst 1; bst's record not wrapped 3; a cached failure raises as read 9; a refused token stays lent 1
```

Where the code is not the Decision's letter: the lender has no socket and no thread before the consent byte, where the Decision had it answer "no
loan"; bga reads bst's configuration first and drops a flag with no farm to use, so the farm's objects are not hashed either; the private FIFO is a
pipe opened by name; no loan under `RECC_COMPILE_CACHE_ONLY` and `RECC_VERIFY`, which also compile here; the `aarch64` arm only shows the element go
whole. BuildStream does not retry a `SandboxError` within a run: it only never caches it, so the next build builds the element again. `reap`'s peak is read by the
kernel's own layout, which no test here holds on 32 bits: this host cannot build `token.c` for one (a freestanding i386 program read 7,808 kB there).
