# Round 229 - lane H: main's two flakes and UX-2226

Run on 2026-12-18 on `claude/project-thread-9c7rue`, base main `3f39e7b1`. Lane H of the 2026-12-18 backlog
overview. No closer ran: two rows filed and closed, moved by the session with `dev_close_task.py --move --note-file`.

```text
closed        UX-2310 (the relay books test's audit pays a holder whose release lands after its read),
              UX-2311 (a vfork child beside a leader still exiting rewrites its owner's window),
              UX-2235 (superseded by UX-2310)
open          UX-2226 (three classes measured on BuildStream 2.8.2, none stale; the capture line of Ruslan's run is owed)
filed         UX-2310, UX-2311
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The two flakes

- bst-tests on `2346e988`, `test_relay_mains_hand_off_never_mints[no kill]`, "vault 4 at most, 4 + -1", was read as
  a books defect. It is the test's own audit stand-in: it read the ledger, then judged liveness, and paid a holder
  whose release row landed between the two. `_gone_holders` re-reads; the stand-in now does (`UX-2310`).
- timing on `65d6a473`, the vfork zombie-leader `[page]` case: a leader past `exit_mm` and before `exit_notify` reads
  another memory by kcmp and `R` in `/proc`, so the retry gated on `Z` never ran (`UX-2311`). Not reproducible at
  native timing (0 of 400); a slowed exit reproduces it 60 of 60.

## The breaker

Due on `hook.c`. Pass 1 on the first fix found one High that main also has (the one tid scanned can be exiting too)
and one Med of the fix's own (a host tid answers kcmp -1 in a pid namespace reading the host's `/proc`, which lost a
raw fork child's opens in the pid-only build). Both closed by asking every thread and taking only a 0 as proof, both
guarded; pass 2 on the revised commit: see Agents.

## UX-2226

BuildStream 2.8.2 and bwrap 0.9 installed here. A fresh build, a `--retry-failed` build and a retried workspace build,
each under two captures with different hooks, loaded the current capture's hook; the CAS never held either. The row
stays open on the capture line of Ruslan's run, which says whether its hook was the wheel's or compiled.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the breaker's three passes are one transcript, priced together by
`dev_track_cost.py`; the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-5 | medium | UX-2311, three passes | one High on main, two Meds and a Low of the fix's, all closed; pass 3 nothing new | 59k | 29 | 11.4 m | $1.04 |
| session | opus-5-5 | unknown | lane H | round closed; UX-2226 open on Ruslan's capture line | 350k | 150 | 110 m | $7.00 |
