# UX-3064: a `pyproject` element's ninja or cargo is never offered the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3060 | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_python_builds_tools_join_the_pool.py`

## Motivation

`pyproject` (buildstream-plugins-community; 131 elements in freedesktop-sdk ab481ab and gnome-build-meta 1645d61) runs
`python -mbuild` and composes no `JOBS`, `MAXJOBS` or `MAKEFLAGS`, so `kind_job_env` answers `unknown_kind` and injects nothing.
Most of them compile nothing. About eight do: meson-python 0.22.1 runs `[ninja, *args]` with no `-j`, and setuptools-rust and
maturin run cargo. Each takes the host's width beside the pool:

```text
$ BuildStream 2.8.2, --jobserver 2, 4 cores: python3 -c 'subprocess.run(["ninja", "-C", "b"])', no JOBS composed
cc1 at once: 6
```

## Decomposition

surfaces: `kind_job_env`, the ninja probe's gate in `tools/native_trace/bwrap_shim.py`
inputs: a backend that runs ninja 1.13, an older ninja, cargo, a serial setuptools build; a sandbox make below 4.4
journey: turn the jobserver on for a runtime with python wheels
gap: a kind that spends a width and composes none

## Decision

`Route:` `pyproject` joins by kind, last in `kind_job_env`'s order, so a composed `JOBS`, `MAKEFLAGS` or `MAXJOBS` and a declared
`bga-jobserver-env` decide first, as today. What it is handed follows the sandbox's own ninja:

- a ninja that is a client, or one our wrapper holds tokens for: `MAKEFLAGS` with the auth (`ninja_client`, `ninja_wrapper`);
- a ninja with neither: nothing (`ninja_static`);
- no ninja: `CARGO_MAKEFLAGS` alone (`pyproject`). cargo reads it before `MAKEFLAGS`, and no make does, so a `make` that a
  `setup.py` starts with no `-j` stays serial.

A composed `CARGO_BUILD_JOBS=1` is a `notparallel` element's pin, and that wheel is handed nothing on any of the three: cargo reads no
width of its own once it has an auth.

Both variables go through `compiler_safe_auth`: Python's `subprocess` closes the pair's fds, so the auth is always a `fifo:`, and
nothing where the sandbox make is below 4.4, since a crate's build script hands `CARGO_MAKEFLAGS` on to make.
freedesktop-sdk sets `build-root: /buildstream-build`, which hides every element's name and so its kind: there the kind is read off the
sandbox's own command, the plugin's `-mbuild` and `-minstaller` with no `make` beside them, as `runs_bazel` reads bazel.
A probe's answer is cached under the element's whole build root, not at all where that names no element, and not when the probe timed out.
make's own file under a shared root stays for the other kinds (`UX-3360`). One `ninja_probe.json` per capture
would let a wheel with no ninja answer for every meson element after it.
`Rejected:` `MAKEFLAGS` for every wheel: a makefile never run in parallel would be. A width the project declares: `bga-jobserver-env`
does that already, and nobody declares it.
`Files:` `tools/jobserver/shim_policy.py`, `tools/native_trace/bwrap_shim.py`, `tools/jobserver_preflight.py`, `bga/disclosure.py`,
`tests/unit/test_a_python_builds_tools_join_the_pool.py`, `docs/guides/jobserver.md`, `docs/design/continuous-build-improvement.md`
`Guard:` `tests/unit/test_a_python_builds_tools_join_the_pool.py`: the shim over a stand-in bwrap, python starting a real ninja or cargo;
the argv per input class
`Mutation:` drop the kind's row; read the kind by name alone; hand `MAKEFLAGS` with no ninja; share one probe file
`Class:` product
`Invariant:` tokens taken are tokens returned, a killed cargo's by the pool's audit; a tool below the wheel's python runs within the pool or exactly as it does without one;
no make is handed an auth it cannot read, nor made parallel by one where the sandbox has no ninja; one element's probe never answers for another
`Proof:` `python -m build` of real packages in a real bwrap, pool of 1 beside the implicit slot, 4 cores: meson-python with ninja 1.13 and 1.11,
maturin and setuptools-rust each read a peak of 2 with every token home, against 6, 6, 4 and 4 on the base.

## Attacks

- High: `CARGO_BUILD_JOBS=1` kept and an auth given: 4 rustc at once on a pool of 3. Fixed: 1 keeps the auth out. `UX-3362` has the `cargo` kind.
- High: a probe that timed out was cached as "no ninja". Fixed: asked again.
- High: a `fifo:` auth passed `compiler_safe_auth` unread, so a crate's old make would get it. Fixed: the kind is one whose make is probed.
- Medium: one cache file for `x/y.bst` and `x_y.bst`, and for a shared root. Fixed for ninja; make's is `UX-3360`.
- Medium: a wheel's cargo, first in the capture, would record "no relay" as the whole capture's gate state. Fixed.
- Medium: near misses of `-mbuild`, and three callers that must agree on the kind. Fixed: read once, only where the map has no answer.
- Medium: TERM to cargo leaves 2 of 3 tokens. Accepted, as for the `cargo` kind: the audit restores them.
- Low: a composed `MAKEFLAGS: V=1` was overwritten. Fixed. A composed `CARGO_MAKEFLAGS` with no auth hides ours from cargo. Accepted.

