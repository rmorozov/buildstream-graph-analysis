# UX-1512: the wrappers acquire and release in shell, so a signal or a timeout can split the read from its ledger row

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1510` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py`, `tests/unit/test_the_protocol_names_every_row_kind.py`, `tests/unit/test_a_wrapper_reaches_its_token_helper_or_runs_at_width_one.py`, `tests/unit/test_a_torn_ledger_row_swallows_no_other_row.py`, `tests/unit/test_a_raw_byte_element_is_one_key_whichever_writer_wrote_it.py`, `tests/unit/test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py`

## Motivation

Six wrapper defects shared one cause: `sh` cannot read a token and record it as one step a
signal cannot split. A signal during the EXIT trap paid twice (3 -> 6); `timeout -s KILL`
fired after `dd` read 3 tokens (3 -> 0); a kill mid-acquire lost them; the byte read was not
the byte returned. `_common.sh` is 778 lines and needs `sh`, `dd` and `timeout` inside the
sandbox. Ruslan (2026-12-01) chose a small C helper over the Rust `jobserver` crate, built
the way `hook.c` and `spine.c` already are, to avoid a Rust toolchain.

## Decomposition

surfaces: new `tools/native_trace/token.c`; `tools/native_trace/prebuilt` and its stamp; `_common.sh`'s acquire and release; `setup.py`'s prebuilt wheel
guards: the harness's wrapper seeds (`UX-1510`) replayed against the helper
gap: a static link per arch; the auth styles `fifo:`, `R,W`, `--jobserver-fds`
track: bounded

## Required Fix

`bga-token run -- tool args`: block signals, parse the auth, check that the fd pair is one
FIFO by device and inode, open a fresh description, acquire with a `poll` deadline, fork and
exec the tool, wait, write back the exact bytes read, append the ledger row in one
`O_APPEND` write, then re-raise any held signal. Static link, built through
`prebuilt.compiler()` and stamped beside `hook.c`. The shell wrapper keeps the argv work
and execs the helper.

## Out of Scope

Moving linker argv pinning into C. SIGKILL: the protocol loses tokens there, and the audit stays.

## Acceptance Test

The wrapper race reproductions from #359/#362 pass with the helper and fail with the shell
acquire. Mutations: unblock signals before the ledger append (red), return `+` instead of
the byte read (red), drop the inode check (red).

## Decision

