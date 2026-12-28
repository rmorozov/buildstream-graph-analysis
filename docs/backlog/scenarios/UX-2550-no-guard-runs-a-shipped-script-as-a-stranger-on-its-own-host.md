# UX-2550: no guard runs a shipped script as a stranger on their own host

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-2500 | **Found by:** the robustness read of 2026-12-22, after Ruslan's `tools/owner_reading.py` run met three host assumptions in one evening | **Serves:** R4, R5 | **Topic:** guards | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_shipped_program_keeps_to_its_own_directory.py`, `tests/unit/test_an_experiment_never_wipes_the_callers_cache.py`

## Motivation

`UX-2500` fixed three instances: a cold arm's `rm -rf` on the caller's BuildStream cache, a `/nix` demanded on x86_64, a
helper built in and run from `/tmp`. Its guard names those scripts and those paths. Nothing runs the rest of what bga
ships on a person's host, so the next script that assumes a throwaway runner is found the same way.

## Decomposition

surfaces: `tests/host_watch.py` (new), `tests/installed_command_sweep.py`'s invocations, every tracked `*.sh` and `__main__` module under `examples/` and `tools/`
input classes: a write, a delete, a rename out, an exec from the temp dir, a leftover there, a host path looked at and not declared; through a relative path, a child, a symlink
guards: each shipped program under strace with a scratch `HOME`; a new one with no entry fails
gap: `UX-2500`'s three defects put back, each red

## Required Fix

Every program bga ships either runs in the guard or carries the reason it cannot, and a run fails on any write or delete
outside its own directory, any exec from the temp dir, and any host path it did not declare.

## Out of Scope

What BuildStream itself writes: `bst` is a stand-in that writes the cache it is handed. `tools/dev_*.py`, which edit this
repository by design and are run by its developers alone.

## Acceptance Test

`UX-2500`'s three defects restored one at a time, each red here and naming the path; then a new script with no entry, red.

## Decision

The session's, 2026-12-22, on main 64df99f03 (round 242, lane U).

- The instrument is `strace`, not a directory diff: it reads the attempt, so `rm -rf X || true` on an empty home is a
  fault. A diff of the home is a second reading, for what the trace's parse misses.
- noexec is read as an exec, or an executable map, of a file under `/tmp`. A real noexec mount is `UX-2551`'s guard.
- `bga` commands come from `tests/installed_command_sweep.py`, arms modes from the script's own usage line: a new one
  is run without an entry. The list of what ships is `UX-2500`'s census file, which every selection already runs.
- A read of the caller's home, and of any host's own `/etc` or `/usr`, is not a fault: a program may read what is theirs.
- What cannot run in a test (the network, a CI token) sits in `UNRUN` with its reason.

Declined: a container or an overlay per program (hides the attempt, names no process); `ptrace` of our own.

## Outcome (round 242, 2026-12-22)

**Premise:** held. The guard's first runs found two defects no row had: `bga jobserver doctor`'s traceback on a noexec
temp dir (`UX-2551`) and `tests/subpool_measure.py tokens` leaving a directory in `/tmp`, a leg of the owner's reading.

### After

123 cells, 181.03 s alone at `-n 0`, 72 s at `-n 3` on 4 cores beside two more files; `large`. Needs `strace`, which CI's `test` jobs install.

`stage_cpp_toolchain.sh` is in `UNRUN` (it fetches 617 MB); run once by hand under the watch: 562,965 events, 85 s, every
write in the clone or `~/.cache/bga/nix-store`, its documented store.

Real BuildStream 2.8.2, `/tmp` noexec, a home holding a BuildStream cache and data of its own with one file each:
`owner_reading --only tokencost` wrote only under `~/.cache/bga`, `graviton_arms.sh pairs` nothing in the home at all,
and both files were still there. `bga doctor PROJECT` loads the project through the caller's own cache, by design.

### Mutations

| mutation | red |
|---|---|
| `UX-2500`'s wipe in `own_cache.sh`, read through `graviton_arms.sh` / `arms.sh` | committed cells |
| the same with `XDG_*` unset; the helper built in `/tmp`; `/nix` asked on x86_64 | committed cells |
| a new script in no table | committed cell |
| the watch: an exec from the temp dir unread / looks unread | 3 / 2 |
| symlinked parents, rename sources, refused calls, executable maps, leftovers: each unread | 1 each |
| a fork's cwd / `chdir` / `chmod` / the second reading: green at first, cells added, then | 1 / 2 / 1 / 1 |

**Review** (two verifiers, before the push) found the guard short of its claim; each is fixed and has a cell:

- `memcap` and `twomemgiants` never ran: the modes came from a usage line that omits them. They come from the script's
  own tests and labels now, and `sudo` is a stand-in whose arguments are checked.
- Seven programs stopped at a usage error or a traceback, so nothing they do was read; each has an input now, and a
  traceback or an undeclared exit is red. The pilot's captured build and its report run too.
- The watch missed a `..` after a symlink, a link since removed, an exec through a link, `fchmod`, `bind` and
  `/dev/shm`, and called a sandbox's grandchildren (`--unshare-pid`) the host's.
- An executable with no extension was in no table.

| mutation after review | red |
|---|---|
| nine in the watch, one per reading above and `fchdir` | 1 each, `/dev/shm` 2 |
| a write planted in `memcap`'s `sudo`, in `twomemgiants`, in the pilot's capture | 1 each |
| `subpool_measure tokens` leaves its directory again | 1 |

**CI** (`new-tests`, 88 cells red in run 1 of 30): a Python under `/opt/hostedtoolcache` looks for `python311.zip` in each
parent up to `/opt/lib`, and that host's `openssl.cnf` includes a directory under `/var/lib`. The watch now lets by, path for
path, what a bare start of the same interpreter asks; `bga doctor` declares `systemctl`'s `/run/systemd/system`. With this
Python copied under `/opt`: 3 of 3 cells red before, 160 passed after. Mutations: the start unread / OpenSSL unread / whole
directories let by, 1 each.

**Codex** (P2): a look through the program's own symlink was judged by the link's path, so `<own>/nix/store` said nothing.
A look or run under its own directory or the temp dir is now judged where it lands; a system path's links stay the host's.
Eight cells. Mutations: the path read / temp dir left out / system links followed / links themselves followed / a removed,
moved or replaced link still followed, 1 or more red each. Green too from a Python under `/opt`, also through a symlink.

**Codex** (P2): a thread's `chdir` (`CLONE_FS`) left its parent's directory unread, so a later relative delete passed. It is
shared now, a fork's is a copy. Two cells; mutations: never shared / always shared, 1 red each. So did a link below a
renamed directory, still looked up by its old path: it moves too. One cell; mutation: only the renamed path moves, 1 red.

**Not read:** 14 of the 37 programs that build nothing are given a fixture that ends them at their no-data verdict, so a
write after it is unseen (the guard audit; `UX-2553`); `bga-pilot.sh setup` (`pip install` from GitHub) and `calibrate_width.py` past its stand-in build.

**Deviation:** the arms scripts' `for i in 1 2 3` runs once in the guard's copy; a repeat starts nothing the first did not.
