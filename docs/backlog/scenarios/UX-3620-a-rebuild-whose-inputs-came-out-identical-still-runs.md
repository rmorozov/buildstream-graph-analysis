# UX-3620: a rebuild whose inputs came out identical still runs

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 311's design, 2026-12-25 ([early-cutoff.md](../../design/early-cutoff.md)); Ruslan chose this route on 2026-12-25 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_rebuild_with_identical_inputs_is_answered.py

## Motivation

27 to 32 points of a year's rebuilds on freedesktop-sdk repeat work on identical inputs, and BuildStream's local sandbox never asks whether it has run a command
before. A prototype `buildbox-run` on `PATH` that asks an action cache first, on GitHub's 4-vCPU runner:

```text
             full build   the update   answered   predicted by `bga cutoff`
meson 1.13.1     1162 s        342 s         42                          42
expat 2.11       1612 s       1168 s         33                          33
```

## Decomposition

surfaces: a new tool behind a boundary of its own, as the jobserver is; `docs/guides/`; the wheel's packaged tools
inputs: a hit; a miss; an evicted output; a failed command; a bind mount; an interactive shell; a dead, slow or read-only server; SIGTERM and SIGINT mid-command; two builds asking for one action at once; `--bst-patch`; BuildStream 2.8.0 to 2.8.2
gap: [`early_cutoff_run.py`](../../design/graph-narrowing/early_cutoff_run.py) is a prototype: its signal, server and packaging cases are unread
track: judgement, a systems lane: designed and attacked before it is built

## Required Fix

Off by default, one switch puts the wrapper in
front of a build. It reads and never stores unless told to, and a shared server enforces who writes. One stored entry can be removed. A command with network, a
bind mount or the cache's socket is passed through. A lookup that fails or outlasts a bound runs the command. A build that must not reuse, such as a reproducibility check, can switch it off and is told how.

## Decision

```text
Route:     `bga reuse [--store] [--rerun ELEMENT|all] [--epoch NAME] [--wait S] -- CMD` puts a `buildbox-run` first on PATH for CMD and what it starts, so
           CMD is `bst build` or `bga snapshot -- bst build` alike, and no other command gains a flag. An `sh` line starts `runner.py` under the interpreter
           of the process that called it, which is the running bst's, wherever that is installed; with no BuildStream there, the stock runner runs. The stock
           runner is what bst would have found: the next `buildbox-run` on PATH that is not one of ours, or the one in bst's wheel.
           Read only is the default. Then a miss is an `exec` of the stock runner, so nothing of ours stays in the process tree. `--store` stays its parent,
           forwards TERM and INT, takes it along when killed, and records a result only for exit code 0.
Key:       the Action as bst wrote it with its `salt` set to `bga-reuse/1 EPOCH`, and `traced` added where a bga capture put its hook in the sandbox. No other
           client of the cache asks for that name, so nothing stored here can answer BuildStream's remote execution or recc, nor a traced build a plain one.
Asks:      only for a call whose stdout and stderr are one element's build log. `bst shell`, a checkout's integration commands and casd's nested runs are not.
Answer:    a stored result with exit code 0, no output files, and exactly the output directories the Command names, each with a root digest. Through a server
           the outputs are fetched whole and then casd's own store is asked again, since casd remembers a fetch and not what was deleted after it.
Passes:    straight to the stock runner, unasked and unstored: a bind mount, `network`, `remoteApisSocketPath`, `do_not_cache`, an unreadable Action.
Stores:    through a server each output directory is stored as a Tree too, which bst does not ask for and bazel-remote requires. gRPC's fork handler is
           off in the wrapper, since it aborts a started runner now and then; the runner gets the caller's environment.
Bound:     the lookup waits `--wait` seconds (10), a fetch 300. Any fault but "not there" starts a pause: for 60 s this build asks nothing, stores nothing and
           runs the stock runner without its `--instance`, so it does not wait for that server either. NOT_FOUND and UNKNOWN (a blob gone) are misses.
           A store that is refused is said and pauses nothing; one that finds the server down does.
Removal:   `--rerun ELEMENT --store` runs the element's commands and stores the new result over the old; a run that fails there stores an exit code 1, which
           is no answer. That reaches this machine, the server, and machines that never took the old one. `--epoch` changes the name for all.
Says:      one line per command in the element's build log (`bga-reuse: answered`, `ran`), one JSON line in the run's own record, and at the end how many of
           the commands were answered, on stderr, or that none reached the lookup. The exit code is CMD's.
Files:     tools/reuse/__init__.py, tools/reuse/cli.py, tools/reuse/runner.py, bga/tools_dispatch.py, bga/needs.py, pyproject.toml, docs/guides/reuse.md,
           tests/unit/test_a_rebuild_with_identical_inputs_is_answered.py
Mutation:  the input tree left out of the key; a non-zero result answered; a result with a directory missing answered; a bind mount asked for; the traced
           salt dropped; the store on by default; the second look at casd's own store dropped
Class:     product
Invariant: what bst receives is a result of this exact action, run under the same tracing, that exited 0 with every output present, or the stock runner's
           own. A fault the lookup meets costs time and never a build; a server that dies under the stock runner fails the build as it does without bga
Proof:     casd keeps one result per action digest, written only by a wrapper that waited for its runner; the digest covers the input tree, command,
           environment, platform and salt
```

