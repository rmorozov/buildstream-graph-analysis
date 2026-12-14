# UX-1859: the make wrapper stops rewriting (GNU)MAKEFLAGS values

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1858 green | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_minted_pools_books_hold_under_every_fault.py` (track A: the `wrapped`, probe-negative, forged-variable, fail-closed, argv and gate-verb cells); `tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py` (the `fd_2` cells); `tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py` (Codex on #417: `-k another_phase`)

## Motivation

Four breaker passes on round 203 found the wrapper's value parser wrong in a new place each time (architecture review
47). Once the gate covers what the wrapper caught, the value rewrite is a second mechanism for the same width, and
the positional class cannot occur without it.

## Decomposition

surfaces: `bga_make_mf` (`tools/jobserver/client/wrappers/_common.sh`), the value reading in `jobs_word`
(`tools/native_trace/pool_escapes.py`)
guards: the review's walk (I2) with no value rewritten; the gate off
gap: two mechanisms for one width
track: judgement

## Decision

Revised after breaker pass 2. Pass 2 found a second new High, so this went back to the architect for the
mechanism, not a patch (UX-1905). The answer, plainly: **1859 cannot hold H (a gateless make is held or
reported, never silent) without the wrapper's value reader.** Pass 2 showed that no evidence the hook records
names every gateless escape. Narrowest route: this row takes the gated path and the classifier. The reader's
deletion moves to UX-2042, which waits for UX-1858's readings.

```text
Route:     (1) Hand-off. The relay hands make the caller's whole argv (`--whole K`), with -jN kept, only when it
           proves the gate will act in the make it execs. Otherwise it relays exactly as today, with the
           wrapper's reader and its rewrite unchanged. That is the safe default, so a proof that fails is a
           throughput or label loss, never an escape. The proof is read in the relay's own process, before
           execveat(AT_EMPTY_PATH) of the fd it read:
           - MAKEFLAGS names an auth; BGA_TOKEN is executable; BST_TRACE_JSGATE is not `off`; /proc/self/fd exists;
           - an LD_PRELOAD entry named jsgate.so opens, and its ELF class and e_machine equal make's;
           - make's PT_INTERP is a glibc loader (`ld-linux*`).
           (2) The classifier writes rows from evidence only. jobs_word's fold is deleted, so text never creates,
           suppresses or labels a row (J5). It attributes at three scopes:
           - a foreign auth below a make names that make (today's rule);
           - a make on a relay whose job slots exceed the relay's width names that make;
           - a sandbox whose summed job slots exceed the injected ceiling N names the element, with the makes
             alive at that instant listed as candidates, none blamed.
           It cannot attribute two things. Inside an over-ceiling sandbox, it cannot say which make took the
           untokened slots, because plain make's token reads write no rows. And when several elements each stay
           at or under N while the build as a whole exceeds the pool, only host readings show it (UX-1858's).
           (3) The capture records the gate's state once: loaded, or the shim's reason.
Rejected:  Deleting the reader now: H is false gateless (pass 2: UX-1843's tree peaks at 6 and is unnamed). The
           per-make peak against the ceiling: it misses a sum (pass 2, the High). Vault occupancy as the pool-level
           witness: it is sampled every 0.25 s, so it misses bursts, and it attributes nothing. Reading "will the
           gate act" from LD_PRELOAD text: a missing or wrong-class jsgate.so is skipped by ld.so. Hand-off only
           when an assignment is present (to quiet make's "forced" line): that leans on the reader's own holes
           (UX-1710, UX-1711) for J5. Keeping the fold as a row source: the false rows of UX-1913..1919 come back.
Files:     Track A:
           - tools/jobserver/client/token.c (relay_main 803-860; gate_acts() beside relay_uncapped 794-800);
           - tools/jobserver/client/wrappers/_common.sh (bga_run_make 1365-1428: `--whole $#` and the caller's
             argv; the reader at 1020-1152 untouched; nothing in 1288-1352);
           - docs/design/jobserver-protocol.md (31) and docs/guides/jobserver.md (make's "forced" line under the
             gate);
           - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py (44-68) and tests/minted_fault.py.
           Track B:
           - tools/native_trace/pool_escapes.py (138-162 the fold; Fold and _reason 935-946 the relay-width and
             sandbox-sum rules; _row 955-958);
           - tools/bst_native_build_tracer.py (1929-1940: the ceiling and the gate's state into Fold and the
             report);
           - tools/native_trace/bwrap_shim.py (the gate's reason, one line beside 449);
           - tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py;
           - the jobs_word cells in test_a_makes_own_width_is_a_ceiling_inside_the_pool.py (473 and 520 read the
             classifier: retired; the wrapper's half of each stays).
Size:      190 written (A 110, B 80), 30 deleted
Guard:     UX-1857's walk, `wrapped` shape, on 4.2.1, 4.3 and 4.4.1. Hand-off cells use ELF makes: /usr/bin/make
           4.3, and a pin's real binary wherever it runs under the host's glibc. Script pins are relay cells.
           Proof-negative cells: a missing jsgate.so, a wrong-class one, BST_TRACE_JSGATE=off, BGA_TOKEN unset or
           not executable, no /proc, and a static recorder.
           Claims on hand-off cells: J1, J2, J3', and J5' (the attach width equals plain make's, so H4 reads 4).
           On relay cells: held, as on base.
           On UX-1843's tree and `-j2 MAKEFLAGS=-j3` (gateless, via the reader's own holes, the GNUMAKEFLAGS
           spellings): named at the scope above, or held. Never silent.
           UX-1919 (a): no row. (b): attach width 8.
Mutation:  The ELF class check skipped: the wrong-class cell hands off ungated, so J1 red. The hand-off taken
           with -jN dropped: H4's width 8, so J5' red. The sandbox-sum rule removed: UX-1843's tree is unnamed. The
           relay-width rule removed: `-j2 MAKEFLAGS=-j3` is unnamed. The fold restored as a row source: 1919 (a)
           is named at 8.
Class:     product (R4)
Invariant: J1, J2, J3' and J5' on the hand-off path; held on the relay path (base's reader); and every escape
           the evidence shows is named at the narrowest scope it attributes. The residue that is neither held
           nor named is stated in Route (2).
Proof:     "will the gate act in the make I exec" -> the relay's own environment, the jsgate.so ELF header it
           opened, and the PT_INTERP of the fd it then execs. Private to the single-threaded relay.
           "did a sandbox run above the pool" -> the hook's START/END slots per sandbox, whose only writer is the
           hook, against N, which the tracer sets once.
           "is a minted pool inside" -> the attach rows, written only by that relay.
Split:     A (opus medium) and B (sonnet high) run in parallel. UX-2040 lands first.
Question:  none for this row. UX-2042 carries the fork.
```

**UX-2042 (proposed, Depends: UX-1858 green and its fdsdk census):** delete the wrapper's value reader
(`bga_make_mf`, `bga_keep`, 1020-1152). It is ready when two things hold. First, the census, gate on, shows how
many relayed makes carry a command-line (GNU)MAKEFLAGS assignment. Second, the capture's gate state shows how often
a field capture runs gateless. Then Ruslan answers one question: may a gateless capture go from held to named at
element scope? Its closes are the wrapper rows below.

### Pass 2 answered

| # | Finding | Answer: the invariant it restores |
|---|---|---|
| 1 H | A sum of sub-makes under the ceiling is unnamed | H holds, because the reader stays for gateless makes, and the sandbox-sum and relay-width rules name what still gets past it. The per-make ceiling rule is withdrawn. |
| 2 M | The walk's pins are scripts, so the hand-off never runs | J5' is scoped to the hand-off and run on ELF makes. Script pins are relay cells, held. |
| 3 M | A missing preload is still read as "gate acts" | The proof opens jsgate.so and matches its ELF class and machine, and checks make's loader. A wrong answer falls to the relay, which is held. |
| 4 M | Switch names | `BST_TRACE_JSGATE` throughout, the name in UX-1856's committed Decision. The controller's `BST_TRACE_JOBSERVER_GATE` file path is left alone. |
| 5 L | `forced in submake` on every wrapped `-jN` | J3: plain make prints the same line under any inherited jobserver. It is documented in jobserver.md and accepted. |
| 2041's High | Stripping the auth leaves an inherited `-j8` | No surviving row strips an auth word, and UX-2041 is withdrawn (pass 2: a harness artifact). It goes to lane E (UX-2011..2013, UX-1927) as an attack input: any path that drops auth words drops every -j and --jobs word with them. |

**Closes now:** UX-1913, 1914, 1916, 1917, 1918, 1919 (D7), 1845 and 1728. These are the classifier's rows: the
fold no longer writes rows.

**Narrowed to the gateless relay, closed by UX-2042:** UX-1710, 1711, 1840, 1841, 1843, 1844, 1847, 1851 and 1852.
On the hand-off path pass 2 measured UX-1847 at 3 of 3, H4 at width 4, and UX-1844 green.

**Leaves:** UX-1846 and UX-1848 (UX-1856), UX-1849, UX-1932, UX-1934, UX-1915, UX-1712, UX-1713, UX-1714, UX-1842,
UX-1790, UX-1495 and UX-1595.

### Track A amended: hand-off by probe (after the opus verifier's hold on 7b95a073c)

Verifier holds answered: H1 (High) header proof passed while ld.so skipped jsgate.so (noexec, OSABI 0x61, ET_EXEC: peak 8 vs base 4); M1 argv crossed twice (E2BIG at 1.2 MB); M2 gate fail-open on "relay did not answer r" now on every wrapped make -jN (peak 8 vs base 4).

```text
Route:     (1) Hand-off by a probe. Before the wrapper builds its rewrite, it runs `$BGA_TOKEN gate NAME -- $real`.
           That verb forks one probe, `NAME --bga-jsgate-probe`, with the wrapper's own env plus
           BGA_JSGATE_PROBE=fd:pid. The fd is a fresh pipe's write end at 900 or above; pid is the prober's.
           The probe's stdio goes to /dev/null and it gets PR_SET_PDEATHSIG. jsgate's constructor writes `g` on
           that fd, then exit(0), only when four things hold: its parent is that pid, the fd is a pipe, its own
           identity held (g_on), and the main object holds "GNU Make" and "jobserver-auth".
           - `g` within 1000 ms: the wrapper execs `$BGA_TOKEN as NAME -- $real "$@"`, the caller's argv once
             with -jN kept.
           - Anything else (EOF, `n`, the deadline with the probe SIGKILLed and reaped, fork or pipe failure,
             BST_TRACE_JSGATE=off, no /jsgate.so in LD_PRELOAD): the wrapper relays exactly as base does.
           A probe that fails is a throughput or label loss, never an escape. An ld.so skip (noexec, OSABI,
           ET_EXEC, wrong class or machine, AT_SECURE, a missing file) cannot write `g`.
           A gate that holds identity but cannot start its relay fails closed. It swallows the seed, marks the
           relay gone, and still arms make's stop, so make runs on its own slot (peak 1, no INTERNAL line). It
           says once: "bga: jsgate: the gate cannot start; make PID runs on its own slot". This holds on every
           path, not only the hand-off.
Rejected:  Reading jsgate.so's ELF header: ld.so still skips it (noexec, OSABI 0x61, ET_EXEC each peak 8).
           dlopen in a forked relay child: it proves the relay's loader, not make's (pins carry their own glibc).
           Post-exec attestation: a gateless make is already running -jN when the attestation fails to arrive.
           ptrace to an entry stop: there can be only one tracer, and the spine is it.
           The `--whole K` argv: W twice is E2BIG at 1.2 MB.
           An edit spec beside W: a run of dropped -j words costs more spec bytes than base's R.
           Fail-open on a spawn failure: -j8 ungated with no row (M2).
Files:     Track A, amended:
           - tools/jobserver/client/token.c: the new `gate` verb; delete elf_id, gate_acts, hand_off, `--whole`,
             <elf.h>, and the --whole lines in usage and the docstring.
           - tools/jobserver/client/jsgate.c: jsgate_init (the probe), swallow (fail closed), close (arm the stop
             with no ctl), the ungated() line, and the docstring, kept at 25 lines or fewer.
           - tools/jobserver/client/wrappers/_common.sh: bga_run_make, 1395-1432.
           - docs/design/jobserver-protocol.md and docs/guides/jobserver.md.
           - tests/unit/test_a_minted_pools_books_hold_under_every_fault.py and tests/minted_fault.py.
           - Retired: test_the_hand_off_reads_makes_own_loader and the `relay: True` direct cells. Their survivors
             are the probe-negative cells, under the "verdict ignored" mutation.
Size:      about 200 written (token.c 70, jsgate.c 35, _common.sh 8, tests 80, docs 8), about 180 deleted.
Guard:     The test file above.
           - Hand-off (host ELF make): J1, J2, J3' and J5' for -j8, H4, M5 and 1919 (b), as now.
           - Probe-negative, each relayed and held, no `attached` row, no "forced in submake":
             no jsgate.so, wrong class, wrong machine, EI_OSABI 0x61, ET_EXEC, noexec tmpfs (skipped when no
             mount or userns), AT_SECURE setgid make (skipped when not root and no supplementary group),
             no /proc (N,N), no auth, BST_TRACE_JSGATE=off, BGA_TOKEN unset or not executable, and a dynamic
             non-GNU `make` launcher that execs /usr/bin/make with LD_PRELOAD stripped.
           - Stray env: BGA_JSGATE_PROBE=<fd>:<another pid> in the caller's env. make builds all jobs, rc 0.
           - Fail closed: the FAILED cells (refused, late, no /proc fifo:, on 4.3 and 4.4.1) flip from
             `peak > POOL` to peak == 1, said == 1, no INTERNAL, vault whole, elapsed < ANSWER_S + jobs * 0.25 + slack.
             Add a wrapped host `make -j8` with a token shim that sleeps 1.5 s before --attach: peak 1, J2.
           - Argv: a wrapped `make -j8` whose argv is 0.6 x SC_ARG_MAX gives rc 0 on both the hand-off and the
             relay paths.
           - Walk: UX-1857's seeded walk gains probe sites. SIGKILL the probe before `g` and after `g`, and
             EMFILE at the probe's pipe2. Each is relayed or handed off with J1 and J2 whole.
Mutation:  - Verdict ignored (gate returns 0): every probe-negative cell hands off, J1 peak 8.
           - `g` written without g_on: no /proc (N,N), J1 red.
           - `g` without the GNU-make image check: the launcher cell, J1 peak 8.
           - ppid check dropped: the stray-env cell, J3' (0 jobs).
           - Fail-open restored in swallow: FAILED and late-wrapped cells, peak 8.
           - close() arms only with a ctl: the FAILED cells print INTERNAL (0 of 7).
           - W passed twice: the argv cell, rc 126.
           - -j words dropped at the `as` exec: J5' red.
Invariant: J1 (peak <= pool) on the hand-off, relay and fail-closed paths. J2 (vault + held + proxies = pool, no
           open rows). J3' (rc 0, every job, no INTERNAL). J5' on the hand-off. The probe holds no token and
           leaves no open START where the cell traces. The walk is UX-1857's, extended as in Guard.
Proof:     - "Will the gate act in the make I hand -jN": the `g` byte on the prober's own pipe. Only jsgate's
             constructor in the prober's own child writes it (ppid and fd checked), after g_on, in a GNU make
             image. Between the probe and the exec, only the writer of make's directory or jsgate's can change
             the answer (Low, filed).
           - "Has the gate taken make's seed": g_frozen and g_dead in make's image, written only where
             getpid() == g_pid.
           - Trace rows: jsgate's constructor runs before the hook's (the later preload's first), so a gated
             probe exits before any START and leaves none; an ungated one leaves a closed START/END pair.
```

Lows to file: path TOCTOU between probe and exec (ask the shim to --ro-bind the jsgate dir, bwrap_shim.py:469); a relay slower than 1 s to answer `r` now costs throughput (count "cannot start" lines in UX-1858's census before raising ANSWER_MS).

## Attacks

### Pass 1, on the first Decision

The breaker ran this pass on main a9a73860. `wnew/_common.sh` is the Route applied to a copy: the `bga_make_mf` call and
the `a` emit are gone, as are the assignment fallback and lines 1082-1152, and `bga_make_rest` keeps every word.
The classifier is `jobs_word` cut to `_read(args, True)[0]`. The makes are the real 4.2.1, 4.3 and 4.4.1 pins,
staged as the ceiling test stages them, with argv0 `make`. The vault is a FIFO holding `abc` (pool 4), and the
jobs sleep 0.3 s each. The gate is this tree's jsgate.so, in LD_PRELOAD. The runs and the harness (`run.py`,
`classify.py`) are in `/tmp/claude-0/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35/scratchpad/brk1859/`.

new Highs: 4

1. make's mint -> the gate's stop refill · capacity edge (a 64 KiB pool against width - 1 refill bytes) · J3
   requires no `INTERNAL` line. **High, new exposure, reproduced.** `MAKEFLAGS=-j65538`, `-j70000`,
   `-j1000000` and `-j2 MAKEFLAGS=-j1000000` were run with the gate loaded on 4.3 and 4.4.1. Each prints `the
   attached pool took 65536 of N refill bytes` and `make: INTERNAL: Exiting with 65537 jobserver tokens
   available; should be N!`. `-j65537` is clean. On base the wrapper relays the same argv at 999999 and no
   INTERNAL line appears. The gate defect itself is pre-existing: base with a makefile `MAKEFLAGS += -j1000000`
   prints the same line. The Decision's own rule applies: a gate row must land before this one merges.
2. The wrapper exec with no gate · a mode the guards never run (BGA_TOKEN unset, BGA_TOKEN not executable, no
   /proc under an `N,N` auth, BST_TRACE_JOBSERVER_GATE=off) · J1, and UX-1856's "never a false negative".
   **High, new, reproduced.** Input: `make MAKEFLAGS=-j8`.
   - Base holds the pool at peak 4. With BGA_TOKEN unset base says "no token helper ... joining the pool uncapped".
   - New: peak 8 of 10 jobs on 4.3 and 4.4.1. With BGA_TOKEN unset there is no ledger row at all, so the Decision's
     "the no-BGA_TOKEN case is the gate's `unavailable`" (UX-1843) is false. With a non-executable helper the
     line is `jsgate: the gate cannot start`. Under no /proc it is silent: the gate's `reopen` of `N,N` needs
     /proc/self/fd.
   - On the 4.4.1 capture, main's `jobs_word` names `own pool 8` and the options-only one names nothing.
3. The classifier read of a bare `-j` (the Question's default) · a mode · the owner default says the residue is
   reported. **High, new, reproduced.** `make MAKEFLAGS=-j` was run with the gate loaded on 4.4.1, 8 jobs. Base
   peaks at 4. New peaks at 8, and on the 4.4.1 capture main's classifier names `own pool unlimited` while the
   options-only one names nothing. The UX-1914 spelling `MAKEFLAGS=-j8 MAKEFLAGS+=-j$(N)` (N unset) also expands
   to a bare `-j`: peak 8 and unnamed. On 4.3 and 4.4.1 the GNUMAKEFLAGS spelling peaks at 10 of 10. The default
   was taken on a false premise: after the deletion nothing reports this residue, so the owner needs to be asked again.
4. The relay's option drop un-shadows an assignment · a mode (gate absent), plus two orders of option and
   assignment · J1, J3' and J5. **High, new, reproduced.** Plain make runs `make -j4 MAKEFLAGS=-j8` at 4,
   because the option wins (peak 4, measured). The wrapper relays 4 and drops `-j4`, so make reads `-j8` and
   mints. Gateless, it peaks at 8 on 4.3 and 4.4.1 (base: 4). Neither classifier names it: the make is on the
   relay's subpool and its recipes see `MAKEFLAGS=-j8` with no auth. With the gate loaded it peaks at 4, but the
   attach width is 8 for a make that plain make runs at 4. The Proof never asks "does make run at the width the
   wrapper relayed".
5. The same drop in the other order · a mode · throughput. **Medium, new, reproduced.** Plain make runs
   `--jobs=8 MAKEFLAGS=-j1` at peak 8. New runs it at peak 1 and takes 3.07 s (base 0.93 s), while the relay's
   rows say width 8.
6. The gateless mint against a 64 KiB pipe · capacity edge · make must finish. **Medium, new, reproduced.**
   With no gate, `make MAKEFLAGS=-j1000000` hangs until the timeout on 4.3 (60 s) and 4.4.1 (20 s), blocked
   writing its own seed. Plain `make -j1000000` hangs the same way. Base relays at 999999 and finishes in 0.42 s.
7. The attach spawn with no /proc · a mode · J3. **Medium, new exposure, reproduced.** On 4.4.1, under a
   `fifo:` auth with the gate loaded, `MAKEFLAGS=-j8` gives `relay: cannot attach to 4,4` and the seed is
   swallowed. make runs at 1 and prints `INTERNAL: ... 1 ... should be 8!`. Base with the makefile spelling
   prints the same, so the defect is pre-existing. Base with the command-line spelling peaks at 4 with no INTERNAL line.
8. A claimed close: UX-1710 · a mode · make must not crash. **Medium, pre-existing, reproduced.**
   `make MAKEFLAGS?=-j8` under a FIFO pool still exits rc -11 on 4.4.1, on base and on new. It is in UX-1710's own
   Motivation, and the Decision does not name it.
9. The bare `-j` reached through an expansion · a mode. **Medium, pre-existing, reproduced.** `MAKEFLAGS=-j$(E)`
   (E unset) peaks at 8 of 8 on base and on new, and both classifiers name nothing.
10. The relay's `unavailable` path with no /proc · failed write (an fd that is gone) · conservation. **High,
    pre-existing, reproduced, outside this lane.** Base runs `make -j8` under an `N,N` auth with /proc unmounted.
    It exports `--jobserver-auth=3,3 --jobserver-auth=-2,-2` and make stops with `write jobserver: Bad file
    descriptor`, rc 2. The vault is left at 0 of 3: three tokens are lost. New gives the same result on this
    path, because the change does not touch it.

The Route holds with the gate loaded:

- UX-1844 is green: `MAKEFLAGS=-j3` with `$(MAKE)` three deep peaks at 3, and the auth reaches level 2.
- UX-1847: `-j3 MAKEFLAGS=-j$(N) N=8` peaks at 3.
- UX-1843: under an outer `-j3`, ceiling peaks at 3, adaptive at 4 and widen at 4 on 4.3 and 4.4.1. Gateless,
  all three peak at 6.
- UX-1852: `'MAKEFLAGS=$(J) -j8' J=-n` stays a dry run (0 jobs).
- UX-1913 on 4.2.1: peak 4, no rows.
- UX-1919 (a) peaks at 1 with no rows. (b) peaks at 4 with widths [8].
- The UX-1711, UX-1916 and UX-1917 spellings peak at 4.
- TERM, INT, HUP and KILL at 0.7 s each leave the vault at 3 with no open rows.
- New fixes one thing: `MAKEFLAGS=-j1` under a `fifo:` auth on 4.2.1 and 4.3 exits rc 2 on base ("invalid
  --jobserver-auth string") and rc 0 on new. The recipe fd listings show no FIFO fd.

Suspects, reasoned and not reproduced:

- The 4.3 classifier cells. hook.so built here needs GLIBC_2.38, and the 4.3 pin's glibc is 2.34.
- A real static make. The no-gate cells stand in for it.

Tried (transitions × classes):

- Wrapper scan -> relay or exec: mode (all three versions, `fifo` and `N,N`, ceiling/adaptive/widen, gate on
  and off, no helper, no /proc); capacity; scale (20000 assignments: dash 0.87 s new against 2.03 s base,
  bash 4.74 s against 9.08 s, linear).
- Mint -> attach -> stop: signal (four kinds); capacity (65537 to 4294967295); mode (no /proc).
- Classifier: mode (4.4.1 only).
- `bga_fifo_pair` line 1297: mode (`-j1` assignment).
- Not tried: failed write on the attach ledger (UX-1857's walk owns EFBIG); a pid that collides across
  namespaces; a forced race between the stop and the refill.

### Pass 2, on the revised Decision (hand-off, peak-above-ceiling, wrapper deletion)

Nothing in track A or track B is built yet, so this pass stands in for the code:

- **The hand-off:** make run on the caller's whole argv with the inherited auth (`run.py ... none 1`).
- **The relay without a hand-off ("relays as today"):** the pass-1 `wnew` wrapper.
- **The peak rule:** each make's own job peak, from a job log tagged per make, and from hook START/END
  children (`burst.py`).

The pool is 4 throughout.

**Correction to pass 1, finding 10.** It was a harness artifact. The harness passed a pipe *read* end as
`N,N`. The shim injects an O_RDWR FIFO fd (bwrap_shim.py:1609), and with that fd base `make -j8` under no
/proc ends rc 0 with the vault at 3 of 3, on 4.2.1, 4.3 and 4.4.1 (`fdrw` cells). The `-2,-2` word comes from
make 4.4.1 itself: it writes it into plain recipes and still runs at peak 4.

new Highs: 1

1. Peak-above-ceiling rule -> gateless escapes at or below the ceiling · capacity edge and two orders · H
   ("held or reported, never silent"). **High, new, reproduced.** The rule's inputs were measured and the rule
   applied as written.
   - The UX-1843 tree is gateless: an outer `-j3` over three `+$(MAKE) "MAKEFLAGS+=-k -j2"`. Each sub-make
     peaks at 2 (per-make logs `per-s1/s2/s3`), and together they peak at 6 against a pool of 4, on 4.3 and
     4.4.1. Base holds 3 or 4. No make's own peak passes the ceiling, so no row is written.
   - `-j2 MAKEFLAGS=-j3`, gateless: peak 3, above the relay's width of 2, below the ceiling of 4, so unnamed.
   - The Decision's "UX-1843: gateless 6 is reported" is false. A per-make peak cannot see a set of escapes
     whose sum exceeds the pool. H needs either the sum over a sandbox's concurrent minters, or the comparison
     against the relay width a make was given.
2. A relay that cannot prove the gate, over a make the gate does load · a mode (make is a script) · J5'.
   **Medium, new, reproduced.** The 4.3 and 4.4.1 pins the walk uses are `#!/bin/sh` shims (first bytes `#!/b`).
   They carry no PT_INTERP, so the relay never hands off on them. The gate still loads in the ld.so-exec'd
   make, so `-j4 MAKEFLAGS=-j8` mints at 8 ("-j8 forced in makefile", pass 1). J5' then fails: the attach width
   is 8 where plain make runs at 4. The walk's J5' cells cannot go green on these fixtures, and the hand-off
   path is never run in them. Scope J5' to the hand-off, or give the walk ELF makes.
3. The proof reads "will the gate act" from text · a mode (preload not loadable) · H. **Medium, new,
   reproduced.** `LD_PRELOAD=/nonexistent/jsgate.so` gives `ld.so: object ... cannot be preloaded ...` and make
   runs ungated: the simulated hand-off of `-j8` peaks at 8 (named only because 8 > 4). A wrong ELF class or a
   musl make behaves the same way; that part is a suspect, with no such make here. The relay should open the
   preload path and match its ELF class against make's, not test the string.
4. Switch names · a mode · the gate-absent cells. **Medium, new, reasoned from code.**
   - The Decision tests `BST_TRACE_JSGATE`.
   - UX-1856's amendment uses `BST_TRACE_JOBSERVER_GATE=off`. token.c:832, 997 and 1116 and bwrap_shim.py:525
     already read that name as the adaptive memory-gate *file* path.
   - The guard cell `BST_TRACE_JSGATE=off` sets a switch the shim never reads.
5. The hand-off on every `make -jN` · a mode · stderr. **Low, new, reproduced.** Every wrapped `make -j8` now
   prints `-j8 forced in submake: resetting jobserver mode`. 4.2.1 prints `disabling`. Base printed nothing.

Re-run of pass 1 against the new rules. The hand-off is simulated, with the gate loaded and 10 jobs:

| Cell | 4.2.1 | 4.3 | 4.4.1 | Result |
|---|---|---|---|---|
| `-j8` | peak 4, width 8 | peak 4, width 8 | peak 4, width 8 | holds |
| H4 `-j4 MAKEFLAGS=-j8` | peak 4, width 4 | peak 4, width 4 | peak 4, width 4 | J5' holds |
| M5 `--jobs=8 MAKEFLAGS=-j1` | peak 4, width 8 | peak 4, width 8 | peak 4, width 8 | holds |
| UX-1847 | peak 3, width 3 | peak 3, width 3 | peak 3, width 3 | holds |
| `MAKEFLAGS=-j` | peak 4 | peak 10 | peak 10 | named by the rule, 10 > 4 |

- H2 and the UX-1914, UX-1916 and UX-1917 resets to 8 peak above the ceiling, so the rule names them.
- A short-burst bare `-j` does not escape the rule. Ten jobs of about 2 ms each give a hook-measured peak of
  10 in 6 of 6 runs.
- A static-pie or static binary has no PT_INTERP, so the relay relays as today. That path holds.
- H1 and M7 wait on UX-2040.

Suspects, not reproduced:

- A dynamic make launcher that execs a static make: the gate loads in the launcher, -jN is kept, and the
  static make runs a private pool. Peak 8 would be named; at or below the ceiling it would fall under item 1.
- A 32-bit or musl make beside a 64-bit glibc jsgate.so.

Tried in this pass:

- **The hand-off decision:** a mode (scripts, static, static-pie, missing preload); two orders (option against
  assignment).
- **The peak rule:** capacity (at and below the ceiling); scale (10 jobs); a short-lived burst.
- **Not tried:** a forced race on the relay's check against the exec. The Proof holds that this
  single-threaded window is unreachable, and I found no second writer.

### Pass 3, on the third Decision (the proven hand-off, the reader kept, the evidence classifier)

The hand-off is still simulated: make runs on the caller's whole argv with the inherited auth and main's gate
loaded (`run.py ... none 1`). The relay path is base's wrapper, which this Decision keeps. The pool is 4.

new Highs: 0. 1859 is still blocked on UX-2040, pass 2, items 1 and 2. The hand-off sends every wrapped
`make -jN` into the gate; those makes run under the relay today. So both of 2040's Highs become reachable from
ordinary option builds, not only from assignments.

1. The hand-off proof against the guard's fixtures · a mode · J5' has a cell it can run on. **Medium, new,
   reproduced.**
   - None of the three pins' real ELF binaries can be exec'd directly. Their PT_INTERP paths
     (`/nix/store/...glibc-2.34` and `...glibc-2.40` `/lib/ld-linux-x86-64.so.2`) are absent, and running them
     gives `cannot execute: required file not found` for 4.2.1, 4.3 and 4.4.1.
   - So the only hand-off make the guard has is /usr/bin/make: 4.3 in this container, 4.4.1 on CI. J5' is
     never checked on 4.2.1, and never on 4.3 and 4.4.1 in the same run.
   - Product side, Low: the proof's `ld-linux*` name test passes for a make whose loader is missing. The
     Decision does not say what the relay does when execveat then fails ENOENT. By-path exec fails the same
     way, so a real sandbox cannot reach this.
2. The sandbox-sum rule over two concurrent top-level makes · two orders of the same two events · the row
   names an escape. **Low, reproduced.** `make -j8 & make -j8 & wait` in one sandbox peaks at 5 against a
   pool of 4, on base and on the hand-off. That is the protocol's one implicit token per independent client.
   The rule names the element, so any build that runs two top-level makes at once gets a row. The row is true
   (5 > 4) but is not an escape; it should say "k concurrent top-level clients" or allow N+k-1.
3. The proof passes a jsgate.so that make's glibc cannot load · a mode · make runs at all. **Low, reproduced on
   the sibling preload.** jsgate.so needs GLIBC_2.34. hook.so, built the same way, needs GLIBC_2.38 and stops the
   4.3 pin at load: `version GLIBC_2.38 not found`, rc 1. Class, machine and loader all match, so the proof
   passes. The failure is fatal and loud, on both paths, because UX-1856's preload is in every process. It
   belongs to UX-1856/prebuilt; the proof cannot help here.
4. The sandbox key with no invocation id · an identity that collides · the sum. **Low, a suspect.**
   `read_jobserver_escapes` keys a sandbox as `invocation or element`. Two concurrent sandboxes of one element
   with no invocation id add their sums: up to 2N against N, a false row.

Re-runs. The pass-1 and pass-2 cells were run against this Decision.

**Hand-off (simulated):**

- H4 `-j4 MAKEFLAGS=-j8`: width 4, peak 4.
- M5 `--jobs=8 MAKEFLAGS=-j1`: width 8, peak 4.
- UX-1847: peak 3.
- UX-1843's tree, on 4.3 and 4.4.1: total peak 3, each sub-make 1, rows width 2 and 3, no INTERNAL line.
- 4.2.1 and 4.3 `-j8` under a `fifo:` auth: rc 0, peak 4. Make forces -j8 and mints its own pool, so the
  hand-off needs no pair here.

**Relay path (base wrapper, gateless), on 4.3 and 4.4.1:**

| Cell | Peak |
|---|---|
| `MAKEFLAGS=-j8` | 4 |
| `MAKEFLAGS=-j` | 4 |
| H4 | 4 |
| M5 | 4, 0.95 s |
| `-j2 MAKEFLAGS=-j3` | 2 |
| `-j2 GNUMAKEFLAGS=-j3` | 3 |

The GNUMAKEFLAGS cell goes past its relay width of 2, through a hole in the reader, so the relay-width rule
must name it.

**Still pending:** H1 and M7 sit on main's gate until UX-2040 lands.

The proof transitions held: wrong-arch or unreadable jsgate.so, a `#!/bin/sh` make and a static or static-pie
make all fall to the relay and are held. A short burst does not hide a sum (pass 2: 10 of 10 in 6 of 6 runs).

Tried in this pass:

- **The proof:** a mode (wrong or missing preload, symbol versions, a script make, a missing loader).
- **The hand-off:** two orders (option against assignment, a nested mint); capacity (pre-4.4 under `fifo:`).
- **The classifier:** two orders (two top-level makes); an identity (the sandbox key).
- **Not tried:** a forced race on the relay's own check against its exec (single-threaded, no second writer).

### Pass 4, on the track A amendment (hand-off by probe; base e21033400)

new Highs: 0

Prototypes: /tmp/claude-0/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35/scratchpad/brk1859p/ (prober.c, jsgate.c with fixes 3-5, t1-t4.py, slowtok).

1. Medium (J5'): unsetenv at the top of jsgate_init runs in a `#!` pin's /bin/sh, so the pin's make never sees the var: no `g`, rc 2 on 4.2.1/4.3/4.4.1. Change: unsetenv only in a make/gmake image; add a hand-off cell on one `#!` pin.
2. Medium (J3'): forged var with make's real parent pid: `sh -c 'BGA_JSGATE_PROBE=1:$$ make -j4; echo rc=$?' | od -c` -> `g` on stdout, rc 0, 0 recipes. Change: probe branch also requires argc == 2 && argv[1] == "--bga-jsgate-probe" and the fd O_WRONLY; `as` strips BGA_JSGATE_PROBE; cell with forged pid == parent.
3. Medium (J5'): ulimit -n <= 900 always relays (F_DUPFD 900 fails) though the gate works there (peak 4 via high()'s rlim-64 fallback). Change: probe fd uses high()'s fallback; number travels in the var.
4. Low: hand-off runs before the 999999 clamp: -j1000000 2.1-2.4 s, -j10000000 14.5 s vs 1.0 s at -j8. Change: gate check after the clamp; relay above 999999.
5. Low: in prebuilt order jsgate's constructor runs first and exits, so a gated probe writes no START/END (20/20); "exit(0) so the hook's END is written" is wrong. With jsgate skipped, each wrapped make adds a closed START/END for `make --bga-jsgate-probe`. Change: correct the Proof line; assert no probe START in gated cells.
6. Low (reasoned): gate verb runs with catch set blocked; a signal to the prober during the probe is lost. Change: pending(catch) -> reraise before return.
7. Low (reasoned): after fail closed make still advertises its auth over an empty pool; a raw `read <&R` client with no implicit slot hangs. Change: one line in the protocol doc.

Held (measured): probe without jsgate harmless (rc 2 usage, vault 3/3, 0 recipes, FIFO kept); fail closed single make peak 1, vault 3, INTERNAL 0, said once, 4.05 s; recursive tree peak 1, no hang; signals during fail closed vault 3; stderr /dev/full rc 0; wide -jN on hand-off peak 4; probe cost 2.3-2.5 ms host, 3.3-3.7 ms pins (n=100, Python spawn included).
Not tried: remade-makefile re-exec through the real wrapper with a probe, ptrace spine, AT_SECURE, real noexec mount, PID namespace, the real `gate` verb.

## Required Fix

Delete the value branch of `bga_make_mf` and the value reading in `jobs_word`. The wrapper keeps the argv relay and
bare `-j`. Retire the classifier cells in `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` (its `jobs_word` assertions); their survivor is
`UX-1857`'s walk.

## Out of Scope

The argv `-jN` relay and bare `-j`, which a make with no hook (static, `env -i`) still needs.

## Acceptance Test

The review's walk (I2) passes with no value rewritten, and peak <= pool comes from the gate. Mutation: turn the gate
off (the value cells peak at 8: red).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. Track A: a make the gate's probe proves gated is handed its own `-jN`. Track B: the classifier
writes rows from evidence only. Both are in: track A `1ab28c83c` (the review fix included), track B `46326092d`.

### The gap, measured

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_minted_pools_books_hold_under_every_fault.py -k "<the track A cells>" --tb=line
#   token.c, jsgate.c, _common.sh at 96ad985f6 (recorded by the lane at that commit, not re-run)
E   AssertionError: host -j8: J5', the attach width is plain make's 8: []   (and H4, M5, 1919 (b), three more)
======================== 17 failed, 30 passed in 21.17s ========================
```

Track B's gap, from its reports: the base folds `jobs_word`'s MAKEFLAGS assignment text into rows (UX-1913..1919 false
rows); a sandbox peaks 6 against a ceiling of 4 with no make over its own width (UX-1843's tree, unnamed); `-j2 MAKEFLAGS=-j3` unnamed.

### The close, measured

```text
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py \
    tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
321 passed in 389.17s (0:06:29)
$ python3 -m pytest -q -p no:cacheprovider tests/unit/test_a_minted_pools_books_hold_under_every_fault.py
190 passed in 266.67s (0:04:26)
```

Track A's 2 chain cells that failed at 96ad985f6 pass on this head. The chain cells are timing-sensitive (UX-2052).

Track B, measured as built: the fold is no longer a row source; `assigned_bare_j()` is report-only (Ruslan 2026-12-11
10:04Z); a relay-width rule names `own pool`; a sandbox-sum rule names `sandbox over the ceiling` with no make blamed;
the gate state is recorded once per capture (`staged` is file presence, not proof of load). The jobs_word classifier
cells in `test_a_makes_own_width_is_a_ceiling_inside_the_pool.py` are retired; the survivor is UX-1857's walk.

Track A probe cost, `bench.py` (`make -j4`, fifo pool of 4, base and new interleaved, n=200): median 13.49 ms against
15.77 ms, added 2.27 ms against the 5 ms bound; no probe line in the plane-2 log over the 200 gated runs.

Review fix `1ab28c83c`: `say()` never writes a diagnostic into a pool (the gate's stderr takes the pool, vault, ctl,
done, L or the auth FIFO by `(st_dev, st_ino)`). The breaker on it reads 0 Highs.

### Mutations (recorded by the lane, not re-run by the closer)

| Mutation | Reddened | Count |
|---|---|---|
| `gate` returns 0 (verdict ignored) | 8 probe-negative cells J1 peak 8, 3 handed off, gate verb, argv relay path | 15 failed, 32 passed |
| `g` without g_on | no /proc (N,N) J1 peak 8; gate verb x2 | 3 / 44 |
| `g` without the GNU make image check | launcher, J1 peak 8 | 1 / 46 |
| ppid check dropped | another pid on a probe's argv: rc 0, stdout `g` | 1 / 46 |
| argv check dropped | the parent's pid on a plain make: stdout `g` | 1 / 46 |
| O_WRONLY check dropped | a read-only FIFO: rc 0 for make's usage 2 | 1 / 46 |
| fail-open restored in swallow | 5 FAILED cells and the late wrapped cell, peak 8 | 6 / 41 |
| close() arms the stop only with a ctl | the same 6: INTERNAL | 6 / 41 |
| unsetenv in every image | `#!` pins (4.2.1, 4.3): J5' `[]` | 4 / 43 |
| probe fd: no fallback below 900 | RLIMIT_NOFILE 512, J5' `[]` | 1 / 46 |
| `_common.sh`: W passed twice | 0.6 x SC_ARG_MAX argv, rc 126 | 1 / 46 |
| `_common.sh`: -j words dropped at the `as` exec | J5' on 7 cells, H4 `[]`, 1919 (b) `[4]` | 9 / 38 |
| `_common.sh`: gate checked before the 999999 clamp | -j1000000 handed off | 1 / 46 |
| track B: sandbox-sum rule removed, or relay-width rule removed | 5 red (1843 unnamed), 2 red (`-j2 MAKEFLAGS=-j3`) | 7 |
| track B: fold restored as a row source | 5 red (1919 (a) named at 8) | 5 |
| track B: named-slots accounting removed; subtree subtracted without `nm` | 1 each | 2 |
| track B: sandbox row takes a process's framing; sandbox kind branch removed | 5 each | 10 |
| track B: state write outside the try (ENOSPC); report ceiling None; `jsgate_state_path` not passed | 1 each | 3 |
| track B: `$` guard removed; cut-argv guard removed; residue keyed by pid; missing-jsgate branch | 3 / 1 / 1 / 1 | 6 |
| track B: sandbox-only title says the pool was left; state word back to `loaded` | 1 each | 2 |

Survivor, equivalent: `_escape_kind` testing unread before sandbox (the row's argv is "sandbox"). No cell reddens for
`as` keeping `BGA_JSGATE_PROBE` (the argv check answers a stray one first).

### Deviation from the Required Fix

Undeclared files touched by track B: `tests/unit/test_the_escape_reader_folds_finished_subtrees.py`,
`tests/unit/test_a_file_the_sandbox_replaced_in_the_bind_freezes_no_reader.py`, `docs/guides/jobserver.md`,
`docs/guides/cli.md`, `bga/findings.py`, `tools/jobserver_preflight.py`, `tests/quality_reference.json`. The
sandbox-sum residue (concurrent sandboxes, pid-keyed slots) is UX-2050.

## Codex (PR #417), answered

**Named peaks subtracted from the sandbox's peak hid another phase's slots: fixed.** Track B's rule took each named
make's own peak off the sandbox's overall peak, so a named make that ran before the over-ceiling work cancelled it.
The fold now logs the total's ops (bumps and marks keyed by the job's parent, commits, settles, the makes' tracks)
while a ceiling is handed, records each released parent's link and what it accounts (its own jobs for a make over
its relay, else every job below), and replays the log at `_emitted` without the accounted jobs: the residual is the
most unaccounted slots at once, and its candidates the makes alive at that peak. `nm` and `_accounted` are gone.

| `_tree_1843()` + an earlier `make -j8` (3 or 7 jobs, 0.06-0.25 s), ceiling 4 | before | after |
|---|---|---|
| 3 jobs | `{70: own pool}`, no sandbox row | sandbox row, 6 slots of 6, candidates 4, 30-32 |
| 7 jobs | `{70: own pool}`, no sandbox row | sandbox row, 6 slots of 7 |
| either, overlapping the six (1.0-3.0 s) | - | 6 slots of 9 / 13 |

Cost (`Fold(ceiling=4, slack=1.0)`, one `make -j8`, 20000 sequential 0.05 s jobs, tracemalloc peak): streamed
0.2 MB / 1.12 s before, 3.3 MB / 1.18 s after - the log is per sandbox, linear in its jobs, freed with the sandbox,
and absent with no ceiling. All at once: 43.4 MB / 1.67 s before, 45.6 MB / 1.71 s after.

| mutation | reddened | run |
|---|---|---|
| e66d773dc's `pool_escapes.py` (peaks subtracted) | `{70: 'own pool'} == {2: 'sandbox ...', 70: ...}`, both cells | 2 failed |
| the replay drops no job (every parent free) | `(7, 7) == (6, 7)`; overlapping `(9, 9) == (6, 9)` | 2 failed |
| the candidates read from the total's peak | `[70] == [4, 30, 31, 32]` (7 jobs) | 1 failed |
| the relay-over make accounts its subtree (`_OWN` -> `_SUB`) | `test_a_relay_makes_own_jobs_are_not_its_subtrees` | 1 failed |

**A sandbox with no END records crashed the report: fixed.** An interrupted capture whose STARTs were swept settles
every pending job unconfirmed, so `box.total.result()` is None (`peak or None`) and `_emitted` compared it with the
ceiling. It reads `or 0` there, as `_residual` does. Introduced by 41c00e086: `3098c5c0c` has no ceiling, so no
comparison.

| `read_jobserver_escapes(log, None, 4)`, `make` at 1 s, two `sleep` STARTs at 3 s and 5 s, no ENDs | before | after |
|---|---|---|
| result | `TypeError: '<=' not supported between 'NoneType' and 'int'` | `{}` |

| mutation | reddened | run |
|---|---|---|
| `_emitted`'s `or 0` removed | `test_an_interrupted_capture_with_no_end_records_reports_no_sandbox_row`, the TypeError | 1 failed, 69 passed |

**A peak raised at a job's settling listed the makes alive then, not at the peak: fixed.** With `slack=1.0` a pending
job settles later than it ran, and `_seen` snapshotted the makes at the settlement. Each `_Level` now takes `_snap()`
whenever it raises a segment's stored value (or the peak) at the commit, keeps it on the segment, and a settling
carries it with the value into the previous segment or the peak; `_Total` and `_Residual` differ only in `_snap`.
`3098c5c0c` has no ceiling path and no witness: no row there lists candidates.

| make A: 5 jobs at 1 s, four end at 3 s, A at 3.5 s; make B at 4-6 s; last job ends 5 s; ceiling 4, `slack=1.0` | before | after |
|---|---|---|
| sandbox row candidates (total path) | `[31]` (B) | `[30]` (A) |
| the same beside a named `make -j8` (residual path) | `[31, 70]` | `[30]` |

Cost (the 20000-job `make -j8`, `Fold(ceiling=4, slack=1.0)`): 1.17 s / 3.2 MB before, 1.19 s / 3.2 MB after.

| mutation | reddened | run |
|---|---|---|
| snapshot at settlement (`_snap()` for `mark.wit`, both branches) | the new cell, `[total]` and `[residual]` | 2 failed |
| `_Residual._snap` returns `[]` | `[residual]`, `test_a_named_make_in_another_phase_hides_no_slots` x2 | 3 failed |
| `_Total._snap` returns `[]` | `[total]`, the UX-1843 tree, 3 framing cells | 5 failed |
