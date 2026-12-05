# UX-1713: dash reads a response file of tens of thousands of words in quadratic time

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 198's breaker re-run on UX-1630's answer (`lin.py`, scratch) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — not started; the Acceptance Test names the guard to write

## Motivation

`bga_rsp` keeps each word as its own variable, `bga_t_N`; dash hashes variables into 39 chains, so creating and
reading the Nth walks N/39 of them. Linear in practice to about 40000 words (5x to 6x CPU per 4x), quadratic past
it, old code and new. A linker @file of 50000 objects is a real size.

```text
dash, LC_ALL=C, CPU s, 20000 -> 80000 words (brk198b-h/lin.py)
a b a line              0.39 -> 7.39   x18.7
"a" b  on one line      0.61 -> 7.48   x12.2
"a" 'b' c\ d e a line   0.70 -> 12.50  x17.9   (pre-round code x19.0)
```

## Decomposition

surfaces: `bga_tokw`, `bga_rsp`'s callers that read `bga_t_N` back, in `tools/jobserver/client/wrappers/_common.sh`
guards: `tests/unit/test_a_wrappers_json_and_response_file_reads_are_linear.py`
gap: the guards stop at 40000 words, where the chain walk is still under 8x per 4x
track: judgement — where the words live instead of one variable each (a buffered string with a separator byte the
words cannot hold, or the positional parameters), and what reads them back

## Required Fix

A response file's words are kept in a store whose cost per word does not grow with the words already kept.

## Out of Scope

bash, whose variable table resizes; `bga_json`.

## Acceptance Test

`a b` a line, 20000 -> 80000 words under dash: under 8x the CPU, best of two. Mutation: the `bga_t_N` store
restored (red).

## Outcome

## Outcome (round 203, 2026-12-05) — 🟢 Done

**Premise:** held.

### The gap, measured

```text
the Motivation's reading (brk198b-h/lin.py): dash, `a b` a line, 20000 -> 80000 words: 0.39 -> 7.39 CPU s, x18.7
```

### After

```text
rsp_t.py (scratch), best of two, CPU s, 20000 -> 80000 words
a b a line          dash 0.102 -> 0.403 x4.0   bash 0.412 -> 1.643 x4.0
"a" b a line        dash 0.328 -> 1.278 x3.9   bash 1.832 -> 7.401 x4.0
"a" 'b' c\ d e      dash 0.315 -> 1.262 x4.0   bash 1.844 -> 7.506 x4.1   (16000 -> 64000)
```

The words go into one string, each ended by \037, through two buffers of 128; the words before ours are cut off
into `bga_ta` when `bga_k` reaches `bga_ddk`. `bga_refs` prints `$bga_ta <ours> $bga_tw` and `bga_launch` evals it
with `IFS` \037 and globbing off, so each store splits into its words. A word holding \037 makes the file too big to
inline, which takes the existing fallback (ours before the file).

### Mutations verified red and reverted (1)

| # | mutation | reddened |
|---|---|---|
| A1 | a variable per word (`bga_t_N`) created again beside the store | 1 (`test_a_response_file_of_two_words_a_line_is_linear_in_its_words_under_dash`) |

### Deviation from the Required Fix

None.

```text
make test-touching (63 files, the four rows' tree): 3861 passed, 8 failed, 4 skipped in 366.50s - the 8 were
test_a_linkers_width_is_its_last_word.py reading `bga_t_N` (UX-1713), 143 passed once it reads the store
```
