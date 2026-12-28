# Round 281 - a traced sandbox starts with the signals BuildStream left it

Run on 2026-12-23 on `claude/project-thread-r6qeqm`. Lane X of the robustness batch Ruslan chose on 2026-12-23: one row, one
breaker pass, because the fix changes the build's environment.

```text
closed        UX-2758
filed         UX-3160 (Low: a command under our jobserver_pool.py keeps signals the real script resets),
              UX-3161 (Medium: a --diagnose record that cannot be written fails the build step),
              UX-3162 (Low: a tool ended by a signal under bga-token reads as an exit; second Low of its path and class)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was found

The row asked for both signals back at their default. A real build says otherwise: BuildStream 2.8.2 starts its sandboxes with
SIGPIPE ignored, so only SIGXFSZ was wrong under a capture, and resetting both would have made a new difference. The shim now
reads what its parent ignores and puts back only what Python changed. The tracer's spine and the jobserver wrappers had been
living off the ignored signal; both now survive a refused write of their own.

The steward's joint attack then found two more things that had lived off it, both in GNU make: a make ended by the signal kept its
pool tokens, and make's own width line on a full stderr ended the step. `jsgate.so`, already inside every make, now sends the
tokens home and leaves the line out. The first half closes most of `UX-3066`; `UX-2064` has a new reading.

## Breaker Lows

- low · `tools/native_trace/spine.c` · unrun-mode · interrupt · with no ptrace, HUP, INT and QUIT ignored at start are reset for the command · `BST_TRACE_SPINE_FAIL_SEIZE=1, a parent ignoring 1, 2 and 3`
- low · `tools/jobserver/client/token.c` · signal · message · `run` ends with 128+n where the tool died of signal n · `ninja killed by its own rule under --jobserver 3`
- low · `tools/native_trace/spine.c` · signal · lost-data · the re-raise dumps the spine's own core over the command's, and does not unblock the signal first · `ulimit -c unlimited; spine -- sh -c 'kill -11 $$'`
- low · `tools/jobserver/client/wrappers/_common.sh` · capacity · stops · the relay beside `make -jN` is one process more: under a process limit that just fits plain make, a job cannot fork and make ends with 2 · `prlimit --nproc=5 make -j4`
- low · `tools/jobserver/client/wrappers/make` · capacity · stops · the wrapper is a shell script that sources another and needs a 12th descriptor: below that the step ends with 2 where plain make ends with 0 · `ulimit -n 11; make`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | unknown | UX-2758 design and code | 7 Lows, 4 pre-existing: 2 fixed, 1 accepted | 148k | 35 | 34.2 m | $1.84 |
| breaker | opus-5-6 | medium | UX-2758 jsgate, two passes | 2 High (1 older), 2 Medium, 5 Lows: 6 fixed, 3 left | 550k | 25 | 57 m | $3.64 |
| session | opus-5-6 | unknown | UX-2758 | 1 row closed, 3 filed, the steward's 2 findings answered | 647k | 201 | 182.7 m | $15.51 |
