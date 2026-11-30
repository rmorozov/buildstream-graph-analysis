# UX-1451: the leak audit judges a wrapper's namespaced pid against the host's process table, so it refills a live holder

**Priority:** High | **Status:** ⚪ Blocked / Deferred | **Depends on:** UX-852, UX-854 | **Blocks:** — | **Found by:** the jobserver corner-case inventory, 2026-11-30 (Ruslan's thread) | **Serves:** every jobserver capture with a token-holding wrapper | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — blocked on the owner's choice of key below; the reproduction is pasted in Motivation

## Motivation

A wrapper writes `$$` into the ledger from inside `bwrap --unshare-pid`,
and `_holder_is_gone` asks `kill(pid, 0)` on the host. The pid names a
different process, or none. Wrapper inside `unshare -p -f` after 400
burned pids, pool of 4 (3 tokens), all three held:

```text
wrapper ns pid 402 host has that pid: False pool readable 0
audit: [{'event': 'leaked', 'tool': 'ninja', 'pid': 402, 'tokens': 3, ...}]
pool readable after audit while holder ALIVE: 3
after holder exits: readable 6 ceiling-1 = 3
```

Where the host does have that pid, the opposite: a SIGKILLed holder is
never refilled. Every BuildStream sandbox is `--unshare-pid`. UX-1454's
`surplus` row now names the inflation; nothing prevents it.

## Decomposition

Input classes: a live holder whose ns pid is absent on the host; a live
holder whose ns pid is present; a dead holder either way; pid reuse
inside one sandbox; `Broker`'s audit and `PoolController`'s.

## Required Fix

The owner's call (2026-11-30 thread) between: (a) trust sandbox exit
only for a namespaced holder - its tokens come home at `.done`, which
`Broker.note_done` already does, and the audit runs only for a holder
in the host's namespace; (b) tag each `acquire` row with the sandbox's
invocation id, so the audit asks "is this sandbox alive" instead of
"is this pid alive". (b) keeps refilling a holder killed mid-build.

## Out of Scope

The trace log's own pid namespacing, which the tracer already keys by
invocation.

## Acceptance Test

Under `unshare -p -f`, a live holder is never refilled whether or not
its ns pid exists on the host, and a SIGKILLed one is refilled exactly
once.

## Outcome
