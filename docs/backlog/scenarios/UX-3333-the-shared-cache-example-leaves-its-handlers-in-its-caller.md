# UX-3333: the shared cache example leaves its signal handlers in its caller

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the steward, main's CI at `5baf534a9`, test (3.11) and test (3.12), jobs 159336291153 and 159336291228, 2026-12-24 | **Serves:** a session reading a red main | **Topic:** guards | **Area:** tests | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_shared_cache_example_keeps_one_machine_whole.py`

## Motivation

`test_accounting_installs_no_handler_so_the_labs_own_unwind_takes_term` redded on two Pythons, 1 failed of 25,512 and of 25,397:

```text
assert <function main.<locals>.<lambda> at 0x7f6eb0848040> is <Handlers.SIG_DFL: 0>
```

`shared_cache.py`'s `main` takes SIGTERM and SIGHUP and never gives them back. Its test calls `main` inside pytest's own process, so
every later test on that worker has the handler. Whether the two tests share a worker is chance. In one process, in that order:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_shared_cache_example_keeps_one_machine_whole.py \
    "tests/unit/test_the_tool_cost_table_reads_only_real_tools.py::TestWhoMayTurnAcctOn::test_accounting_installs_no_handler_so_the_labs_own_unwind_takes_term"
1 failed, 8 passed in 0.50s
```

## Decomposition

surfaces: `main` in `examples/19-recc-cache-only/shared_cache.py`
input classes: a run that ends; a run stopped by SIGTERM; a run stopped by SIGHUP
gap: none
track: mechanical

## Required Fix

`main` puts back the handlers it found, however the run ends.

## Out of Scope

Which signals stop the example, and its exit status.

## Acceptance Test

Each of the two signals still ends the run with 128 plus its number, and both handlers are the caller's again afterwards.

## Outcome

`main` restores both in a `finally`. In one process, the example's file and then the tool cost table's whole class:

```text
$ python3 -m pytest -q -p no:xdist tests/unit/test_the_shared_cache_example_keeps_one_machine_whole.py \
    tests/unit/test_the_tool_cost_table_reads_only_real_tools.py::TestWhoMayTurnAcctOn
23 passed in 1.72s
```

| mutation in `shared_cache.py` | reddened |
|---|---|
| the handlers are not put back | the new test, and the tool cost table's test after it |
| SIGHUP is not taken | the signal ends pytest itself in the new test |
