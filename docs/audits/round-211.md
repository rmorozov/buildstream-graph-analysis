# Round 211 - the 0.7.0 cut: UX-1997 and UX-2004 closed, UX-1998..UX-2003 filed

Run on 2026-12-07 on `claude/project-thread-ylom4z`, base main `74211953`. Ruslan asked for a release cut from main,
not waiting on the CodSpeed x64 reading or more backlog rows. No closer ran: two rows, moved by the session.

```text
closed        UX-1997 (main's width-ceiling flake) UX-2004 (the cut, 0.7.0 breaking, 1333 → 1567)
filed         UX-1998 UX-1999 UX-2000 UX-2001 (walk seed 8); UX-2002 UX-2003 (main's cells)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## Main's cells

The last 14 first-parent merges before `74211953` read four load-sensitive guards red on one cell or another, none on
all four: the width ceiling's two siblings of `UX-1666` (`0d2dbe09`, `c2dfb202`, `5219b728`), now `UX-1997`, closed; the
minted pool's J4 stop window, 12.8 and 15.1 ms against a 10 ms tick (`5219b728`, `0943deea`), `UX-2002`; the anonymized
export's residue refusal (`1616ae28`), `UX-2003`; the leak example's EAGAIN, `UX-1996`. Each open one carries `**Flake:**`.

## The walk

Seed 8 on the candidate itself (`walk-seed-8.md`): no blocking finding; four filed and named in 0.7.0's head as
shipping open. Review 48 (marker 1545) was already past 0.6.3's marker 1333.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| general-purpose | sonnet-5-5 | high | walk seed 8, driving half | report; four filings | 115k | 24 | 2.8 m | $0.44 |
| session | opus-5-5 | unknown | the cut, UX-1997, six filings | round closed | 260k | 120 | 75 m | $7.50 |

## The tag

`TestEveryVersionedReleaseIsTagged` reds until `v0.7.0` names the cut commit; Ruslan allowed `BGA_SKIP_PUSH_GATE` for
those three clauses (2026-12-07 12:28 UTC) and tags it himself.
