# UX-1714: bga_json is quadratic in the count of tabs, newlines and five other controls

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 198's breaker and blind verifier on UX-1630 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

UX-1630 made `bga_json` one IFS split per special, except for \t \n \v \f \r \001 \177, which an IFS split cannot
read exactly in bash (white space collapses; \001 and \177 are its quoting bytes). Those go one at a time, each a
copy of the rest - the deviation Ruslan's call named. A value dense in them is quadratic in their count.

```text
bga_json "abcdefghi\t" x N, CPU s (round 198 blind verifier, LC_ALL=C)
dash  40k 0.246   160k 3.342 (x13.6)   640k 53.2
bash  40k 0.512   160k 8.444 (x16.5)   640k over 100
```

## Decomposition

surfaces: `bga_json` in `tools/jobserver/client/wrappers/_common.sh`
guards: `tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py`
gap: `JSON_INPUTS` holds no tab
track: judgement — map the seven to a byte an IFS split reads exactly, in bounded pieces, or cap the value

## Required Fix

`bga_json` on a value dense in any of the seven is linear in its length.

## Out of Scope

`bga_rsp`, whose blanks already split by IFS.

## Acceptance Test

`"abcdefghi\t"` and `"abcdefghi\001"` repeated to 10000 and 40000 characters, dash and bash: under 8x the CPU.
Mutation: the one-at-a-time loop restored (red).

## Outcome
