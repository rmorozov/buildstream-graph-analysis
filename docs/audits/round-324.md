# Round 324 - what was proposed and never filed

Run on 2026-12-26 on `claude/project-thread-oytgxu`, base main `415f9cee5`. Ruslan asked for the bugs and tasks that had been proposed and never filed, to drop
each or file it, and chose: file the 11 recommended, keep the rest to judge again. Documents only; no code moved, and the session worked alone.

```text
closed        none
filed         UX-3740..UX-3750; UX-3751 and UX-3752, his remarks on the list; UX-3753, UX-3754 unused
sightings     a second one written into UX-3667 and into UX-3295
kept          docs/backlog/parked.md, the ideas not filed, each with when to look again
```

## How the list was made

Read: the project's notes and hand-over files, the round and retro documents, the audits, and the 182 breaker Low lines. Each candidate was looked up in the open and
the closed rows. Eleven groups noted as "not filed" had a row by then and were left out. One bug was reproduced (`UX-3740`); of `UX-3741` the two functions were
called and no real build was run; `UX-3752` joins nine
breaker Lows, one seen again; the other ten are gaps read in the tree.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-3740 | thirteen rows filed, the rest kept in `parked.md` | 586k | 155 | 35.5 m | $7.52 |
