# Round 198 - the buffered split lane: three rows closed, three filed

Run on 2026-12-05 on `claude/project-thread-k2txc3` (base `main` at `bc0a6583`, HEAD `a5e03e0f` at close). The steward
assigned the lane. `UX-1630` closed on Ruslan's call of 2026-12-05, "Buffered split, no fork": the growing append,
not the scan, was the quadratic part. The gate (`make push-check`) and the push are the session's; the steward
catches up and merges.

```text
closed        UX-1630 UX-1666 UX-1668 (three rows)
open          none of this lane's
filed         UX-1712 UX-1713 UX-1714
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1630` - `bga_json` and `bga_chunk` copy the rest once per special character. Both now split on IFS once and
  join through a bounded buffer, with no fork. `bga_rsp` at 10000 -> 40000 characters, `"o.o"` with two spaces:
  dash 2.509 s -> 0.239 s, bash 6.620 s -> 0.979 s at 40000 (CPU, `jt.py`, scratch, `LC_ALL=C`). Differential:
  12000 random `bga_json` inputs byte-identical to the old function.
- `UX-1666` - the adaptive borrow width test read the width peak, not the borrow: 1 of 8 whole-file `-n auto` runs
  was `[green]` with the relay holding all three parent tokens. It now reads the relay's own rows (`_held_top`).
  After: 20 whole-file runs, 228 passed each.
- `UX-1668` - a command-line `MAKEFLAGS` rewrite copies the kept prefix once per word; it now goes through
  `bga_buf_add`. `mf.py`, scratch, at the larger size: dash 4.883 s -> 0.492 s, bash 15.805 s -> 2.267 s.

## Breaker

The round's diff, 22 tool uses: one HIGH reproduced - dash `bga_rsp` is superlinear in token count, with local names
at the hash-chain tail - answered in `658507e9` (quoted words at their plain words' cost). The re-run on `658507e9`,
12 tool uses: 0 new failures; one pre-existing finding filed as `UX-1713`.

## Verifiers

- Sonnet, high: two holds on `UX-1630` (lint MD032 twice and `ruff format`; an undeclared skip reason), answered in
  `48be1598`.
- Haiku, high, blind: a hold on `UX-1630`. The tab-dense json quadratic is the stated deviation, filed as `UX-1714`;
  the missing end-special case was added in `7dc83a64`.

## Filed

- `UX-1712` - bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match (`UX-1630`'s differential run).
- `UX-1713` - dash reads a response file of tens of thousands of words in quadratic time (the breaker re-run).
- `UX-1714` - `bga_json` is quadratic in the count of tabs, newlines and five other controls (the blind verifier).

## Agents

`docs/audits/agent-runs.md`: six rows for round 198 - the session's judgement rows, two breaker runs, two verifiers
and the closer. Cells the brief did not give are `unknown`, not estimated.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| session | unknown | unknown | `UX-1630` `UX-1666` `UX-1668` judgement rows | three closed, three filed | unknown |
| breaker | unknown | unknown | the round's diff | 1 HIGH reproduced, answered in `658507e9` | unknown |
| breaker | unknown | unknown | re-run on `658507e9` | 0 new failures; `UX-1713` filed | unknown |
| verifier | sonnet | high | `UX-1630` | 2 holds, answered in `48be1598` | unknown |
| verifier | haiku | high, blind | `UX-1630` | hold; `UX-1714` filed; `7dc83a64` added the end case | unknown |
| closer | haiku | medium | round 198 close | no rows moved; ledger, this document, register, history written | unknown |
