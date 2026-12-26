# Round 318 - an agent finds its way in bga

Run on 2026-12-25 on `claude/project-thread-aixiqn`, base main `c6c5adabb`, joined with `5ea9965a1`. Ruslan asked what is next for agents that discover bga by themselves, and
chose a test with questions first, then to fix what failed in it.

```text
closed        UX-3700 (help by what is answered), UX-3701 (reads not measured), UX-3702 (unknown command), UX-3703 (refusal/v1),
              UX-3704 (addresses in help), UX-2906 (next_steps in six contracts), UX-1900 and UX-1792 (correlate's refusal), UX-3709 (reuse's address)
filed         UX-3700..UX-3704 and UX-3709, all closed here; UX-3708 (the hand-over cell, red on main), open; UX-3705..UX-3707 are the next pull request's
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The question test

A small model (haiku-5-5) had `bga` installed from a wheel, five stored captures of a generated project, no `bst` and no documents. Each question was asked three
times. A wrong answer scores 0, a right one 1, a partly right one a half. The questions, keys, answers and scores are in
[`data/round-318-question-test`](data/round-318-question-test/README.md).

| set | before | after |
|---|---|---|
| fourteen questions, written before the change by its author | 32.5 of 42, 234 commands | 37.5 of 42, 190 commands |
| twelve more, written and scored by an agent that had not seen the change | 34 of 36, 132 commands | 33 of 36, 143 commands |

What rose is what the first set had shown to fail: how long builds wait for a machine (0 of 3 to 3 of 3) and what past builds rebuilt (0 of 3 to 2 of 3). The
second set did not move beyond what three tries a question can tell. So agents already find most of bga, the change closes the gaps it was made for,
and there is no evidence that it helps elsewhere. A `bga guide` command that prints the documents was dropped for that reason.

After the test, the verifier's findings changed three texts it had read: what `--capacity` needs, the line on never-read dependencies, and `cross-check --help`.

## Architecture review 69

Due at 29 rows closed since review 68. It filed none and added four missing statements ([the log](architecture-review.md)).

## Checks

- **Verifier**: held four rows, right on each. The first version broke its own schema on 57 words of `argv`, and told a reader who had recorded opened files to
  record them again.
- **Mutations**: 43, one green at first (a path in an f-string), which the guard now reads.
- **Breaker**: `dev_breaker_due.py` names `tools/bst_native_build_tracer.py`, where one address in the help text changed. Run on the fix that Codex asked for in `bga/refusal.py`: 3 findings, then 5 on their fixes, then 11 with no High; the code they were in was taken out again, and a fourth pass found six Lows, two of them fixed (UX-3703).
- **Joined with** `5ea9965a1` (`bga reuse`): its new refusal for a band lost to reuse is a `refusal/v1` too, with exit code 8 as before.
- **Old against new**: exit codes compared for every command that fails, with a reader that left and with a full disk.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| question-writer | sonnet-5-6 | unknown | UX-3700, UX-3701, UX-3702, UX-3703, UX-3704, UX-2906, UX-1900, UX-1792 | wrote twelve held-out questions with a key, blind to the change | 82k | 9 | 20 m | $0.28 |
| scorer | sonnet-5-6 | unknown | UX-3700, UX-3701, UX-3702, UX-3703, UX-3704, UX-2906, UX-1900, UX-1792 | scored the held-out answers of two builds, 34 and 34 of 36 | 71k | 5 | 22.3 m | $0.23 |
| scorer | sonnet-5-6 | unknown | UX-3700, UX-3701, UX-3702, UX-3703, UX-3704, UX-2906, UX-1900, UX-1792 | scored the held-out answers of the last build, 33 of 36 | 79k | 9 | 4.7 m | $0.30 |
| verifier | sonnet-5-6 | high | UX-3700, UX-3701, UX-3702, UX-3703, UX-3704, UX-2906, UX-1900, UX-1792 | PASS on two, HOLD on four; one High (argv over its schema's bound), all fixed | 123k | 42 | 10.8 m | $0.88 |
| session | opus-5-6 | unknown | UX-3700, UX-3701, UX-3702, UX-3703, UX-3704, UX-2906, UX-1900, UX-1792 | tested, built, corrected, closed | 812k | 162 | 67.6 m | $13.96 |

## Breaker Lows

- low · `bga/refusal.py` · capacity · hangs · the 4096 limit is in characters, and a terminal or a small TCP socket can have less room than `poll` says, so a refusal waits for a stopped reader · `PYTHONIOENCODING=utf-16, one page free; a terminal with 15 to 19.4 kB unread and a 3 kB reason; TCP SO_RCVBUF=1`
- low · `bga/refusal.py` · ordering · hangs · two refusals race for one free page and the second waits · `4 at once on a 4096-byte unread pipe, 1 of 24`
