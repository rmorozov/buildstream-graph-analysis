# UX-1930: a pilot has no preflight for the project it will build, only for the pool it is in

**Priority:** High | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the jobserver readiness overview of 2026-12-06 (`/mnt/project-files/backlog-overview-2026-12-06/backlog-overview-jobserver-readiness.md`, pilot step 3) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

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
Route:     `bga doctor PROJECT --jobserver`: the doctor that already loads the project gains the flag; checks live in
           tools/jobserver_preflight.py. It reads `bst show --deps all --format` (expanded commands, environment,
           build-deps, max-jobs: conditionals, includes, junctions, %{} resolved, no build), the staged sandbox via
           `read_artifact_contents` when cached (makes counted; a make's version reads "unread"), and the host
           (`usable_cpus()`, `read_build_memory()`, fd need against the hard RLIMIT_NOFILE). Each finding is a doctor
           check {id: jobserver-*, status, summary, remedy: the workaround flag, detail: [row, element, line]}:
             make by absolute path      UX-1856  --jobserver-auth-override fd:<el> | --jobserver-auth fd   FAIL if unstaged
             more than one make staged  UX-1856  --jobserver-auth-override fd:<el>
             MAKEFLAGS= set or emptied  UX-1844 1848 1710  off:<el>
             GNUMAKEFLAGS               UX-1710 1845       off:<el>
             --eval / -E                UX-1846            off:<el>
             -j1 beside MAKEFLAGS+=     UX-1849            off:<el>
             MAKEFLAGS+= alone          UX-1843            off:<el>
             a recipe's own make -jN    UX-1797            --jobserver-subpool ceiling
             a width past 999999        UX-1850            off:<el>                                  FAIL (make hangs)
             usable CPUs < max-jobs     UX-1662            --jobserver-capacity N
             fd need > hard limit       UX-1464            ulimit -n
             free memory < 3x peak      UX-1520            (only with --baseline RUN; else SKIP)
           FAIL is rc 1, the rest WARN rc 0. Make grammar: pool_escapes.program_argv, jobs_word and width on
           shlex-split segments - one grammar, never a second. No alarm on plugin defaults: `make -j1 ... install` is
           width 1; an environment MAKEFLAGS whose only word is -jN is the plugin's own; cmake's `-- ${JOBS}` is no make argv.
Rejected:  `bga jobserver doctor --project` (one name, two questions); a new `bga jobserver preflight` (a CLI row and
           cli.py lines duplicating the doctor's project load); inside `bga capture run` (after the user committed,
           a bst show per capture, in the tracer); raw .bst text (misses conditionals, includes, %{}); `bst checkout`
           of the sandbox (writes a sysroot).
Files:     tools/jobserver_preflight.py (new); tools/bga_doctor.py; tools/jobserver/fdlimit.py (pure `fds_needed`,
           which fit_proxies_under_fd_limit calls); bga/cli.py (help string); docs/guides/jobserver.md;
           docs/guides/cli.md; docs/design/architecture.md (the bga doctor row);
           tests/unit/test_the_preflight_names_each_pilot_hazard_once.py; tests/fixtures/preflight/{hazards,clean}/;
           tests/quality_reference.json
Size:      280
Guard:     tests/unit/test_the_preflight_names_each_pilot_hazard_once.py: the hazards fixture (one manual element
           per hazard, the show reader injected) names each jobserver-* id once with its row and flag; the clean
           fixture is silent, rc 0 (a live bst show variant on make/autotools/cmake defaults, skipped without bst);
           host shortfalls named, enough silent; every detector's row is open in the README.
Mutation:  drop the GNUMAKEFLAGS detector (red); drop the lone -jN environment exemption (clean fixture alarms, red);
           close UX-1849's row (red).
Class:     product (R4, R5: replaces the pilot's manual preflight)
Invariant: none: reads text and the host, takes no token, starts no build
Proof:     none: fdlimit.py's change is a pure arithmetic extraction under its existing guard
Split:     one track. First question: on 2.8.1 does the capture's injected MAKEFLAGS replace an element
           environment's -j%{max-jobs}? It decides whether the environment exemption is safe.
Question:  none
```

## Required Fix

One command, run before the first capture, reads the project and the host and names each pilot hazard with
the row that owns it and the workaround (`--jobserver-auth fd`, `--jobserver-auth-override`, `--jobserver-capacity`),
or says the project is clear. It takes no token and starts no build.

## Out of Scope

Fixing the hazards it names; a project whose commands are generated at build time.

## Acceptance Test

A fixture project with one element per hazard: each named once with its row; a clean fixture: clear, rc 0.
Mutation: drop one detector (red).
