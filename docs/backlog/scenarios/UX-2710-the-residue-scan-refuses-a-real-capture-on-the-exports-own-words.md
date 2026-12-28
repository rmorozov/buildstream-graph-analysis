# UX-2710: the residue scan refuses a real capture on words the export wrote itself

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** lane E's real exports, round 253, 2026-12-22 | **Serves:** R4, R5 | **Topic:** capture | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_name_spelled_like_a_build_word_exports.py`, `tests/unit/test_a_real_snapshot_exports_anonymized.py`

## Motivation

With every path of `UX-2592` and `UX-2230` named, `bga bundle --export @last --anonymize` still refused each of six real
snapshots (BuildStream 2.8.2, jobserver off, auto, patched and admitted):

```text
Error: the residue scan found original names in the decoded archive, so nothing was written:
  capture/plane2.json: null, capture/plane2.json: Makefile, ...
```

`null` is JSON's own word and `Makefile` came from the kept flag `-DCMAKE_VERBOSE_MAKEFILE`: a build that opens a file
called `Makefile`, or `/dev/null`, puts that word in the dictionary, and the export then writes it itself. The version
in a toolchain string the policy keeps (`13.3.0`) meets `lib/gcc/13.3.0` the same way.

## Decomposition

surfaces: `bga/anonymize.py`'s kept words, `bga/bundle.py`'s residue dictionary
input classes: a name equal to a grammar word, to a kept `CMAKE_*` name's word, to a kept version; a private name beside each
guards: a real build line exports; a private name beside a kept word still refuses

## Required Fix

The scan does not look for a word the export writes from a fixed list, nor for a version a kept string of this capture holds.
Everything else it still finds and refuses.

## Out of Scope

Making the scan a proof (design section 6.2 says it is a tripwire).

## Acceptance Test

A capture whose build opens `Makefile` and `/dev/null` exports; a private name left beside one refuses. Scanning for the
kept words again reddens the first, dropping the private `CMAKE_*` check reddens the second.

## Outcome (round 253, 2026-12-22)

```text
real snapshots exported, of six      before 0   after 6
```

`anonymize.kept_words()` derives the words from the lists the grammar and the log tokenizer write from, and `bundle.py`
leaves them out of the scan beside the policy's own words. A version is left out only when a kept toolchain or host
string of this capture holds it. The cost is stated: a private element called `makefile` or `linux` is still a pseudonym
wherever the policy says so, but the scan no longer looks for a copy of it. The policy's key names were unscanned already, so the jobserver block adds its
own: `gate`, `grants`, `holds`, `plan`, `pool`, `rule`, `series`, `tick` and the like.

A `CMAKE_*` macro is kept by its prefix, so its name can hold a private word. On the second build (`UX-2003`) one that
spells a name of the dictionary becomes an `m-` pseudonym.

| mutation | reddens |
|---|---|
| the kept words scanned for again | an ordinary build line exports |
| a `CMAKE_*` name that spells a name kept | the private macro |
| kept versions scanned for again | an ordinary build line exports |
