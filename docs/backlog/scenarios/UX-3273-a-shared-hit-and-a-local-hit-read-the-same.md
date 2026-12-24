# UX-3273: a hit from the shared cache and one from this machine read the same

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the shared cache design, round 287, 2026-12-24 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

The shared server earns its cost only on hits this machine did not already have. recc asks casd, casd asks the server when it has no result, and
recc counts one hit either way. casd's own counters tell them apart and BuildStream starts it without them. What is left on disk does
([commands](../../audits/data/round-287-recc/commands.txt) 1), the files under `actioncache/objects`:

```text
build                         files before   after   hits   misses   new files less misses
first, any server                        0     257      0      257                       0
second machine                           0     257    257        0                     257
same machine again                     257     257    257        0                       0
```

## Decomposition

surfaces: the capture's own before-and-after readings, its host network counters, the report
inputs: an expired entry; two builds on one cache; a build that is not through recc; a read-only cache; a server on this host
journey: is the server worth its disk and its egress
gap: no figure says where a hit came from
track: judgement

## Required Fix

Per build: shared hits as new action-cache files less misses, and the bytes the host received and sent outside loopback, with the reason
when either cannot be read (a second build on the same cache, an expiry during the build). Say that bytes are the host's, not recc's.

## Out of Scope

Per element: nothing recc 1.4.7 or casd leaves behind says it.

## Acceptance Test

The three rows above read as 0, 257 and 0 shared hits; a second `bst` on the same cache during the build makes the figure unread, with its
reason (container).
