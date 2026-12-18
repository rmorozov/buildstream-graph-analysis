# Round 216 - lane F: a libc-neutral prebuilt hook (UX-2018)

Run on 2026-12-11 on `claude/project-thread-42rndb`, base #408's head `20e83a3f` (main `a9a73860` plus the batch's
rows). Ruslan asked for cibuildwheel "or a better way" for relocatable prebuilt hooks; lane F of the jobserver batch.
No closer ran: two rows, moved by the session.

```text
closed        UX-2018 (one -nostdlib hook.so per architecture, tagged manylinux_2_17 + musllinux_1_1)
              UX-2120 (the touching sweep handed pytest the test file UX-2018 deletes: 0 items)
filed         UX-2120
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The route

Route B with A's containers: the preloads link no libc, so the sandbox's libc decides, never the host's. cibuildwheel
would have run with its two jobs (per-Python builds, auditwheel repair) switched off; the Decision names why.

## The breaker

One cheap pass on the Decision and the head together (Ruslan's lane rule, 2026-12-04). Its High would have shipped:
`libdl.so.2` first in `LD_PRELOAD` is musl's own libc, so every interposed call bypassed the hook while the exec rows
CI read still appeared. CI now reads an opened path through the hook on every image.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`).

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-5 | medium | brk2018, Decision and head | 1 High, 2 Mediums; answered | 56k | 35 | 3.8 m | $1.02 |
| session | opus-5-5 | — | UX-2018 lane F | built, pushed | 203k | 92 | 30.3 m | $6.21 |
