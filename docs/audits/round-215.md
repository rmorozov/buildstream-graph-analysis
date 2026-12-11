# Round 215 - lane D: confined hosts read capacity and busy the same way, and the doctor reads two more inputs

Run on 2026-12-11 on `claude/project-thread-qpnseo`, base main `ca6573be` (after #408). One of the jobserver batch's
lanes (plan: `backlog-overview-2026-12-08` section 5); the steward owns merge order. No closer ran: five rows, moved by
the session.

```text
closed        UX-1936 UX-1937 (one commit) UX-1938 UX-1944 UX-2014
filed         none
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The quota

Under a cgroup cpu quota below the affinity, `cpu_budget()` names that cgroup's usage file (`cpu.stat` on v2,
`cpuacct.usage` on a v1 `cpu,cpuacct` mount), and the controller reads busy there, scaled by capacity over the exact
quota. On the row's scenario main read `(3.0, busy_over, 0)` then the floor; the branch reads `(1.0, in_band, 1)` 3 of 3.
Ruslan's D3 (report-only backstop) holds: nothing here enforces through the cgroup.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | unknown | lane D, five rows | round closed | 230k | 95 | 60 m | $6.50 |
