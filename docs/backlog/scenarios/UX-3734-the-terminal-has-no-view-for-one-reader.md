# UX-3734: the page filters by reader, the terminal cannot, and the short JSON leaves the index out

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the role audit of 2026-12-26, chosen by the owner | **Serves:** R1 to R5, and an agent with a bounded context | **Topic:** cli | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_one_reader_is_printed_alone.py

## Motivation

`readers` says which finding is each reader's biggest lever. The page routes by it (`UX-372`); the text report prints every finding to everyone, and
`json-brief` (`UX-3705`) holds the findings without the index over them.

## Decomposition

surfaces: `bga/cli.py`, `bga/report/text.py`, `bga/report/json.py`; `cli.md`
gap: one published index, read by one of three renderers
track: bounded

## Required Fix

`bga analyze --reader ID`: the header, that reader's findings with the published lead first, the confidence, the next steps, and how many findings were
left out. It refuses a document format. `json-brief` holds `readers`.

## Out of Scope

R6-R8 as readers: one build's findings have nothing for them. A document cut to one reader.

## Acceptance Test

For each reader the printed findings are exactly the index's, the lead first. Printing all, ignoring the lead, accepting a document format or leaving `readers` out reddens it.

## Outcome (round 322, 2026-12-26)

**Premise:** held.

The verifier found that the new switch stopped every published analysis from being reused: `fingerprint.of` knows no option it has not classed. It is classed
as one that only changes what is printed (`compare` read again, 7 tests red without it). `--explain`, `-d`, `--full-path` and `--full-sources` changed nothing under
`--reader` and are refused.

| # | mutation | reddened |
|---|---|---|
| M1 | every finding printed | `test_one_reader_is_printed_alone.py` |
| M2 | the lead not first | `test_one_reader_is_printed_alone.py` |
| M3 | the pool lines printed to all | `test_one_reader_is_printed_alone.py` |
| M4 | a document format accepted | `test_one_reader_is_printed_alone.py` |
| M5 | the header cut, or the rates left out for R1, 2 | `test_one_reader_is_printed_alone.py` |
| M6 | an option that changes nothing accepted | `test_one_reader_is_printed_alone.py` |
| M7 | `readers` left out of the short document | `test_one_reader_is_printed_alone.py` |
