# UX-1842: bga_json in bash drops a \001 or \177 under a caller's IFS or a later locale

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203's breaker on its own fix (`jfuzz.py`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

bash 5.2 drops a `\001` or `\177` from an assignment while IFS holds either byte, so `bga_json $'q\001r'` called
with `IFS=$'\001'` writes `q r` (want `q ? r`); jfuzz: 52 of 148 strings wrong under `\001`, 39 of 141 under `\177`.
With `LC_ALL=C.UTF-8` set after sourcing, `$'q\001\u0080\001'` comes back reordered and `$'a\u0085b'` gains a `?`.
The live callers (`bga_ledger`) run with the default IFS and the `LC_ALL=C` the file sets, so neither reaches them.

## Decomposition

surfaces: `bga_json`, `bga_q7` (`_common.sh`)
guards: `bga_json` under each IFS and locale a caller can leave
gap: the value is lost in the entry assignment, before the function can set IFS
track: judgement — refuse (or document) such a caller, or take the value without assigning it under that IFS

## Required Fix

`bga_json`'s output is `json.dumps` with controls as `?` whatever IFS and locale its caller left, or the contract is
narrowed in its comment and a guard holds the narrowing.

## Out of Scope

Locales with isspace bytes above 0x80.

## Acceptance Test

`test_json_escapes_the_same_whatever_ifs_the_caller_left` widened to an IFS of `\001` and `\177` at call time, and
a `LC_ALL=C.UTF-8` set after sourcing. Mutation: the fix undone (red).