Architect, 2026-12-02, on d9dfad9a8. Premise corrections: `_common.sh` is 778 lines (`wc -l`), not 538. The five
wrapper seeds are fixed in shell at HEAD (UX-1450, UX-1452, UX-1460 and the #362 follow-ups; their tests are green),
so "fails with the shell acquire" has no shell to fail against; the negative side is the mutation table below plus
the pre-fix reds those rows already record. The Required Fix's order (bytes back, then the ledger row) is the one
#362:98 showed mints 3 -> 6; the owner chose row-then-bytes (`_common.sh:88-90`, `:102-107`), and the helper keeps it.

```text
Route:     the wrapper does the argv-free work (guard, find real, probe, auth) and execs `$BGA_TOKEN run --tool T
           --cap N --budget-ms M -- "$0" "$@"`; bga-token (static C, same pid) blocks CHLD and every catchable
           signal whose default kills (session, verifier H3: signal(7)'s Term and Core rows and the realtime ones,
           less KILL and the faults SEGV BUS ILL FPE TRAP SYS), parses
           fifo:/R,W/--jobserver-fds, checks one FIFO by st_dev+st_ino, opens a fresh O_RDWR description, polls to
           the deadline, reads <= cap bytes once, appends `acquire` in one O_APPEND write, forks a child that sets
           BGA_TOKEN_GRANT=T:<helper pid>:<held+1>, restores the mask and execs the wrapper; the wrapper honours the
           grant only when it names its own tool and $PPID, unsets it, and `bga_launch exec <width>`; the helper
           forwards a held signal to the child, waits, appends `release` (refused + AUDITED=1: keeps the bytes,
           exits 1), writes the exact bytes back, then re-raises a held signal or exits with the child's status.
           Untrusted auth: `unavailable`, width 1. $BGA_TOKEN missing or not an executable file: `unavailable`,
           width 1
Rejected:  an argv placeholder (gold's width-1 form is one word, width>1 is four-five, _common.sh:377-381: the count
           of words depends on the width); the helper owning argv (Out of Scope: argv pinning stays in shell); a
           shell fallback (keeps the race the owner's direction removes); BGA_WRAPPER_FORK on the child (trips :705)
Files:     tools/native_trace/token.c (new); tools/native_trace/prebuilt.py (SOURCES, token_argv: -static like
           spine_argv); tools/bst_native_build_tracer.py (compile_token into bind_dir beside compile_spine, :2753, when
           the wrapper dir is set, :2912); tools/native_trace/bwrap_shim.py (_wrapper_mount :726 sets BGA_TOKEN=
           <bind_dst>/bga-token, in replace mode too); tools/native_trace/wrappers/_common.sh (bga_trusted, bga_hold,
           bga_release, bga_on_signal, bga_arm go; grant branch before the depth bump at :711; the exec at :770-777);
           docs/design/jobserver-protocol.md (:30, :66-67, :74-76); docs/guides/wrapper-contract.md (:88-95, BGA_TOKEN);
           docs/guides/cli.md:150 (the budget now bounds the wait); tests/token_fault.py (new, ctypes ptrace driver);
           tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py (new); tests/conftest.py (a session
           helper build exported as BGA_TOKEN); tests/unit/test_the_protocol_names_every_row_kind.py (C_WRITERS);
           retire tests/unit/test_a_wrapper_killed_mid_acquire_loses_no_token.py whole and
           test_a_signal_during_repayment_pays_once_and_still_kills in test_a_signalled_wrapper_returns_its_tokens_once.py
           (their dd/date/timeout shims no longer run: vacuous); refit MAX_HELPERS in
           test_a_token_costs_a_bounded_number_of_operations.py to the measured count
Guard:     tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py - the real static binary under
           tests/token_fault.py (PTRACE_SYSCALL; the forked child untraced); a clean run lists the syscall sites
           from the first vault read to exit, and their order is the harness Client's (take, acquire row, release
           row, give back); 20 seeds pick (site, fault) from {INT, TERM, HUP to the helper or its group, ENOSPC and a
           short write on each ledger append, EAGAIN on the write-back, the deadline expiring before the read, the
           tool killed, SIGKILL}; the five seeds by name: #359 _common.sh 99 (TERM during the release append),
           158 (two open unrelated pipes), #362 254 (deadline at the read), 98 (ENOSPC on release, AUDITED=1),
           104 (the same, AUDITED unset). Vault bytes seeded distinct (`abc`); x86_64 only, skip named elsewhere
Mutation:  unblock signals before the acquire append; write `+` back instead of the bytes read; drop the st_ino
           comparison; write the bytes back before the release row; ignore BST_TRACE_JOBSERVER_AUDITED
Class:     product (R4)
Invariant: tokens are conserved by bytes: after exit, vault multiset + bytes an open `acquire` row names == before;
           every `acquire` has at most one `release`; under a catchable signal or fault the open term is 0 unless the
           release row was refused with AUDITED=1 (then exactly held, owned by the audit's one refund); under
           SIGKILL the vault never holds more than before (loses, never mints - #362:105 stays Out of Scope)
Split:     A then B, sequential (both edit prebuilt.py): A everything above; B the wheel
Question:  none that changes the goal; two contract notes below
```

Track B (wheel): `prebuilt.build()` compiles three (`bga-token` static like `spine`, `prebuilt.py:76-77`), the stamp
gains `token.c` under `sources` (additive: an older stamp lacks it, `find("bga-token")` returns None, the capture
compiles); `glibc` stays the hook's floor (a static binary has no `.gnu.version_r`); `setup.py` unchanged. Files:
tools/native_trace/prebuilt.py; tools/bga_doctor.py:175 ("hook, spine and token helper"); .github/workflows/ci.yml
(:1137 counts 4 files; :1238 the doctor text); tests/unit/test_a_wheel_carries_its_hook_prebuilt_or_compiles_it.py
(PREBUILT_FILES, the sources loop). Guard: that test - the prebuilt wheel carries bga-token and find() serves it only
while token.c's sha256 matches. Mutation: drop token.c from SOURCES; build it without -static (the manylinux job's
static check reds). manylinux2014's glibc 2.17 static link is the spine's, already green there.

Protocol page: no `**Version:**` bump - its rule (:15-17) bumps on a kind, action, auth style or the invariant, and
none changes; an old copied `_common.sh` still speaks the same rows. `t` becomes clock_gettime(CLOCK_REALTIME) in
token.c. The guard gains C_WRITERS = ("tools/native_trace/token.c",): every `ledger_row(` call's first argument a
string literal, else a loud failure, with a loud-failure case like the shell's. UX-1516's `check` reuses token.c's
trust function; name it `token_check` now.

