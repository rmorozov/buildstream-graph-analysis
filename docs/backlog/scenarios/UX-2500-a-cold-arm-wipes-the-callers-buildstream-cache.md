# UX-2500: a cold arm wipes the caller's BuildStream cache, and the owner's reading asks for `/nix` and runs from `/tmp`

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's `tools/owner_reading.py` run on Ubuntu 26.04, 2026-12-22: `rm: cannot remove '/workspace/.cache/buildstream': Device or resource busy` | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_an_experiment_never_wipes_the_callers_cache.py`

## Motivation

`graviton_arms.sh` and `examples/20-forced-width/arms.sh` ran `rm -rf ~/.cache/buildstream ~/.local/share/buildstream`
before every build. That was written for disposable runners; `tools/owner_reading.py` runs the same scripts on a
person's own host. Where the cache is a mount point `rm` empties it and only then fails; elsewhere it deletes it
silently. `calibrate_width.py` built in the caller's cache under a 3G quota, which lets BuildStream evict the rest.

The same run met two more demands on the host: a writable `/nix`, which only ARM uses (`tools/nix_buildbox.py`;
x86_64's BuildStream wheel bundles buildbox), and a token helper compiled into and run from `/tmp`, which a `noexec`
mount refuses with `PermissionError: '/tmp/bga-token-fa18483b840b6622/bga-token'`.

## Decomposition

surfaces: `examples/own_cache.sh` (new), both arms scripts, `calibrate_width.py`, `tools/owner_reading.py`, the guides
input classes: the caller's cache at the default path, at an `XDG_*` path; a build that passes, one that fails; each mode
guards: the caller's files survive; bst is handed only the script's own cache; that cache is gone at exit

## Required Fix

Every script that builds cold owns its cache and data under `$OUT`, wipes only that, and removes it at exit. The owner's
reading asks for `/nix` on ARM alone and gives its children a `TMPDIR` inside the clone unless the caller set one.

## Out of Scope

The `rm -rf ~/.cache/buildstream` steps in `.github/workflows/ci.yml`: a hosted runner's cache is the job's own.

## Acceptance Test

In this container, with a tmpfs mounted on `~/.cache/buildstream` and `/tmp` mounted `noexec`: the owner's reading, one
arm of `graviton_arms.sh`, `calibrate_width.py` and `arms.sh` all build with real BuildStream, and the caller's files
are still there after each.

## Outcome (round 240, 2026-12-22)

**Premise:** held. main's `rm` line is the one Ruslan's log shows; the token helper's path is the same source hash.

### The gap, measured

```text
main 400aa292e, /tmp mounted noexec:
$ python3 tests/subpool_measure.py tokens
PermissionError: [Errno 13] Permission denied: '/tmp/bga-token-fa18483b840b6622/bga-token'
```

The old `rm` line under the new guard, both scripts: 3 and 5 cells red, the caller's files gone.

### After

Real BuildStream 2.8.2 as root in a mount namespace: `/tmp` a noexec tmpfs, a tmpfs on `~/.cache/buildstream` holding
one file, one more in `~/.local/share/buildstream`; `TMPDIR` and `XDG_*` unset.

```text
owner_reading.py --only tokencost   tokencost ok (bare 1855-1916 us, client 3315-3485 us)
graviton_arms.sh diag               wall 61.81s, giant-peak 4, joined 6/6
calibrate_width.py . 1 4            width 1 71.59s, width 4 38.70s, knee 4 (1800 lines)
20-forced-width/arms.sh REPEATS=1   off-1 and on-1 captured
after each: the caller's two files unchanged, nothing added beside them, no bga-own-cache left
```

Ruslan's same run then met the `overhead` leg's `FileNotFoundError: '.bga/runs/20261222T091854Z/plane2.json'`: the path
was relative to the project and `shares` opens it from the repository root. The build line was still written, without
its jobserver and binary columns. Fixed; the leg's capture arm on a real build (1800 lines) now ends
`giant-peak 4 jobserver - bin cc1:31s,sh:18s,as:4s`. Removing the fix reds the new cell with Ruslan's traceback.

| mutation | cells red of 22 |
|---|---|
| `graviton_arms.sh` / `arms.sh` back to `rm -rf ~/.cache/...` | 3 / 5 |
| `own_cache.sh` exports no `XDG_*` | 12 |
| no wipe at exit, `graviton_arms.sh` / `arms.sh` | 4 / 8 |
| `calibrate_width.py`: toolchain / giant in the caller's cache, own cache kept | 4 / 2 / 4 |
| `/nix` asked everywhere; a leg on the global `/tmp`; a caller's `TMPDIR` overridden | 1 / 1 / 1 |
| the doctor in the caller's cache | 2 |

**Deviation:** `build_helper()` still builds in the temp dir; `tools/owner_reading.py` moves the temp dir instead, so a
hand-run `tests/subpool_measure.py` on a noexec `/tmp` still needs `TMPDIR`. A cache already emptied is not recoverable.