The code pass, on the merged head:

- High: a wheel that composes `MAXJOBS` or `MAKEFLAGS=-jN` with no make, or make 4.3, went from the path to a pair its Python closes: maturin
  4 at once where the base had 2. Fixed: the whole promise is read for a wheel, and its auth is a path whatever policy names it.
- High: under a shared root, `python -m build --version; make` was taken for a wheel, and its serial make went parallel. Fixed: only the plugin's
  two commands as BuildStream 2.8.2 batches them, with no `make` beside them. One that has both and hides its make in a script is accepted.
- Medium, pre-existing: the same wheel under a host's fd style and make 4.3 stays at 4. Accepted, as for any wheel beside make 4.3; with no make it is now 2.
- Medium, second pass: `CARGO_BUILD_JOBS=1` beside `MAXJOBS=4` under a host's fd style went from 1 to 4. Fixed: the pin keeps the base's pair.
- Medium, second pass: an annotation under a shared root counts only if every element there has it. Pre-existing; the guide now says so.

## Required Fix

Decide whether `pyproject` joins by kind, with `MAKEFLAGS` alone, or by a width the project declares; the ninja probe runs for it
either way, since a ninja with neither client nor wrapper must be left as it is.

## Out of Scope

setuptools' own `build_ext --parallel`, which reads no pool.

## Acceptance Test

A `pyproject`-shaped sandbox whose python runs a real ninja 1.13 holds the pool's peak and returns every token; without the
kind's row it reads the host's width.

## Outcome (session, 2026-12-24)

**Premise:** held. bubblewrap 0.9.0, 4 cores, the plugin's own command, one token in the pool beside the sandbox's slot, `--jobserver-auth auto`:

```text
wheel_peak.py REPO BACKEND NINJA MAKE             at once, base   branch   policy          tokens home
meson-python 0.22.1   ninja 1.13   make 4.4.1     6 of 12         2        ninja_client    1 of 1
meson-python          ninja 1.11   make 4.4.1     6               2        ninja_wrapper   1 of 1
maturin 1.17.0        none         make 4.4.1     4 of 9          2        pyproject       1 of 1
setuptools-rust 1.14  none         make 4.4.1     4               2        pyproject       1 of 1
setup.py running make none         make 4.4.1     1 of 6          1        pyproject       1 of 1
meson-python          ninja 1.13   make 4.3       6               6        ninja_client    1 of 1
under /buildstream-build: meson-python, ninja 1.13   6            2        ninja_client    1 of 1
under /buildstream-build: maturin                    4            2        pyproject       1 of 1
maturin, CARGO_BUILD_JOBS=1                          1            1        unknown_kind    1 of 1
maturin, MAXJOBS=4 or MAKEFLAGS=-j4, make 4.3 or none 2            2        maxjobs_env, make
```

Script: [`wheel_peak.py`](../../audits/data/round-295-wheels/wheel_peak.py). The host's make is 4.3, so the style is `fd`: beside a
sandbox make 4.3 the auth is scrubbed, as for cmake and meson, and the wheel runs as it did without the pool. Under `fifo` that row reads 2. An uncached probe costs 4 ms here (ten `bwrap ... ninja --version` in 0.040 s).

### Mutations verified red and reverted (20)

| # | mutation | failed |
|---|---|---|
| M1 | drop the kind's row | 17 |
| M2 | read the kind by name alone | 2 |
| M3 | `MAKEFLAGS` with no ninja | 7 |
| M4 | one probe file for every element | 2 |
| M5 | keep an answer under a shared root | 2 |
| M6 | ignore `CARGO_BUILD_JOBS=1` | 2 |
| M7 | leave a wheel's cargo auth unnarrowed for an old make | 1 |
| M8 | book the gate's state from a cargo-only sandbox | 4 |
| M9 | keep a timed-out probe's answer | 1 |
| M10 | overwrite a composed `MAKEFLAGS` | 1 |
| M11 | hand a wheel the pair its composed width names | 5 |
| M12 | read only `JOBS` as a wheel's promise | 2 |
| M13 | take a wheel beside a `make` | 1 |
| M14 | take the plugin's build command without its installer | 1 |
| M15 | hand a wheel pinned at 1 the path under a host's fd style | 2 |
| M16 | keep a composed `-j4` beside the auth | 5 |
| M17 | read a make probe with no answer as "absent" in the narrowing | 1 |
| M18 | let a wheel read make's shared file | 1 |
| M19 | drop the wheel from the preflight's hazard | 1 |
| M20 | drop the policy from the report's words | 1 |

### Deviation from the Required Fix

None. Where the sandbox has a ninja, a make its `setup.py` starts joins the pool too; the guide says so and names the way out.
