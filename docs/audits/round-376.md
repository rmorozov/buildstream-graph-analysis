# Round 376 - a long test job ran out of small file numbers

Run on 2026-12-31 on `claude/project-thread-6rvlb8`, base main `fd234a26f`. The merge steward asked for it: main was red twice that day, on different tests of the job that runs the whole suite with BuildStream. Only tests change.

```text
closed        UX-4604 (filed here, High), UX-4640 (filed here, Medium)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

`select` takes no file number of 1,024 or more, and one of the job's two workers had about a thousand open. A real make aborts on a pool whose number is above that, and the shim loses a sandbox's stderr. Most of the open files were our own clean-up's: it puts `/dev/null` where a test left a FIFO, and never closed it.

```text
47 test files, four workers      left open     the fullest worker
main                             757           283
now                              57            17
```

A file that leaves more than ten files open is now red by its name, and so is a worker that holds more than 512.

A real build does not get there: under a caller with 1,100 open files, BuildStream starts the sandbox's process with 3.

The daily timing run was red for another reason: the small tier had grown to 1,203 s on CI's record, and may take 1,200 s. 24 files of 5 s and more left it, and it is 561 s. It grows by about 145 s a day, so the line comes back in four to five days until new files are placed by their measured seconds.

## Checks

- **10 of 10 mutations red**, in the task's Outcome.
- **Both reds were reproduced** with 1,030 files held open, and are green with none.
- The first CI run was red in the lab's root cells: one copies the suite's shared files by name into another tree, and the new file was not on its list.
- The outside review found one fault in the clean-up: it could close a number that a later test had taken again. Fixed.
- **Not run here:** the job itself, the whole suite on two workers with BuildStream. It runs on main.

## Breaker Lows

- low · `tools/native_trace/bwrap_shim.py` · capacity · lost-data · `_readable` waits with `select`, which refuses a descriptor of 1,024 or more, and the shim then keeps no stderr and says nothing; no real sandbox starts with that many · `HELD=1030 test_1_the_tee_gives_up_on_a_descendant_that_outlives_bwrap`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4604, UX-4640 | two rows filed and closed | 299k | 56 | 82.6 m | $4.92 |
