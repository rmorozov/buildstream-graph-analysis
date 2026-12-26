# Round 257 - the second steward merges the 2026-12-23 batch

Run on 2026-12-23 on `claude/project-thread-48wqbg` and the lanes' own branches, from main `25f6d2875`. The steward's role rotates
(Ruslan, 2026-12-22): this thread orders the open pull requests, merges them once CI and review are clean, and watches main.

```text
closed        UX-2753 (a test's --no-progress no longer silences the tests after it), UX-2754 (a cell waits for the tokens to move),
              UX-2755 (what 3.11 alone skips is counted on every Python)
filed         UX-2750, UX-2751, UX-2752, UX-2753, UX-2754, UX-2755, UX-2756, UX-2757, UX-2758, UX-2759
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Merged: 462 to 483, 486 and 487, each at the head its CI and Codex had read. Those that change what users see had Ruslan's yes.
483 went in inside 474, so one gate and one CI run covered both. 482 was green while 470 was not: the join of the two was tested here
(1,274 passed), and 482 went in a minute after 470 with no further push.

Main's full matrix, four Pythons and real BuildStream, redded in ways that no pull request showed:

| job | cause | row |
|---|---|---|
| 158207919829, 158350291338, 158376183922 | a file timed "alone" beside the rest of the suite | `UX-2750`, fixed by lane G |
| 158207919829 | the minted pool's stop bound | `UX-2697`, one more sighting |
| 158293517549 | the reader is back before the interrupt lands | `UX-2751`, lane G |
| 158376184088, 158387309963 | a snapshot test left `BGA_NO_PROGRESS` set for its worker | `UX-2753` |
| 158400265322 | a cell read a climb of tokens at a fixed time | `UX-2754` |
| 158449840315 | 469's 92 new walk cells skip on 3.11, over the census's bound | `UX-2755` |
| 158473078943 | a swept browser profile was still there | `UX-2756`, one sighting |
| 158519418832 | the show walk read a thread's last bytecode as work | `UX-2762`, lane W |
| 158519418757 | a Ctrl-C as a script starts a step | `UX-2804`, the lane's fix |
| 158552475115 | the daily single-process tier meets its hour | `UX-2757` |
| 158626448260 | eight relay-fault cells name a step the faulted walk never takes | `UX-2195`, lane W |
| 158717476376 | two hours in one `apt-get`, no job has a limit | `UX-2759` |

## The gates

- **Breaker**: one pass on 464's last fix, which no earlier pass had read: 0 High, 1 Medium, `UX-2752`. Three on joined heads, before the
  second of each pair went in: 472 with 474, 474 with 481, 483 with 485. No join broke anything; the last found a Medium in 485 alone
  (fixed there) and `UX-2758`, on main before it.
- **Mutations**: 4 of 4 red (`UX-2753`, `UX-2754`, `UX-2755`).
- **CI on this pull request**: one red, this document missing.

## Breaker Lows

- low · `tools/sandbox_daemons.py` · ordering · wrong-figure · a fuse that ends within a tick of its wrapped casd is in its figure and in `unread_us` · `a wrapper named buildbox-casd, fuse and casd ending 5-50 ms apart`
- low · `tools/sandbox_daemons.py` · ordering · wrong-figure · a casd child not yet exec'd into buildbox-run at a tick's end has its sandboxed fuse counted · `casd running buildbox-run, 20 ms before the exec`
- low · `tools/sandbox_daemons.py` · ordering · wrong-figure · an inner casd leaving between its keep and its settle takes its unread CPU out of both figures · `a forced pause in tick`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2752 | 464's last fix: 0 High, 1 Medium, 3 Lows | 71k | 11 | 7.9 m | $0.88 |
| breaker | opus-5-6 | high | UX-2758 | 472 with 474 joined: one Low, older | 177k | 32 | 16.5 m | $1.97 |
| breaker | opus-5-6 | high | UX-2758 | 474 with 481 joined: nothing | 126k | 26 | 14.8 m | $1.40 |
| breaker | opus-5-6 | high | UX-2758 | 483 with 485 joined: one Medium in 485, one older | 500k | 54 | 36.9 m | $5.00 |
| session | opus-5-6 | unknown | UX-2753 | 24 pull requests merged; ten rows filed, three closed | 873k | 639 | 869.2 m | $25.81 |
