# UX-3160: under our `jobserver_pool.py` a command starts with signals the real script resets

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2758`'s design, round 281, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** none — joined into UX-3767; the guard is that row's

## Motivation

Ninja's `misc/jobserver_pool.py` starts its command with Python's `subprocess.run`, which sets SIGPIPE and SIGXFSZ to their
default. Ours (`UX-3061`) execs the command from `sh`, so it keeps what the sandbox started with: SIGPIPE ignored, as
BuildStream leaves it (`UX-2758`). Started as `python3 jobserver_pool.py` ours execs `sh` from Python, which ignores both. So a
`yes | head -1` under GNOME's ninja ends `yes` by SIGPIPE without a capture and with exit 1 under the jobserver. Read from both
sources, not run.

## Decomposition

surfaces: `tools/jobserver/client/wrappers/jobserver_pool.py`
input classes: the script by its shebang, by `sh`, by `python3`; SIGPIPE ignored and at its default on entry
gap: a wrapper's command is started unlike the real tool's

## Required Fix

The command under `tools/jobserver/client/wrappers/jobserver_pool.py` starts with both signals at their default, as under the
real script. A shell cannot reset a signal it was started ignoring, so `sh` alone is not enough.

## Out of Scope

The other wrappers: their tools do not reset signals.

## Acceptance Test

`SigIgn` of the command under our script equals the one under the real script, for each input class, in this container.

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-3767`](UX-3767-a-command-run-through-our-client-starts-ends-or-is-recorded-otherwise-than-without-it.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.
