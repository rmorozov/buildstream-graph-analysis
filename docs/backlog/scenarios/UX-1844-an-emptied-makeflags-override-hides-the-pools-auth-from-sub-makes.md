# UX-1844: a make or a tool below a gated make takes no auth, or the wrong one, and leaves the pool

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's fourth breaker pass (`P2.mk`, `P3.mk`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Lows:** `make-client` · over-pool

**Guard:** tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py

## Motivation

A wrapped make given `MAKEFLAGS=-j3` (also `:=`, or `MAKEFLAGS=-k` with an option `-j3`) is rewritten to an empty
`MAKEFLAGS=` override; under a 4.4.1 `-j6` pool, `ceiling` mode, a `$(MAKE)` chain 2 or 3 deep peaks at 1, against
3 for `-j3` alone and for `MAKEFLAGS+=-j3`: the override hides `--jobserver-auth` from recipes, so each sub-make
runs serial. The user's own `MAKEFLAGS=-k` does the same in plain make. It also escapes, one level down (the
steward's breaker on 7e737b80): a recipe's `$(MAKE) -j6` under `MAKEFLAGS=-j3` finds no auth and runs 6 under a
pool of 4, 10/10 on 4.2.1, 4.3 and 4.4.1 under dash and bash, on main too.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

**Priority, 2026-12-26:** High again, Ruslan's decision. The case above also escapes with the gate loaded, so the reason for Medium is gone.

## Joined in round 325

One cause: below the top make, whoever asks for a token is told by an inherited word or descriptor that something in between can hide, close or replace. **Seen again with the gate loaded:** `$(MAKE) -j6` under `MAKEFLAGS=-j3` ran 6 jobs over a pool of 4 on 4.2.1, 4.3 and 4.4.1, so the note of 2026-12-25 above, that this is left only where the gate does not load, does not hold.

This row was "an emptied MAKEFLAGS override hides the pool's auth from sub-makes".

