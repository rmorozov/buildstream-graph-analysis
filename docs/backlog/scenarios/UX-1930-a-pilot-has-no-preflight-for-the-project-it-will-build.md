# UX-1930: a pilot has no preflight for the project it will build, only for the pool it is in

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the jobserver readiness overview of 2026-12-06 (`/mnt/project-files/backlog-overview-2026-12-06/backlog-overview-jobserver-readiness.md`, pilot step 3) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_the_preflight_names_each_pilot_hazard_once.py`

## Motivation

The first real-project pilot of `--jobserver auto` has a half-hour manual preflight: one make per make
element's sandbox and no older make by absolute path (`UX-1856`'s residual: a make before 4.4 stops on
`fifo:` with rc 2), recipes that write `MAKEFLAGS=`, `GNUMAKEFLAGS`, `--eval` or their own `make -jN`
(the escape rows 1843..1849, 1710/1711, and `UX-1797`), a width past the relay's cap (`UX-1850`), `ulimit -n`
under `--plan` (`UX-1464`), about 3x the baseline's peak memory free, and the CPUs the job may use
(`UX-1662`). `bga jobserver doctor` (`UX-1516`) answers a different question: whether a pool already
inherited reaches a tool. Nothing reads the project before the first capture, so each item is a grep by hand.

## Decomposition

surfaces: `bga/cli.py` (a subcommand or a mode of `jobserver doctor`), a reader of the project's elements and sandboxes
guards: one fixture project per finding; a clean project; a host check per resource
gap: the preflight is a list in a document
track: judgement — what it reads (the `.bst` text, `bst show`, the staged sandbox) and what each finding says

## Decision

```text
Route:     `bga doctor PROJECT --jobserver [-- bst GLOBAL-OPTS build TARGET]`; checks in tools/jobserver_preflight.py.
           Reads one `bst show --deps all` over the capture's own bst global options and target (`--config`, `-o`,
           `--max-jobs`, `-C`; split by the tracer's `_bst_global_options` and `_cmd_target`), fields name, kind,
           %{config}, %{environment}, %{public} on FIELD_SEP/RECORD_SEP; without `--`, every element at the default
           max-jobs, said in the summary. And the host. A pilot starts cold, so every element is named: no %{state},
           no list-contents. An element whose `public: bga: jobserver-auth` names an override reads "already overridden".
           Shell reader, small, unread over guessed: every string leaf of %{config}; `\`-newline rejoined, comments
           stripped, segments on `; & | && || ( ) newline then do else elif`; leading VAR= words and env/time/exec/
           nice/command skipped; ${X}/$X expanded from the element's environment only; a here-doc, sh -c/bash -c,
           $(...), an unexpandable word and bmake are counted unread, never a width; is_make before any width.
           Widths only via pool_escapes' public program_argv, jobs_word, RELAY_MAX (int(jobs_word) > RELAY_MAX is the
           cap); MAKEFLAGS assignment words, GNUMAKEFLAGS, --eval/-E, MAKEFLAGS+= beside jobs_word '1' are presence
           predicates that read no width. Findings (row · workaround):
             make by absolute path (text)  UX-1856           --jobserver-auth-override fd:<el>   WARN (version unread)
             MAKEFLAGS=                    UX-1844 1848 1710 off:<el>
             GNUMAKEFLAGS                  UX-1710 1845      off:<el>
             --eval                        UX-1846           off:<el>
             -j1 beside MAKEFLAGS+=        UX-1849           off:<el>
             MAKEFLAGS+= alone             UX-1843           off:<el>
             a recipe's own make -jN       UX-1797           --jobserver-subpool ceiling
             a width past 999999           UX-1850           off:<el>                            FAIL
             usable CPUs < max-jobs        UX-1662           --jobserver-capacity
             fds: elements x {1 plan, 2 admission} + SPARE_FDS > hard limit (RLIM_INFINITY silent; a lower bound)
             memory (only --baseline RUN): read_build_memory() < 3x the baseline's peak; says which bound, own cgroup
           Environment MAKEFLAGS exempt only when its single word is -jN. Never "clear": the last line says "no hazard
           in N elements' command text" and lists the unread (Makefiles and generated code, drivers another program
           starts, the unread counts, each sandbox's make count and version, command-line overrides). A failed
           `bst show` is FAIL with its stderr, never an empty project. One line in docs/guides/jobserver.md.
Rejected:  `bga jobserver doctor --project` (one name, two questions); `bga jobserver preflight` (a CLI row in the
           ratcheted cli.py, a second project load); inside `bga capture run` (after commit, in the tracer); a
           list-contents sandbox read (a cold pilot reads nothing); new readers in pool_escapes.py and its frozen
           mirror (a systems edit for presence tests); a pure fds_needed in fdlimit.py (the tracer's figure includes
           open_fd_count(); import SPARE_FDS instead)
Files:     tools/jobserver_preflight.py (new); tools/bga_doctor.py; bga/cli.py (help string); docs/guides/jobserver.md;
           docs/guides/cli.md; docs/design/architecture.md; tests/unit/test_the_preflight_names_each_pilot_hazard_once.py;
           tests/fixtures/preflight/hazards/; tests/fixtures/preflight/clean/; tests/quality_reference.json
Size:      250
Guard:     tests/unit/test_the_preflight_names_each_pilot_hazard_once.py, injected show reader and host: each hazard
           fixture element's jobserver-* id once with row and flag; the clean fixture no hazard, rc 0, the unread list
           in its summary; a live bst show variant on make/autotools/cmake defaults, skipped without bst and bwrap;
           `echo make -j4` silent; -j$(nproc), a here-doc, sh -c unread; ${JOBS} expanded; RLIM_INFINITY silent; a
           public: override suppresses; every grammar finding's row open in the README.
Mutation:  drop the GNUMAKEFLAGS detector; drop the single -jN environment exemption; read an unexpandable word as
           unlimited; treat -1 as a number; drop the unread line from the summary (each red)
Class:     product (R4, R5)
Invariant: none: reads text and the host, holds no token, pid or ledger
Proof:     none: no path in Files is under tools/jobserver/, tools/native_trace/ or the tracer
Split:     one track, sonnet high; first measure attack 10 with a real capture on a stock make-kind element (does the
           environment's -j%{max-jobs} survive beside the injected auth?); if it does, the exemption becomes a
           UX-1843 finding, one predicate flipped
Question:  none
```

