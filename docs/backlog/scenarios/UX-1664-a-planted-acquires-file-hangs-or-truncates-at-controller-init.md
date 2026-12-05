# UX-1664: a planted acquires file hangs or truncates at controller init

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward's deep breaker on e685ac37 (`plant.py`, `plant_ledger.py`, /mnt/project-files/steward-breaker-2026-12-04/brkc3/) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_planted_ledger_file_is_refused_at_init.py`

## Motivation

`PoolController.__init__` (`tools/jobserver/controller.py`) opens `ledger + ".acquires"` with `open(..., "w")`, not the
`regular_file` opener. `plant.py`: a FIFO there blocks init (still blocked at 3 s); a symlink there truncates its target.
The ledger path itself has the same flaw on main 02686548f (`plant_ledger.py`), so `UX-1643` added a second instance.

## Decomposition

surfaces: `PoolController.__init__` in `tools/jobserver/controller.py`
guards: a FIFO, a symlink, a directory at the ledger or `.acquires` path
gap: two opens bypass `regular_file`
track: judgement — fail the init or run without the count

## Required Fix

The ledger and its `.acquires` file open through `regular_file` (no follow, non-blocking, must be a regular file).

## Out of Scope

Other files beside the ledger.

## Acceptance Test

`plant.py` and `plant_ledger.py` with fifo and link: init fails fast or refuses, the symlink target is untouched.
Mutation: revert either opener (red).

## Outcome (round 196, 2026-12-05) — 🟢 Done

**Premise:** held — `open(..., "w")` at init followed a symlink and blocked on a FIFO, for the ledger and its count.

### The gap, measured

```text
$ python3 brkc3/plant.py . /tmp/claude-0/pl fifo   # f84fae06
fifo init HUNG >3s victim: precious
$ python3 brkc3/plant.py . /tmp/claude-0/pl link
link init returned victim: <truncated>
```

A FIFO at `<ledger>.acquires` blocks init; a symlink there truncates its target.

### After

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_a_planted_ledger_file_is_refused_at_init.py
4 passed in 0.23s
```

Both opens go through `regular_file`: a FIFO or a symlink at either path raises `OSError` at once, the target intact.

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | both opens back to plain `open(..., "w")` | 4 of 4 (fifo and link, ledger and count) |

### Deviation from the Required Fix

None. Codex raised the same finding on #384 (`controller.py:234`).