Estimate: A ~330 C + ~40 shell/Python - ~140 shell + ~420 test (driver ~170, walk ~160, guard ~40, conftest ~20,
refits) - ~250 retired test lines; opus implementer (judgement, systems code, > 150 lines); opus verifier plus blind
Haiku; breaker due (named invariant). B ~35 lines, sonnet, after A merges.

## Outcome

Track A (track B, the wheel, is separate). Retired, as the Decision names: `test_a_wrapper_killed_mid_acquire_loses_no_token.py` whole and `test_a_signal_during_repayment_pays_once_and_still_kills` (their `dd`, `date` and `timeout` shims no longer run).

**Gap measured** (d9dfad9a8): `_common.sh` 778 lines (`wc -l`); a held tool started `dd` twice and `timeout` once in the sandbox (`MAX_HELPERS = 8  # measured: 4 readlink, grep, timeout, dd for the probe, dd for the read`), and acquire and release were shell steps a signal could split; the pre-fix reds are UX-1450's, UX-1452's and UX-1460's.

**Close measured**: `_common.sh` 649 lines; `bga-token` (`token.c`, 400 lines) blocks INT, TERM, HUP and CHLD first, takes, writes `acquire`, forks the wrapper with `BGA_TOKEN_GRANT`, writes `release`, then the bytes.

```text
$ python3 -m pytest -n 0 -q tests/unit/test_no_signal_or_fault_splits_a_token_from_its_row.py
26 passed in 3.41s
clean run's sites: poll vault, read vault, getpid, openat, write ledger acquire, close, getpid, sigtimedwait,
  clone, sigtimedwait, wait4, getpid, openat, write ledger release, close, write vault, sigtimedwait, exit_group
seeds 0-19 picked: SIGTERM 5, deadline 4, EAGAIN 3, SIGKILL 2, short 2, ENOSPC 2, toolkill 1, SIGHUP 1
helpers a held tool starts, held 0, 4, 16 alike (test_a_token_costs_a_bounded_number_of_operations.py):
  ['readlink' x4, 'grep', 'readlink' x4]   no dd, timeout or date; MAX_HELPERS 8 -> 9
$ python3 -m pytest -n 2 -q <230 files dev_touching.py --base d9dfad9a8 names that read the touched surfaces>
1 failed, 3939 passed, 65 skipped in 782.42s   (the one: a stamp fixture lacking token.c, fixed; 31 passed)
```

