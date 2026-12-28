# Round 243 - UX-2283: the hook says how long each process waited for a CPU; UX-2570 filed

Run on 2026-12-22 on `claude/project-thread-9bc652`, base main `400aa292e`. Ruslan chose this row with three design
tasks (09:34Z). One systems lane: its Decision v3.1 predated UX-1860's hook, so it was revised and attacked again
(UX-1904) before one opus-medium track, a verifier pair and a breaker on the code and on its fixes.

```text
closed        UX-2283 (the hook splits a process's wall; the capture report prints each element's wait for a CPU)
filed         UX-2570 (the page and analyze carry an element's wait for a CPU)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

A 2 s spinner beside four others on two CPUs: `0.33 cores busy` before; now `1.34s waiting for a CPU beside 0.66s CPU`
as well. A ptrace reader of every task's own schedstat put `make -j4` beside 4 spinners at 885.0 ms of wait; the element
sums to 876.3. A bwrap capture of `examples/05` measured 119 of 119 processes.

## The gates

- **Design**: v3.1's raw `clock_gettime` and `gettid` are calls a KILL filter could newly refuse, which UX-1860 had
  ruled out; v3.2 needs neither. The pass on it (0 Highs) showed the window alone reads a third of a configure's wait,
  so END also carries the wait since the fork.
- **Code**: the breaker (0 Highs) found threads before an exec passing as the process, and START running a program's own
  `getrusage`; the opus verifier found an anonymized log losing the wait. All fixed; the fix pass found 0 Highs.
- **Deviation**: three branches of parallel lanes carry the 5-6 model prices in `dev_track_cost.py`; so does this one.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2283 | design pass on v3.2: 0 Highs, 2 Mediums, 6 Lows | 127k | 28 | 22.4 m | $1.78 |
| implementer | opus-5-6 | medium | UX-2283 | 4a854d50d: hook, reader, 45 tests, every listed mutation red | 513k | 38 | 60.2 m | $4.20 |
| verifier | opus-5-6 | high | UX-2283 | HOLD: size ledger, anonymized log (fixed); reader sums hold | 136k | 32 | 71.6 m | $1.47 |
| verifier | haiku-5-5 | high | UX-2283 | blind HOLD: an unnamed test swap and an untouched file (named) | 61k | 16 | 63 m | $0.02 |
| breaker | opus-5-6 | high | UX-2283 | code pass 0 Highs, 2 Mediums; fix pass 0 Highs, 1 Low | 324k | 45 | 79.3 m | $3.44 |
| session | opus-5-6 | unknown | UX-2283 | v3.2 to v3.4, prototype, review fixes, merge, close | 290k | 66 | 79.9 m | $4.90 |
