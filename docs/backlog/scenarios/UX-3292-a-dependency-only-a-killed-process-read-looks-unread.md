# UX-3292: a dependency only a killed process read is a "never read" candidate

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** round 291, the breaker's build pass on UX-1802 | **Serves:** R3, R1 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

A killed process writes no OPENS block, and `compute_declared_vs_used` does not ask whether one was killed. `UX-1611` refuses an element whose log was
cut; this loss is as large. Measured on `b52d00810` and after `UX-1802`, with and without the spine:

```text
$ timeout -s KILL 1 bash -c 'read -N1 x </usr/lib/libfoo.so; sleep 5; :'
unused_candidates: 0 of 2 files staged by foo.bst were opened during app.bst's build
```

`UX-1802` counts such processes (`unended`) and withholds `interface_only` alone: a process that made a thread and left by `_exit`, as `lld` does, has no
END either though its opens were written, so refusing on the count alone would drop every element lld links.

## Decomposition

Surfaces: `OpensReader`'s `unended`, `compute_declared_vs_used`'s unused branch, the hook's END of a threaded `_exit` (`UX-1740`). Input classes: SIGKILL, SIGTERM, a kill the spine saw, `lld`, an exec of a static program.

## Required Fix

A pair is skipped with a reason, not a candidate, where a process of the element is known killed before it wrote its opens; a threaded `_exit` that wrote them does not count.

## Out of Scope

`interface_only`, which refuses already; a fork child killed with no spine, of which the log holds no sign.

## Acceptance Test

The command above gives a skipped pair with its reason, with and without the spine; an element that lld links keeps its candidates and its `interface_only`.
