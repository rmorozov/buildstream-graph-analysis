# Round 257 - the second steward merges the 2026-12-23 batch

Run on 2026-12-23 on `claude/project-thread-48wqbg` and the lanes' own branches, from main `25f6d2875`. The steward's role rotates
(Ruslan, 2026-12-22): this thread orders the open pull requests, merges them once CI and review are clean, and watches main.

```text
closed        UX-2753 (a test's --no-progress no longer silences the tests after it), UX-2754 (a cell waits for the tokens to move),
              UX-2755 (what 3.11 alone skips is counted on every Python)
filed         UX-2750, UX-2751, UX-2752, UX-2753, UX-2754, UX-2755
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Merged: 462 to 469 and 471, each at the head its CI and Codex had read; 462 and 465 change what users see and had Ruslan's yes.
They went in one at a time, as each lane finished, and a trial merge of the two that overlapped set the order.

Main's full matrix, four Pythons, redded six ways that no pull request showed. None was in the change that had just landed:

| job | cause | row |
|---|---|---|
| 158207919829, 158350291338, 158376183922 | a file timed "alone" beside the rest of the suite | `UX-2750`, fixed by lane G |
| 158207919829 | the minted pool's stop bound | `UX-2697`, one more sighting |
| 158293517549 | the reader is back before the interrupt lands | `UX-2751`, lane G |
| 158376184088, 158387309963 | a snapshot test left `BGA_NO_PROGRESS` set for its worker | `UX-2753` |
| 158400265322 | a cell read a climb of tokens at a fixed time | `UX-2754` |
| 158449840315 | 469's 92 new walk cells skip on 3.11, over the census's bound | `UX-2755` |

## The gates

- **Breaker**: one pass on 464's last fix, which no earlier pass had read: 0 High, 1 Medium, `UX-2752`.
- **Mutations**: 4 of 4 red (`UX-2753`, `UX-2754`, `UX-2755`).
- **CI on this pull request**: one red, this document missing.

## Breaker Lows

- low · `tools/sandbox_daemons.py` · ordering · a fuse that ends within a tick of its wrapped casd is in its figure and in `unread_us` · `a wrapper named buildbox-casd, fuse and casd ending 5-50 ms apart`
- low · `tools/sandbox_daemons.py` · ordering · a casd child not yet exec'd into buildbox-run at a tick's end has its sandboxed fuse counted · `casd running buildbox-run, 20 ms before the exec`
- low · `tools/sandbox_daemons.py` · ordering · an inner casd leaving between its keep and its settle takes its unread CPU out of both figures · `a forced pause in tick`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2752 | 464's last fix: 0 High, 1 Medium, 3 Lows | 71k | 11 | 7.9 m | $0.88 |
| session | opus-5-6 | unknown | UX-2753 | nine pull requests merged one at a time; six rows filed, three closed | 333k | 186 | 303.3 m | $8.49 |