- [`UX-1932`](UX-1932-a-relay-that-refuses-its-procfd-auth-runs-make-uncapped.md) a relay that refuses a `/proc/self/fd/N` auth still runs make on that pool, with no ceiling. *Seen again: wrapper trusts a procfd auth the relay then refuses.*
- [`UX-2047`](UX-2047-an-auth-whose-fd-is-closed-on-entry-lets-a-sub-make-run-ungated-and-say-cannot-see-a-parents-pool-the-gate-nev.md) an auth whose fd is closed on entry lets a sub-make run ungated, and say() cannot see a parent's pool the gate never saw. *Seen again: a closed auth fd leaves the sub-make ungated, silently.*
- [`UX-3540`](UX-3540-a-cargo-told-one-job-in-another-kinds-element-is-widened-by-the-pool.md) a cargo told one job in another kind's element is widened by the pool. *Filed after 2026-12-13, not run again.*
- [`UX-3665`](UX-3665-a-wrapper-takes-another-programs-name-or-descriptor-for-the-pools.md) a wrapper takes another program's name or descriptor for the pool's. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga_make_mf`'s rewrite in `_common.sh`
guards: a 2- and 3-deep `$(MAKE)` chain under a pool, the width the `-j` ceiling
gap: the rewrite keeps the override's reset of the inherited flags
track: judgement — keep the user's override as theirs, or carry the auth through it

## Decision

One design for this row, [`UX-3783`](UX-3783-two-command-line-makeflags-words-run-past-the-pool-with-the-gate-on.md), [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), [`UX-2044`](UX-2044-the-hook-stamps-the-parents-pool-identity-into-each-childs-environment-so-the-classifier-binds-a-relay-by-pipe.md),
[`UX-3662`](UX-3662-a-width-in-a-makefile-below-a-j1-make-runs-beside-the-pool.md) and [`UX-3920`](UX-3920-a-make-that-borrows-idle-tokens-is-named-a-pool-escape.md), on the tree `UX-2042` leaves.

```text
Route:     The pool gets a name that no make rewrites. The shim sets `BGA_POOL=<dev>:<ino>:<path>` beside BST_TRACE_JOBSERVER_POOL, the path
           being the FIFO in the bind, in the fd style too, when the path it hands in has that inode; with no pool it unsets both. A wrapper relay
           sets it to its own sub-pool for its subtree, whose tokens are its own.
           1. jsgate.c: when no word of MAKEFLAGS names a live pool, the vault is BGA_POOL's FIFO if its dev:ino is the one named. A make that
              mints is then fed, whatever hid the auth: an override, a strip, a -j1 pin, a closed fd. A name that no longer opens, or opens another
              file, fails closed: the seed is swallowed, the make runs on its own slot, and one line says so.
           2. jsgate.c: a make whose argv surely sets a width resets the inherited jobserver, and can read the auth again after it and run with no
              limit. So such a make has the auth words cut, before main: from MAKEFLAGS and GNUMAKEFLAGS, and from an argv word that assigns
              either, by blanks, so no length moves. argv is read to its end, and found below `environ`, as musl gives a constructor none.
              The injected pool's word goes every time (its line on the reset is not printed today either, UX-2758). Another make's goes where
              argv or MAKEFLAGS holds an assignment to make's flags or to a name with a `$`: only a command-line value is read again; its line
              `-jN forced in submake` is then lost, and stands in every other make.
              The pair's fds become close-on-exec, or a recipe would hold a pool its MAKEFLAGS no longer names. This runs under `off` too.
           3. _common.sh: a make with no auth and an argv -jN, which the gate cannot hold, joins BGA_POOL (bga_pin_join's join, asked for
              every such make and not only below a pin), but not under `off`. A pin's pool is BGA_POOL when there is one, so a reopened number is
              never it (UX-3665). A `fifo:/proc/self/fd/N` auth is judged by `bga-token check`, the relay's judge, before a -jN is dropped (UX-1932).
           4. pool_escapes.py: an unresolved child is read against the image it was born under when an attached row binds that image, though a
              later exec in place reads no pool (UX-2044). A relay's bound, the gate's and the wrapper's alike, is the most tokens it held at once,
              which it writes in its own rows as `held`, plus make's own slot, when that is more than its width (UX-3920): no row is added up, so
              none missing and no inode used again moves it. Below a wrapper relay the ledger stays unset but for the `attached` row, which goes
              to the path in BGA_ATTACHED.
Rejected:  Reading more of make's grammar, in the wrapper or the gate: UX-2042 removes what four passes could not finish. A gate over every
           fork, which would hold a bare -j too: vfork in 4.2.1 cannot be wrapped from a preload, a $(shell) child is no job, and the owner made
           a bare -j report-only. The hook stamping the parent's pool into each child (UX-2044's first route): the attached row already binds the
           image; only the climb past it was wrong. BGA_POOL set by the gate: under musl main reads the envp it was given.
           The shim's pool below a relay whose own is gone: those tokens would have no row.
           Cutting the auth only when argv speaks of MAKEFLAGS: `$(A)FLAGS+=-k` does not, and ran 10.