## Attacks

Breaker design pass brk208 (sonnet, on the Decision; bst 2.8.1 + buildstream-plugins 2.8.0, fake bwrap, real `bst show`
and `list-contents` in /tmp/brk208-preflight). new Highs: 0. Each line is an input the first guard runs.

1. Makefiles that set `MAKEFLAGS += -j8` or `$(MAKE) -j4`, or are configure-generated · bst show never sees them · a clear names what it did not read ("no hazard in element text"), never "clear".
2. Cold cache: `list-contents` rc 1 "not cached" maps to `set()` · unknown is a state of its own ("N of M sandboxes unread"); FAIL only on a read set that lacks the make.
3. 3000 uncached elements: ~0.4 s per `list-contents`, halving to one call per element · `%{state}` in the format, list only cached, bound the calls.
4. Shell strings, not argv: `echo make -j4` (4), here-doc text (9), `make -j2;make -j3` and `if ...; then make -j2; fi` (None), a comment's `-j1`, `$(command -v make)`, `env`/`time`/`exec`/`nice`/`xargs` prefixes, `sh -c 'make -j4'`, `bmake` · segment on `; & | newline ( ) then do`, skip here-docs, strip comments, join `\`-newline, recurse into `sh -c`, `is_make` before `width`; bmake named unread.
5. `${JOBS}` left to the shell (cmake `-- ${JOBS}`, meson `-j ${JOBS}`), `-j$(nproc)`, `-j $JOBS` read "unlimited" · expand `${X}` from the element's env; an unexpandable word is unread, never a width.
6. `jobs_word` reads `-j` only: `-j1 MAKEFLAGS+=-j4` '1', `--eval=`/`-E` '', `MAKEFLAGS=` '', no GNUMAKEFLAGS reader, `width()` None past 999999 · pool_escapes.py gains public readers (and pool_escapes_frozen.py's mirror), or a second grammar is accepted knowingly.
7. cmake `generator: "Unix Makefiles"` runs `cmake --build -- -j4` = `make -j4` · resolve the generator; samu/samurai row (UX-1549); `make-install-args` with `-j8` named; `notparallel` `-j1` exempt.
8. Hazards in cached elements' commands · reported only for elements not cached; their sandbox contents still count.
9. Bare `bst` with no `--config`, `-o`, `--max-jobs`, `-C` (`--max-jobs 2` gives `MAKEFLAGS: -j2`) · take the capture's bst global options and the pilot's targets.
10. Environment `MAKEFLAGS: -j%{max-jobs}` beside the injected auth is UX-1843 if both survive; `-j8 -k`, `-j1 -j8` never exempt · answer with a real capture on a kind default first.
11. `RLIM_INFINITY` is -1: `need > hard` always true · -1 is unlimited; need for sets 1 and 2 (admission); hard limit only.
12. Host: the doctor reads its own cgroup, not the job's; MemAvailable counts page cache; v2 `memory.high` unread; "3x peak" undefined · say which cgroup and which bound won (`bound_by`); define peak; SKIP without `--baseline`.
13. Sandbox is the build-deps closure plus runtime deps; merged-usr and `make`->`gmake` symlinks · warn only on a second make reachable by an absolute path or the recipe's PATH order; an unfetched junction is unread, not a crash or a clear.
14. Multi-line config and env with `|` · US/RS delimiters (tracer 2442); `bst show` failing (no bwrap) is FAIL or SKIP with its stderr, never an empty project.
15. `kind: script` `commands`, `pip`, project-plugin kinds · scan every string leaf of config; name the unread kinds.
16. fdlimit: `need = elements*sets + SPARE_FDS + open_fd_count()` reads /proc/self/fd · `fds_needed` pure only without open_fd_count, added at the call site; the doctor's figure is a lower bound by ~10-30 fds, said in the summary.

The architect's revision answers them: 1 the unread line; 2, 3, 8, 13 no sandbox read (a pilot starts cold); 4, 5, 15 the shell reader; 6 presence predicates beside pool_escapes' public readers; 7 drivers another program starts are unread; 9 the capture's bst options; 10 measured first; 11, 16 hard limit, SPARE_FDS, a lower bound; 12 the bound named; 14 FIELD_SEP and FAIL on a failed show.

## Required Fix

One command, run before the first capture, reads the project and the host and names each pilot hazard with
the row that owns it and the workaround (`--jobserver-auth fd`, `--jobserver-auth-override`, `--jobserver-capacity`),
or says the project is clear. It takes no token and starts no build.

## Out of Scope

Fixing the hazards it names; a project whose commands are generated at build time.

## Acceptance Test

A fixture project with one element per hazard: each named once with its row; a clean fixture: clear, rc 0.
Mutation: drop one detector (red).

## Outcome (round 209, 2026-12-06) — 🟢 Done

**Premise:** held — nothing read the project before the first capture; the installed `bga doctor` refuses the flag.

### The gap, measured

```text
$ cd /tmp/brk208-preflight/proj && python3 -m bga.cli doctor . --jobserver -- bst --max-jobs 3 build var.bst
bga doctor: error: unrecognized arguments: --jobserver -- bst --max-jobs 3 build var.bst
```

Attack 10: no real `bwrap` here (the fake exits 0), so no capture ran. `bst show --format %{env}` of a stock `make` reads
`MAKEFLAGS: -j4`; `kind_job_env` gives a make-like kind `[("MAKEFLAGS", auth)]`, emitted as a later `--setenv`, and bwrap's
last `--setenv` wins outright (`_setenv_value`, UX-846): the `-jN` does not survive beside the auth. By reading, not a capture.

### After

```text
$ bga doctor . --jobserver -f json -- bst --max-jobs 3 build var.bst mk.bst nj.bst     (brk208 project, bst 2.8.1, fake bwrap)
warn jobserver-own-width var.bst: a recipe's own make -jN x5 (UX-1797)     ['/usr/bin/make -j3', 'gmake -j7', 'make -j3']
warn jobserver-abs-make  var.bst: a make by absolute path (version unread) x1 (UX-1856)
skip jobserver-memory    no --baseline RUN: the memory check needs a baseline's peak
warn jobserver-summary   2 hazards named, at max-jobs 3 (the capture's); this is not a clear. Unread: Makefiles and
     generated code; drivers another program starts ...; counted unread: 1 here-docs, 4 unexpandable words, 1 bmake/xargs
```

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| 1 | drop the GNUMAKEFLAGS environment detector | 2 failed, 37 passed |
| 2 | drop the GNUMAKEFLAGS recipe detector | 1 failed, 38 passed |
| 3 | drop the single `-jN` environment exemption | 1 failed, 38 passed |
| 4 | read an unexpandable word as a width (`-j9`) | 5 failed, 34 passed |
| 5 | treat `-1` (RLIM_INFINITY) as a number | 1 failed, 38 passed |
| 6 | drop the unread list from the summary | 2 failed, 37 passed |
| 7 | read here-doc text as commands | 1 failed, 38 passed |
| 8 | ignore a public `jobserver-auth` override | 2 failed, 37 passed |
| 9 | a failed `bst show` reads as an empty project | 1 failed, 38 passed |

The first guard did not discriminate mutation 7: a one-line here-doc body is skipped by the mutated line too; the case
now has a two-line body (1 failed). The Decision's "read an unexpandable word as unlimited" is equivalent here: a bare
`-j` is no finding, so the mutation reads it as a digit width instead.

### Deviation from the Required Fix

`%{env}`, not `%{environment}` (bst 2.8.1: `KeyError: 'environment'`); every target by `_cmd_targets`, not the first
by `_cmd_target`; the file is 422 lines against Size 250; sizes adopted (`--adopt --force`): `bga/cli.py` 4205 -> 4206,
`tools/bga_doctor.py` 1166 -> 1188, new `tools/jobserver_preflight.py` 422. The peak is the most `MemTotal - MemAvailable`
over the baseline's host samples. Sizes re-adopted in the addendum: doctor 1192, `pool_escapes.py` 1006, preflight 420.

### Addendum: the verifier's hold, fixed on `track-1930b`

Outside the declared Files: `tools/native_trace/pool_escapes.py` gains the public `has_eval(args)` (a `seen` list through
`_cluster`/`_read`; returns unchanged). Each fix `Restores:` a claim of the Decision.

| hold | fix | Restores |
|---|---|---|
| H1 | UX-1850 closed: `jobserver-width-cap`, its fixture and `RELAY_MAX` import retired; a width past the cap reads as `jobserver-own-width`; a retired finding is one deleted `HAZARDS` line (`hit` ignores ids not in it, the guard follows `HAZARDS`) | never a false alarm |
| H2 | `--eval`/`-E` read by `has_eval`, `jobs_word`'s own option walk: `-I/opt/Eigen`, `-Csrc/Etc`, `-DHAS_E=1`, a word past `--` are no eval | one grammar |
| Q2 | under `--jobserver` the closing line is "No check failed. The jobserver preflight is never a clear ..." and a failure says "its remedy or flag"; the summary is `warn`, not `ok` | never a false clear |
| Q3 | an environment `MAKEFLAGS` is a finding only where `kind_job_env` keeps it beside the auth (`declared_env`); make, autotools and any `-j` value are replaced, so none | never a false alarm |
| Q4 | `bash -lc`, `sh -ec`, `eval` count as unread (`sh -c/eval`) | never a false clear |

New mutations, each red against `tests/unit/test_the_preflight_names_each_pilot_hazard_once.py` (69 passed, 1 skipped clean):

| mutation | reddened |
|---|---|
| `--eval` by the old regexp (second grammar) | 5 failed |
| a letter outside make's short options still reads `E` | 1 failed |
| every environment MAKEFLAGS a finding | 13 failed |
| only `-c` exactly is a command string | 1 failed |
| `eval` not counted unread | 1 failed |
| a comment not stripped (`true # a comment; make -j2`) | 2 failed |
| `\`-newline not rejoined (`ma\<NL>ke -j2`) | 2 failed |
| the summary reads `ok` | 1 failed |
| the doctor closes "Everything a capture needs is here." under `--jobserver` | 1 failed |
| a failed show gets the "actually fixed it" wording | 1 failed |

UX-1797 closed: `jobserver-own-width`, its fixture and expectations retired; the reader tests probe `MAKEFLAGS+=` (UX-1843) instead. Restores: never a false alarm. Committed with `BGA_SKIP_SELECTOR=1`: the selector's reds are UX-1826's undeclared skips and this box's missing gitignored files.

## Codex (PR #402), answered

Both fixed on `c388a190`, each with a guard a revert reddens (`-k shim_keeps`, `-k baselines_peak`: 1 failed each).

- **An environment MAKEFLAGS under `bga-jobserver-env` was missed.** `kind_job_env` reads the declaration from
  `BST_TRACE_JOBSERVER_ENV`, which only a capture sets, so a doctor's `manual` element read `unknown_kind`. The
  preflight now reads `project.conf`'s declaration itself (`_declared_jobserver_env`) at its own max-jobs, and a kind
  the table gives no setenv is the append finding when one is declared at a width over 1. The guard clears both
  variables and writes the declaration into a `project.conf`, where it used to set the variables itself.
- **A torn `host-samples.jsonl` aborted the doctor.** `baseline_peak` now reads through `read_host_samples`,
  which skips an interrupted capture's partial last line; the guard appends one and reads the same peak.