Not covered: an output evicted by a second bst between the answer and its use, as for BuildStream's own artifacts; a result held locally before a server
was configured, which `--rerun all --store` sends.

## Attacks

The breaker's design pass, on BuildStream 2.8.2 and its own buildbox (`m`: measured there):

- High · failed-write - the shared server is killed or hangs mid-build (m: stock bst fails too, exit 255)
- High · ordering - machine B took a bad entry, then machine A replaces it; `--epoch` is what reaches B (m)
- High · unrun-mode - a result stored under `bga snapshot` never answers a plain build (m: `LD_PRELOAD` and eight `BST_TRACE_*` names are in no key)
- High · identity - a result with exit 0 and no output directory, or fewer than the Command names (m: bst exits 0 and the output is missing)
- High · ordering - a second casd on the cache evicts an output fetched earlier (m: `FetchTree` still says it is there)
- High · unrun-mode - casd runs a nested action through the wrapper; it passes (m)
- Medium · capacity - the server refuses connections; the pause starts after the first command (m: 9.3 s to `UNAVAILABLE`)
- Medium · failed-write - an output's directory blob is gone: `UNKNOWN`, a miss, and `--store` replaces it (m)
- Medium · unrun-mode - integration commands of `bst shell` and `bst artifact checkout` print to the terminal (m)
- Medium · signal - KILL to the storing wrapper: nothing survives (m: 4 processes did); TERM while storing to a hung server: gone at once
- Medium · identity - bst from a distribution (`python3 -s`), from another venv, or CMD a `make` that calls it (m: pip's resolver refuses the first)
- Medium · ordering - `bga reuse` inside `bga reuse`: the inner one's options hold, and neither runs the other
- Medium · failed-write - a run while paused is not stored, since its outputs never reached the server (m)
- Medium · unrun-mode - scratch on a noexec mount is said before the build (m: PATH skips it silently)
- Medium · failed-write - the record's disk is full, or grpc does not import: the stock runner still runs
- High · signal - gRPC's fork handler aborts the runner under `--store`: exit -6 (built code, m: 7 of 10 builds of 24 commands)
- High · unrun-mode - bazel-remote refuses every result: `nil tree digest pointer`, and each refusal paused the cache (built code, m)
- Medium · identity - agents with another `--max-jobs` share nothing where the command names it (built code, m): the guide says so
- Medium · signal - the runner is killed with KILL: a traceback and exit 1 (built code, m)
- Low · identity - `x/y.bst` and `x-y.bst` share a log directory: `--rerun` of either reruns both
- Low · signal - INT in the lookup leaves no traceback in the log (m); a machine asleep in the lookup pauses it (m)
- Low · identity - an interpreter path with a space, or past the kernel's `#!` limit
- Low · capacity - a zero-length object after a crash passes for present (m); BuildStream's own artifacts share this

The second pass, on what answered the first (all m):

- High · signal - `nohup bga reuse -- bst build`: the hangup ended the build, exit 129. A signal that the caller ignores now stays ignored
- Low · signal - without `--store` the sandbox ignored SIGXFSZ, which it does not in a plain build
- Low · failed-write - a hit from a server leaves casd's own copy on this machine, without `--store`: the guide says so
- Low · identity - `--rerun '*.bst'` ran every element and said that none ran: a pattern is refused
- Low · failed-write - with stderr closed the summary went to the build's stdout; with stderr on a full disk a successful build exited 120 (CI's find: this
  container's `PYTHONUNBUFFERED` hid it)
- Medium · failed-write - a rerun whose runner exits nonzero left the bad entry in the store (Codex): it is replaced there too

The pass on the finished code, on real BuildStream 2.8.2 (all m):

- High · identity - every capture shared one key: an output made under `--wrapper-dir` or `--jobserver` answered a build without them, or with a changed
  wrapper. Under these nothing is looked up or stored now
- Medium · identity - an output packed under umask 077 answered a build under 022: the umask is in the key
- Medium · identity - a `buildbox-run` that adds a folder of the host answered the stock one: the runner's own bytes are in the key
- Medium · ordering - `--rerun --store` kept the bad entry while the lookups were paused, and said nothing: it stores all the same, a failure takes the
  entry's place where that is refused, and where that fails too it is said
- Low · ordering - a machine that may only read replaces only its own copy: the guide says so
- Low · identity - `--epoch "1 traced"` was a capture's key: the parts are kept apart
- Low · failed-write - a file in casd's store with wrong content of the right size is handed on (m); BuildStream's own artifacts share this
- Medium · identity - captures with another `--trace-spine`, `--trace-opens` or `--no-inject` shared a key, which an output that looks at its own tracer
  shows (the pass on these fixes): the three are in the key
- Low · ordering - a runner replaced while a lookup waits stores under the old one's key (the same pass): left, it takes a BuildStream upgraded under a build
- Low · capacity - a rerun with a dead server waits for it, 22.6 s for a command of 4 s (the same pass): left, `--wait` bounds it
- Held: TERM, INT and KILL at any point, blobs deleted or altered on the server, two builders storing at once, and modes, links and empty folders

## Out of Scope

Patching BuildStream. Running a cache server. Naming answered elements in a capture: `UX-3621`, which ships with this one.

## Acceptance Test

On the toy project of `docs/audits/data/round-311-cutoff/mechanisms.sh` a tool change with the same output runs one command of three, and a header change reaches the top
element. With no server answering the build succeeds; a server that dies under the
stock runner fails it as it does without bga. On freedesktop-sdk's expat update every output equals, byte for byte, that of
the same update built without the wrapper. A mutation that leaves the input tree out of the lookup's key reddens it.

## Outcome

**The gap and the close.** `bga reuse --store` in front of three builds each of two freedesktop-sdk updates, on GitHub's 4-vCPU runner, list A and the refs of
[round 303](../../audits/round-303.md#the-inputs-to-run-it-again) ([meson](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51749838378), [expat](https://github.com/rmorozov/buildstream-graph-analysis/actions/runs/51749908347), at `6e67d3212`):

```text
                 before the update     built again          the update
meson            1018 s   0 of 64      40 s   64 of 64      338 s   45 of 64 commands answered
expat            1310 s   0 of 69      48 s   69 of 69      959 s   36 of 69
```

`bga cutoff` puts 60 of 63 and 67 of 69 outputs identical, as in round 303. Against round 303's builds without the wrapper, 210 of 211 `artifact_outputs`
are equal in each of the six builds, files and public data; the last, the bootstrap's binary seed, was not in this runner's cache to read (`ref_absent`, the
same key, not built here).

```text
$ python3 -m pytest -q tests/unit/test_a_rebuild_with_identical_inputs_is_answered.py
74 passed        (two of them build the toy project with BuildStream 2.8.2)
```

**Mutations**: 52, each red. Among them:

| mutation | red |
|---|---|
| the input tree left out of the key | yes |
| a failed command, a missing directory or an output that is gone is answered | yes, each |
| a bind mount, network or the cache's socket is asked for | yes, each |
| `--store` on by default; the traced build's salt dropped | yes, each |
| no pause after a fault; a refused store pauses | yes, each |
| TERM not forwarded; the runner outlives a killed wrapper; gRPC's fork handler on | yes, each |
| umask, the runner or the capture left out of the key; asked under a job server or a wrapper folder | yes, each |
| a rerun not stored while paused; the old entry left and not said | yes, each |
| an ignored HUP taken; a pattern read as `all`; the summary on the build's stdout | yes, each |

**Deviation from the Required Fix:** none. Read by hand and not guarded: a directory listing above 3 MiB sent to a shared server by ByteStream (36,013 files,
stored on bazel-remote and answered on a second cache). The runs above predate the last fixes, which touch signals, `--rerun` patterns and the summary.
