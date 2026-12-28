# Round 242 - lane U: safe on the user's host

Run on 2026-12-22 on `claude/project-thread-s1reax`, base main `64df99f03`, then `aec7dad24` (PR 453) merged in. The rows are
section 3 of the robustness read: `UX-2500` fixed three host assumptions, and nothing looked for the fourth.

```text
closed        UX-2550 (every shipped program runs as a stranger under strace)
              UX-2551 (a host that cannot run it is told before the run)
              UX-2231 (a refused capture keeps nothing), UX-2060 (MAKE_TMPDIR a module), UX-1953 (a refused namespace is red)
              UX-2555 (a timed kill waits for its target)
filed         UX-2550, UX-2551, UX-2552, UX-2553, UX-2554, UX-2555
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

The strace guard found two defects no row had: `bga jobserver doctor`'s traceback on a noexec temp dir, and a directory
the owner's token leg left behind. With real BuildStream 2.8.2 and a noexec `/tmp`, a planted BuildStream cache survived the
reading and the arms.

Two verifiers then found the guard short of its own claim: two modes never ran, seven programs stopped before their work,
and the watch could be walked around six ways. They also found the new check refusing a working host reached through a
symlink. All fixed; 21 more breakages, each red.

The guard audit: 9 of 12 guards can fail on their defect; the other three run a narrower thing than they name. The widest
is `UX-2553`: 14 programs that only read end at a no-data verdict in the guard. Its look at the allowances found `UX-2554`:
`bga wrap` over a script on a noexec `/tmp` builds everything, then says no build ran.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| implementer | sonnet-5-6 | high | UX-2231 | refused capture keeps nothing; UX-2552 found | 94k | 25 | 408.7 m | $0.61 |
| implementer | sonnet-5-6 | high | UX-2060, UX-1953 | MAKE_TMPDIR a module; a refused namespace is red | 567k | 70 | 452.6 m | $2.79 |
| verifier | sonnet-5-6 | high | UX-2550, UX-2551, UX-2231 | 8 findings, 4 High | 272k | 33 | 52.5 m | $1.32 |
| verifier (blind) | haiku-5-5 | high | UX-2550, UX-2551, UX-2231 | a red cell in the guard; one surviving mutation | 291k | 49 | 52.1 m | $0.20 |
| verifier | sonnet-5-6 | high | UX-2060, UX-1953 | both hold; the census guard never ran under xdist | 181k | 27 | 57 m | $0.89 |
| guard-auditor | haiku-5-5 | high | UX-2550, UX-2551, UX-2231, UX-2060, UX-1953 | 3 of 12 guards narrower than their name; UX-2553 filed | 178k | 52 | 29.6 m | $0.46 |

## Breaker

`dev_breaker_due.py --base origin/main`: not due.
