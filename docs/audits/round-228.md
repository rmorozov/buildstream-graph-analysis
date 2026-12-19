# Round 228 - lane W, the jobserver wrapper rows: UX-2062, UX-2011, UX-2065 closed, UX-2063 held

Run on 2026-12-18 on `claude/project-thread-yhivzd`, base main `3f39e7b10`. Ruslan took the recommended lanes of the
2026-12-18 backlog overview; lane W is this round (H and Q are 229 and 230). `D2` (`UX-2062` report-only) is
unanswered, so report-only is the reversible default taken. No closer ran: three rows, moved by the session.

```text
closed        UX-2065 (a relay whose sub-pool cannot open closes its pipe) UX-2062 (a make below a stripped MAKEFLAGS
              is named, bare -j included) UX-2011 (report-only: a /proc-less middle's inner makes are named)
held          UX-2063 (a gated make's pool on a closed stdio): four answers, four breaker Highs; open, with the record
filed         UX-2290 (relayed 4.2.1/4.3 with fds 1+2 closed under -O segfault), UX-2291..UX-2296 (the breaker)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The breaker

`dev_breaker_due.py` named `jsgate.c`, `token.c` and `pool_escapes.py`. Pass 1 on `662c5c0f0` found one new High:
`UX-2063`'s first answer, the relay offering its pair whenever a stdio is closed, put every relayed plain-line make
with a stdio closed on `-2,-2`, where its `-j8` minted (peak 12, base 4), to fix one `+`-line `-Orecurse` cell. The
answer `0eb6d7bb7` reverts it and files that cell as `UX-2291`; a relative dead word read after `make -C` (Medium,
new) was made unsure. Three pre-existing fill findings are `UX-2292`..`UX-2294`. Pass 2 on `0eb6d7bb7` held the relay
revert (70 cells) and found a second new High: a relative dead word ahead of the live one got no fill, 27 of 36 cells
peak 9-12. Two passes with a High sent the row to the architect (`UX-1905`), whose Decision `ca78852a9` lands: the
fill reads only the word make opens, the last in make's order, and a `RESOLVE_NO_MAGICLINKS` walk decides the undo
(guard 67, eight mutations red, 1330 jsgate-touching tests green). Pass 3 on `ca78852a9` found two new Highs: which
word is make's last is getopt's (`-o X`, `-I X`, the first-word rule, a newline inside a word), so a swallowed live
word hid `/dev/stdout` and 4.4.1 spun (1.42 s CPU). `bfb722356` walks every absolute auth word instead (guard 61, nine
mutations red); `UX-2292` reopens, and pass 3's two pre-existing cells are `UX-2295` and `UX-2296`. Pass 4 on
`bfb722356` found a new High again: a live vault behind `/proc/<pid>/fd`, or a `-- X=fifo:/dev/stdout`
variable, undid the fill and 4.2.1/4.3 peaked 12. The gated half goes back to `main`'s jsgate and `UX-2063` reopens,
its Notes the design input (Ruslan's call on the card; holding was the default taken). The relay cells stay as the
guard of the first answer's revert, and the recipe cells as `UX-2293`'s.

The contradiction under all four passes: jsgate must guess what make will open before make has parsed anything.
Each answer that guessed more precisely (pair offer, relative unsure, last word) opened a new hole; the answer that
guessed least still over-undid. Resolution: decide at make's own `open()` of its auth path, where jsgate already
runs, not before `main`.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); the session's own is an estimate.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-5 | high | pass 1, merged head `662c5c0f0` | 1 High new, 1 Medium new, 3 Medium pre-existing | 137k | 56 | 13.3 m | $3.40 |
| breaker | opus-5-5 | medium | pass 2, `0eb6d7bb7` | 1 High new (relative dead words) | 54k | 18 | 6.1 m | $1.35 |
| architect | opus-5-5 | medium | UX-2063 Decision after two Highs | last-word route, prototype 36/36 | 108k | 41 | 19.5 m | $2.70 |
| breaker | opus-5-5 | medium | pass 3, `ca78852a9` | 2 High new (getopt and tokenizer), 2 High pre-existing | 49k | 13 | 4.4 m | $1.25 |
| breaker | opus-5-5 | medium | pass 4, `bfb722356` | 1 High new (over-undo), 1 Medium new | 51k | 14 | 4.4 m | $1.30 |
| session | opus-5-5 | unknown | lane W: three rows, UX-2063 held, seven filings | round closed | 400k | 220 | 240 m | $9.00 |
