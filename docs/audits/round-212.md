# Round 212 - lane A of the jobserver batch: main's three load reds and the builders default

Run on 2026-12-11 on `claude/project-thread-8npf10`, base #408's head `20e83a3fe` (the rows live there), main
`a9a738609` beneath it. Lane A of the batch in `backlog-overview-2026-12-08` §5; the steward thread owns merge order.
No closer ran: six rows, moved by the session.

```text
closed        UX-2002 UX-1996 UX-2010 (main's load reds) UX-2006 UX-2008 UX-2015 (builders and the late-peak leg)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## Main's cells

- `UX-2002`: J4 subtracts the run-queue seconds of every thread in the driver's tree (`/proc/<tid>/schedstat`),
  a traced relay's own included when it is reaped inside the window. A sleeping probe beside the cell read 0.3 ms
  where the window overshot 8.6 ms, so the probe was not the share; the tree's run queue was.
- `UX-1996`: the stub sandbox waits for a pool byte instead of reading once.
- `UX-2010`: a CDP error reply rejects naming itself; the settle loop reads a lost context again.

## The builders default

- `UX-2006`: `safe_builder_cap` floors at two ready chains; `graviton_arms.sh` calls it.
- `UX-2015`: `builders-starve-chain`, one line in correlate and in analyze's builders block.
- `UX-2008`: the late peak cannot be sized past ~4.5x at -O0 (measured in its Outcome); the leg checks K 3.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate. No subagent ran: six small
rows in one context, with mutations and load runs in place of the verifier pass.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | medium | lane A, six rows | round closed | 300k | 130 | 110 m | $9.00 |
