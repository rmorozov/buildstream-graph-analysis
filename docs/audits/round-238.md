# Round 238 - UX-1860 reopened: a process alone at `_exit` writes its END; UX-2371 closed, UX-2440 filed

Run on 2026-12-21 on `claude/project-thread-xbxi8f`, base main `94a61aaa9`. Ruslan reopened UX-1860 on a decision
card (14:12Z) after UX-2371's reading showed dash, which leaves by `_exit`, carries no rusage. One systems lane:
designed before built (UX-1904), one opus-medium track, a verifier pair and two breaker passes on the code.

```text
closed        UX-1860 (a process alone at `_exit` writes its END with its rusage), UX-2371 (the `sh` half)
filed         UX-2440 (sandbox-layer CPU is outside every element, and the page is silent)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

`13-mixed-graph` narrows, `bga capture run --jobserver off`, this container: `cpu_time.coverage` 0.65 -> 1.0, and
`sh generate.sh` in `binary_cost` at 83 runs, 1.13 and 1.38 s per element (sampled 0.96 and 1.20 s). The write storm
behind it (43,402 one-line writes, 8x slower through the FUSE view) leaves `buildbox-fuse` CPU outside every element:
UX-2440.

## The gates

- **Design**: Revision 4 (only a process whose kernel thread count is 1 writes the `_exit` END) answered December's
  four Mediums; the design pass found 0 Highs and four Mediums, each folded into the track.
- **Code**: the opus verifier held on an unguarded once flag and a `CLONE_NEWPID` child in the parent's start tick
  (77-88 of 100), the blind Haiku one on guard strength and residuals; the breaker's code pass (0 Highs, that Medium)
  and its pass on the fix (0 Highs; a KILL filter on `newfstatat` killed `_exit`, fixed by checking the namespace for
  a hooked pid 1 only) closed at `1e2fa37ba`. 69 tests in the new file; every mutation reddens one.
- **Deviation**: `prebuilt.py` gained `dlopen` in `COMPAT_SAFE` and `MUSL_SYMBOLS` for the `pthread_create` fallback.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-1860 | Revision 4: END only from a process alone at _exit; prototyped | 245k | 67 | 19.9 m | $3.35 |
| breaker | opus-5-5 | high | UX-1860 | design pass: 0 Highs, 4 Mediums + 1 Low, fixes folded in | 146k | 60 | 35 m | $3.32 |
| implementer | opus-5-5 | medium | UX-1860 | 409ea1bf7 + 3 review fixes to 1e2fa37ba; 69 tests, every mutation red | 1060k | 116 | 135.1 m | $10.73 |
| verifier | opus-5-5 | high | UX-1860 | HOLD: once flag unguarded; pid-ns child in the start tick (fixed) | 133k | 58 | 72.9 m | $2.64 |
| verifier | haiku-5-5 | high | UX-1860 | blind HOLD: guard strength, residuals, TRAP without handler (named) | 131k | 36 | 69.9 m | $0.21 |
| breaker | opus-5-5 | high | UX-1860 | code pass: 0 Highs, 1 Medium (pid-ns), 4 Lows | 131k | 51 | 74 m | $2.79 |
| breaker | opus-5-5 | high | UX-1860 | fix pass: 0 Highs, newfstatat KILL Medium fixed, handler Medium named | 139k | 37 | 130 m | $2.92 |
| closer | haiku-5-5 | medium | UX-1860 | rows moved, counts derived; ledger left to the session | 48k | 14 | 136.7 m | $0.01 |
| session | opus-5-5 | unknown | UX-1860 | reopened on a card; judged, briefed, merged, closed | 104k | 52 | 137 m | $1.70 |