Files:     tools/jobserver/client/jsgate.c, tools/jobserver/client/token.c (relay's name), tools/jobserver/client/wrappers/_common.sh,
           tools/native_trace/bwrap_shim.py, tools/native_trace/pool_escapes.py, docs/guides/cli.md, docs/guides/jobserver.md, docs/design/jobserver-protocol.md
Guard:     tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py: the commands below on 4.2.1, 4.3 and 4.4.1, by path and wrapped, both
           auth styles; peak, jobs run, rc and the vault's bytes. The re-exec and the borrow as captures in
           tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py
Mutation:  injected() never asked; its inode unread; hide() skipped; hide() without a sure width; the argv half skipped; hide() below the `off` test;
           a dead name falling back to no pool; the join under `off`; the relay's name left the shim's; `held` left out of the row; the climb past a
           bound image; the bound read as the width
Class:     product (R4)
Invariant: Under the gate a make does what the same command does with no capture, but that its jobs at once are paid for: its own slot, and one
           token of the injected pool, or of its relay's, for each job past it. A token that leaves the vault has a row or is counted by its make.
           Nothing is decided from what a MAKEFLAGS word says. The report names no make whose jobs were all paid for. `off` counts no jobs, and
           is held to the first clause.
Proof:     "which pool" -> dev:ino, set by the shim or the relay outside every make; the path alone never decides
           "is make's second read harmful" -> argv surely sets a width, make resets the first read itself, so the word it would read again is
           cut. A doubtful argv keeps it.
           "was the job paid for" -> the relay's own acquire and release rows, written before the token moves
Split:     one track, the session; jsgate.c and token.c first, then the wrapper, the classifier apart
```

A prototype of 1, 2 and 4, without 3 and without the relay's name, on `UX-2042`'s unfinished patch: pool of 4, ten jobs, the most at once, by path and wrapped alike,
main and prototype under the gate. "No capture" is the same command with no pool at all.

```text
command                                     make         main  prototype  no capture
make MAKEFLAGS=-j3, recipe $(MAKE) -j6      all          6     4          6
make MAKEFLAGS=-j8, recipe $(MAKE)          all          8     4          8
make -j3 MAKEFLAGS+=-k                      4.3, 4.4.1   10    4          3      (3 under `ceiling`)
make -j8 MAKEFLAGS+=-k                      4.3, 4.4.1   10    4          8
make -j3 MAKEFLAGS+=-k, recipe $(MAKE)      4.4.1        4     1          1
make -j1, sub-make's MAKEFLAGS += -j8       4.3, 4.4.1   8     4          8
env -u MAKEFLAGS make -j8                   all          8     4          8
UX-1848's three spellings and its depth     all          4     4          8      (4.2.1: 1)
```

Every job ran and the vault had its bytes back in every cell. 4 where no capture reads 3 is `adaptive` lending idle tokens.

**What stays, named in the report and not held:** a bare `-j` (the owner's word of 2026-12-11); a make no gate loads in, whose width only make can read
(`UX-1848`), if the owner says yes to `UX-2042`'s question; a make started with an emptied environment;
a make handed the pool's word through a variable of another name that its MAKEFLAGS value then expands (`F="$MAKEFLAGS" 'MAKEFLAGS=$(F)'`, `UX-3922`);
a script that puts its own pipe on both of a pair's numbers, which nothing in the words can tell from the pool (attack 12, in the round's Lows).
**Ends with a reason:** `UX-3540`, a cargo told one job, stays inside the pool, so it is not this fault and no project has shown it.

## Attacks

The breaker's design pass on the first Decision and its prototype, 2026-12-26: 8 errors in the design, each measured, each answered in the Decision above.
Peak of a pool of 4 with ten jobs. 1 to 5, 8 to 11, 15, 16, 23, 24, 26 and 27 are inputs of the guards; the others were measured by hand on the prototype.

```text
 #  input                                                                     measured            answer
 1  $(MAKE) -j3 MAKEFLAGS="$(MAKEFLAGS)"                                       10 (4.3, 4.4.1)     2: argv words cut
 2  GNUMAKEFLAGS=MAKEFLAGS+=-k make -j3; the same in MAKEFLAGS with no ` -- `  10                  2: injected, always
 3  make -j3 'A=MAKE' '$(A)FLAGS+=-k'                                          10                  2: injected, always
 4  the wrapper relay KILLed, then a stripped make -j8 names its pool          8                   1: fails closed
 5  the wrapper relay ended, a background make -j8 below it goes on            8                   1: fails closed
 6  4 in a new pid namespace, where /proc/<relay> is another                   8                   1: fails closed
 7  a wrapper relay that leaves the shim's name in place                       3, a token no row   the relay sets its own
 8  a stripped make -j8 below `relay 3`                                        3, named            4: BGA_ATTACHED
 9  wrapped make -j2, no gate, adaptive                                        4, named            4: both relays' bound
10  the join under `off`: env -u MAKEFLAGS make -j3 MAKEFLAGS+=-k              10, 3 without it    3: not under `off`
11  the gate under `off`: make -j3 MAKEFLAGS+=-k                               10, no capture 3    2: under `off` too
12  a script's own pipe dup'd over the pair, then make -j8                     5, its bytes moved  stays, a Low
13  a KILLed relay's rows left open, the inode used again by a -j2             bound 5, not 2      4: `held` in the row
14  release rows cut; a loan returned before the inode is used again           bound 7 and 8       4: `held` in the row
15  make -j3 MAKEFLAGS+=-k with 140 KB of argv                                 10                  2: argv to its end
16  the path replaced by another FIFO, by a file; a symlink to the pool        8, 8, 4             1: fails closed
17  TERM, INT, KILL of a make attached by name                                 all tokens back     holds
18  KILL of the relay under it                                                 4, 3 open rows      holds
19  a remade include after the cut                                             4                   holds
20  -n, -q, -t, --version; stdio closed                                        as no capture       holds
21  a pool of 1 and 64; ulimit -n 64; the ledger on /dev/full                  1, 10, 4, 1         holds
22  two hidden siblings under -j2; three deep under `ceiling`                  4, 3                holds
23  a per-element proxy, fd style: the path and the inode from two pools       not run             the shim compares
24  a capture in a capture; an element with no pool                            not run             the shim unsets
25  musl: argv and MAKEFLAGS cut before main                                   not run then        2: argv by `environ`, a guard
26  make CFLAGS=-O2 over $(MAKE) -j8 MAKEFLAGS="$(MAKEFLAGS)" (UX-2042's breaker)  10 (4.3, 4.4.1)  2: argv words cut
27  1, 2, 3 and 26 below a `make -j2`, whose pool is another make's            10, no capture 10   2: where it is assigned
```

With the corrections in the prototype, on 4.2.1, 4.3 and 4.4.1: 1, 2, 3, 15, 26, 27 and the first table read 4 or less; a stripped `-j8` below `relay 3` reads 3;
4, 5 and 16 read 1, with the line; 11 reads 3; 8 and 9 are not named, and without the gate the makes that did mint a pool of their own still are.

## Required Fix

A sub-make under a rewritten `MAKEFLAGS=` override joins the pool, at the ceiling the dropped `-j` named.

## Out of Scope

An override the user wrote with no `-j` (make's own behaviour).

## Acceptance Test

A `$(MAKE)` chain 2 and 3 deep under `MAKEFLAGS=-j3`, `ceiling`, a pool of 4: peak 3, or 2. Mutation: the fix undone (red).

Each joined row's own case passes too, or has ended with a reason.

## Outcome (round 330, 2026-12-26)

**The gap**, on `ea7eb28c5`, and **the close**: the most jobs at once under the gate, a pool of 4, ten jobs, by path and through the wrapper alike, `fifo` and pair auth
(`rig.py`: cells of [the Decision](#decision)'s commands; every job ran and the vault had its bytes back in every cell):

```text
command                                      make         main    now   no capture
make MAKEFLAGS=-j3 (or =-k), $(MAKE) -j6     all          6       4     6
make -j3 MAKEFLAGS=-k, $(MAKE) -j6           all          6       4     6
make MAKEFLAGS=-j8, $(MAKE)                  all          8       4     8
env -u MAKEFLAGS make -j8                    all          8       4     8
make MAKEFLAGS=-j1000000, $(MAKE)            4.3, 4.4.1   hangs   4     hangs
the same with no gate                        4.3, 4.4.1   hangs   hangs hangs
make MAKEFLAGS=-j3, 2 and 3 deep, ceiling    all          3       3     3
```

So the hang below a make with a very wide `MAKEFLAGS` word, which `UX-2042` left where the gate loads, is gone; where no gate loads it stays, as plain make does.
With no gate a stripped `-j8` through the wrapper reads 4 (main 8), as it joins the named pool.

| mutation | reddened |
|---|---|
| `injected()` never asked | 21 cells: the hidden ones run one job |
| the inode unread | attack 16, another FIFO at the path, 3 |
| `hide()` skipped; its argv half skipped | 40; 16 |
| `hide()` only where the gate is on | attack 11, `off`, 4 |
| another make's word never cut | attack 27, 4 |
| a dead name falls open | attacks 4 and 16, 9 |
| argv read to 128 KB | attack 15, 4 |
| a user's own variable cut too | the variable's own test, 3 |
| the join under `off`; no join by name | 2; 6 |
| the relay leaves the shim's name | attack 4, 3 |
| a refused `/proc/self/fd` auth joined (`UX-1932`) | 3 |
| the path not compared; an outer name left, no path or no pool | the shim's tests, 1 each |
| a blank ends a name; a blank before the operator kept | 12; 12 |
| the `GNU` prefix unread | attack 1's `GNUMAKEFLAGS` spelling |
| an inherited value read past its escaped blanks | attack 1, inherited |
| the ungated join beside a `MAKEFLAGS=` word | that word's own test, 3 |
| the pair left open to a recipe | the recipe's fds |
| `BGA_POOL` read where it is unset | the join below a pin, 3 |
| a blank `MAKEFLAGS` left set; `GNUMAKEFLAGS` not cut | "nothing but the auth"; "in GNUMAKEFLAGS" |
| `--eval=` not opened; only a space, a tab and a newline a blank | "in --eval="; "a tab-like blank" |
| argv walked from the wrong count under musl | the musl cut, 1 |

**A guard that did not discriminate:** its first form asked only for 4 jobs or fewer, so with `injected()` never asked every make failed closed at one job and it passed. It asks for two at least now.

**The breaker on the code** (71186d455): no new High. Fixed: a blank before the `=` hid the assignment (10 on main too); a preload that moves `environ` hid argv; a
refused token was counted in `held`. Left: [`UX-3921`](UX-3921-a-make-that-lost-its-pool-and-ran-one-job-is-named-an-escape.md), a make that failed closed is named an escape (fixed since);
[`UX-3922`](UX-3922-what-still-takes-a-make-past-the-pool-with-the-gate-on.md), the pool's word through a variable of another name.

**The verifier** (71186d455) held it on one break: `_common.sh` read `BGA_POOL` with no default under `set -u`, so a wrapped make below a `-j1` one stopped with 2 where the shim sets no name.
The existing `test_a_make_read_as_j1_runs_one_job.py` was red on it (20), and the files run on the prototype had not included it. Fixed, with four clauses that no test could fail given one.

**The breaker on the fixes** (3274b546a): no High. A `MAKEFLAGS` that held only the pool's word was left empty by the cut, and 4.4.1 dies on `MAKEFLAGS+=` with nothing over an empty one (rc 139;
plain make 4.4.1 too): a value left blank is unset now. The cut of `GNUMAKEFLAGS`, dropped after the verifier found no input for it, has one. Also fixed: `--eval=` in one word; `\r`, `\v`, `\f`
as blanks; a scan quadratic in the inherited value (20,000 words: 4.3 s, by hand, no guard on the time).
Then 110 random commands on 4.3 and 4.4.1, gated against no capture: none past 4; 7 of 220 stop where no capture does, all with the pool's word repeated to a make with no `-jN`,
and stop the same on main with no gate.

**Deviation:** `at the ceiling the dropped -j named` holds under `ceiling`; under `adaptive`, the default, idle tokens are lent past it, as to every relay.
**A real project:** two freedesktop-sdk captures, 129,610 processes each: exit 0, no escape, no `alone` row, no leak. No make there needs the fix ([round 330](../../audits/round-330.md)).
