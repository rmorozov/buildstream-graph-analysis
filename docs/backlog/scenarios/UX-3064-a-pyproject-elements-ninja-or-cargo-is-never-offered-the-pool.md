# UX-3064: a `pyproject` element's ninja or cargo is never offered the pool

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** UX-3060 | **Found by:** the build-system review, round 275, 2026-12-23 | **Serves:** R1, R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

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

## Required Fix

Decide whether `pyproject` joins by kind, with `MAKEFLAGS` alone, or by a width the project declares; the ninja probe runs for it
either way, since a ninja with neither client nor wrapper must be left as it is.

## Out of Scope

setuptools' own `build_ext --parallel`, which reads no pool.

## Acceptance Test

A `pyproject`-shaped sandbox whose python runs a real ninja 1.13 holds the pool's peak and returns every token; without the
kind's row it reads the host's width.