**Mutation table** (`tokens` the guard's file, `protocol` the row-kind guard; each restored from a copy, 47 passed after):

| mutation | reddened | count |
|---|---|---|
| unblock signals before the acquire append | named seed 359-99, seeded walk | 5 failed, 21 passed |
| write `+` back instead of the bytes read | the clean fixture's byte check (every walk test) | 1 passed, 25 errors |
| drop the `st_ino` comparison | `test_359_158_two_open_unrelated_pipes_are_no_pool` | 1 failed, 25 passed |
| write the bytes back before the release row | the clean run's order, named seeds, walk | 5 failed, 21 passed |
| ignore `BST_TRACE_JOBSERVER_AUDITED` | named seed 362-98, walk | 4 failed, 22 passed |
| protocol: the C scanner skips a kind it cannot read | `test_a_c_kind_the_scanner_cannot_read_fails_loudly` | 4 failed, 17 passed |
| protocol: `C_WRITERS = ()` | both-ways table check, derivation | 2 failed, 19 passed |

**Verifier holds H2-H5** (at 5cace25c4). The walk's tool (Python) blocks every signal, writes `ready`, records the first and its `si_pid`; every `CATCHABLE` signal goes to the helper alone at the wait (after `ready`), the acquire and the release. The wait is the first `sigtimedwait` after the clone: CI's glibc (ubuntu-26.04) masks all around fork's clone and restores the held mask, so clone+1 was `sigprocmask` there (simulated: clone+1 47 failed, this 171 passed; the clone or the pre-fork wait instead, 47 failed each). The grant child re-runs as `<shell> "$0"` when `$0` has no `/` or no +x (`/proc/$$/exe`, `$BASH`, `/bin/sh`); a +x one runs under its shebang's `/bin/sh` even under bash, as before. Gap: this commit's guards against 5cace25c4's `token.c` and `_common.sh`:

```text
$ python3 -m pytest -n 1 -q <the two guard files>          (5cace25c4's token.c and _common.sh)
141 failed, 30 passed   (wait site 44 = 47 but INT TERM HUP; acquire/release 88; walk 6; named xfsz 2; fsize 1)
4 failed, 6 passed      (no-x under dash and bash: rc 127; BGA_TOKEN a directory under dash and bash: rc 126)
$ python3 -m pytest -n 1 -q <the same, this commit>     171 passed in 16.78s; 10 passed in 2.79s
clean run's sites: poll vault, read vault, getpid, openat, sigpending, write ledger acquire, close, getpid,
  sigtimedwait, clone, sigtimedwait, wait4, getpid, openat, sigpending, write ledger release, close, write vault,
  sigtimedwait, exit_group
seeds 0-19 picked: deadline 4, toolkill 3, SIGKILL 2, EAGAIN 2, short 2, ENOSPC 1, fsize 1, SIGQUIT 1, SIGRTMIN+n 4
```

| mutation (`tokens` the walk's file, `wrapper` the width-one file) | reddened | count |
|---|---|---|
| delete `kill(child, s)` (H2) | every wait-site test: the tool never names the helper | 47 failed, 124 passed |
| drop SIGINT from `caught[]` (H2) | SIGINT at the wait, the acquire and the release | 3 failed, 168 passed |
| `caught[]` back to INT TERM HUP, no realtime loop (H3) | the 44 others at all three sites, walk, named, fsize | 141 failed, 30 passed |
| drop SIGXFSZ from `caught[]` (H4) | fsize named and prefilled, XFSZ at three sites, walk | 7 failed, 164 passed |
| `quiet_write` keeps its own SIGXFSZ (H4) | fsize named (rc -25, not 1), prefilled (no fork), walk | 4 failed, 167 passed |
| wrapper: `BGA_TOKEN` checked with `-x` alone (H5a) | the directory case, dash and bash | 2 failed, 8 passed |
| wrapper: re-run by `"$0"` always (H5b) | the no-x case, dash and bash | 2 failed, 8 passed |

**Review fixes** (breakers at 0958dbc6c, 9a8561130): pass 1's heal (read the last byte, then write) made a row cut at
its `\n` refused yet later valid (vault 6 of 4; 2 of 4) and raced another appender. Every writer now writes `\n{...}\n`,
reads nothing, and counts it written iff it got through its `}`; readers skip blank lines and read a parsing last row
with no newline once (protocol Version 3). `final`'s `surplus` is at least `vault - pool`. After: `acqm1.py`,
`nminus1.py` cuts 0-3 balanced; `race.py` cannot arm. Guard `test_a_torn_ledger_row_swallows_no_other_row.py`. Failed:
C `w == n` 2, no leading `\n` 4; `_landed` `==` 65, no leading `\n` 92, last-byte read before the write 35; tail,
`_complete_rows` no parsing last row 16, 14, blank lines as rows 60; shim `==` 1, no `\n` 3; `surplus_max` (pass 1) 1.

**Review 3** (breaker at b0c61fb67): a helper row cut inside `é` raised `UnicodeDecodeError` out of `iter_jsonl_rows`
(`stop` raised, no `final` row): readers decode per line; writers keep their bytes (protocol page); `_common.sh` escapes
`"`, `\`, a control character `?`. bash line-buffers: a shell row is two writes, its `\n` alone (strace; `printf '%s'`,
`echo` too), and a helper row at `n - 1` between glued (vault 2 of 4): a line's objects side by side are each a row. Past
RLIMIT_FSIZE `bga_ledger` died of SIGXFSZ (rc 153, no tool): ignored for its write, the default back before the exec, no
fork. After: `e2e_utf8.py` 1 `final` row, `utf8tear.py` no raise, `glue.py bash` vault 4 balanced. Failed: text-mode
stream 2; no escape 2, control kept 2; one object a line 2, pool readers 2; no trap 2, no reset 2.

**Track B, the wheel** (8b6722227 ships `bga-token`; a0a4b5759 the doctor and CI). Gap at 72a6d6d18: `check_compiler` asked
`find("hook.so")` and `find("spine")` alone, so a stale `token.c` read `ok` with no compiler (`[token.c]` 1 failed, 3 passed).
Close: it needs all three, its text "prebuilt hook, spine and token helper match"; ci.yml counts 4 prebuilt files and greps
that text. At a0a4b5759 (the verifier's reading), the 165 files `dev_touching.py --base 72a6d6d18` names, `-n 1`: 4968
passed, 45 skipped, 0 failed. A follow-up commit guards a missing `bga-token` and a stamp lacking `token.c` (doctor FAIL
both); the wheel file 19 passed. Mutation: drop `find("bga-token")` - `[token.c]` and both new cases, 3 failed, 3 passed.
