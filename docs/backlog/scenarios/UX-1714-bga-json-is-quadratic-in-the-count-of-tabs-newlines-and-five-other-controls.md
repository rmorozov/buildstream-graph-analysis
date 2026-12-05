# UX-1714: bga_json is quadratic in the count of tabs, newlines and five other controls

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 198's breaker and blind verifier on UX-1630 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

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

## Outcome (round 203, 2026-12-05) — 🟢 Done

**Premise:** held - the seven went one at a time, each a copy of the rest.

### The gap, measured

```text
bga_json "abcdefghi\t" x N, CPU s, LC_ALL=C (tim.py, scratch: value built in the shell by doubling, base cost
subtracted), main's code: dash 10240 0.031, 40960 0.218, 163840 2.745, 655360 58.4 (x7.0 x12.6 x21.3)
```

### After

```text
the same, this tree           10240  40960  163840  655360   per 4x
"abcdefghi\t"   dash          0.015  0.051  0.216   0.813    x3.4 x4.2 x3.8
"abcdefghi\t"   bash          0.058  0.217  0.884   3.653    x3.7 x4.1 x4.1
"abcdefghi\001" dash / bash   0.016 -> 0.926 / 0.062 -> 3.707, at most x4.5 per 4x
"\t" alone, "a\t", "\177\n", "a"*999+"\t", dash and bash: at most x4.2 per 4x
```

`bga_q7` splits once on every byte but the seven (its fields: the run of the seven before each byte) and once on
the seven (the runs between), and zips them; the gap lengths go 128 to a variable. A leading space is IFS white
space, so the leading gap is read off the text. A differential against `json.dumps` with `?` for a control, 307
random values over the seven, blanks, `"`, `\`, \x80-\x89 and \xff, three seeds, dash and bash, C and C.UTF-8: 0
differ.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the one-at-a-time loop restored | 2 of `linear_in_its_input` (a tab, dash first) |
| A2 | the leading gap read off the first field | 2 (the escape test, dash and bash) |

Two shapes of the first draft were quadratic or wrong and the guards caught both: a `while shift` loop (dash's
`shift` copies every parameter left: 58 s at 640k) and `${1}x` as one word (dash split inside its own marker bytes).

### The breaker on the fix, round 203

bash built `bga_c7` under the caller's IFS: with `\001` in it the byte after its own `\001` (`\177`) was
dropped, and every later call wrote `\177` through. The cache is now built under `IFS=' '`;
`test_json_escapes_the_same_whatever_ifs_the_caller_left` reddens (bash) with the line dropped.

### Deviation from the Required Fix

The zip costs one fork (`$(...)`, once per process, only for a value holding the seven); bash's `${x//[...]/?}`
was measured first and is itself x13.9 per 4x.

```text
make test-touching (63 files, the four rows' tree): 3861 passed, 8 failed, 4 skipped in 366.50s - the 8 were
test_a_linkers_width_is_its_last_word.py reading `bga_t_N` (UX-1713), 143 passed once it reads the store
```
