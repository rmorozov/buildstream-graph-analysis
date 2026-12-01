# UX-1466: `tools/jobserver/pool.py` imports a name from the bwrap shim, so the package cannot be lifted out alone

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** UX-901 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** the jobserver as a standalone package | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_jobserver_package_stands_alone.py`

## Motivation

The jobserver is an instrument subtool behind a named boundary and is
meant to be promotable to its own package. Its one foreign import:

```text
$ grep -n "native_trace" tools/jobserver/*.py
tools/jobserver/pool.py:22:from ..native_trace.bwrap_shim import JOBSERVER_PINNED
```

`UX-901`'s guard allowed exactly that name, so nothing flagged it.

## Decomposition

Input classes: stdlib, `from . import`, `from .. import`, `from tools.x
import`, `import bga`. Every `tools/jobserver/*.py` module.

## Required Fix

`tools/jobserver/decisions.py` holds `JOBSERVER_PINNED`; `pool.py`
imports it from there (the import line only). `bwrap_shim.py` keeps its
own literal: `write_bwrap_shim` copies that file into the sandbox as a
standalone script, where `tools.jobserver` is not importable. A test
holds the two spellings equal.

## Out of Scope

The other two decision names (`joined`, `capped_pending`), which the
package does not read.

## Acceptance Test

An AST scan of `tools/jobserver/*.py` finds no import outside the
stdlib and the package; the scan is shown to find a foreign import; the
shim's literal equals the package's.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — one foreign import, `pool.py:22`.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_the_jobserver_package_stands_alone.py   # on 980a560d
2 failed, 1 passed
```

The scan named `pool.py:22 ..native_trace.bwrap_shim`.

### After

```text
$ python3 -m pytest -q tests/unit/test_the_jobserver_package_stands_alone.py tests/unit/test_only_the_tracer_reaches_the_jobserver.py tests/unit/test_a_maxjobs_promise_joins_the_pool.py
14 passed
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| A1 | `pool.py` re-imports from `..native_trace.bwrap_shim` | 2 (the scan; the older shim-name allowance, now empty) |
| A2 | `decisions.JOBSERVER_PINNED = "pinned_"` | 1 (the spelling parity) |
| A3 | the scan's own-package test is `startswith("tools.jobserver")`, no dot (`tools.jobserver_arms` passes) | 1 (the scan finds a foreign import) |

### Deviation from the Required Fix

The brief had `bwrap_shim` import the constant from the package. The
shim ships as a standalone copy (`write_bwrap_shim`), so it keeps its
literal and a test holds the two equal. `UX-901`'s
`SHIM_ALLOWED_NAMES` is now empty.
