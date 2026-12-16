# Round 222 - the BuildStream runtime-patch MVP (PR #423)

Run on 2026-12-15 on `claude/project-thread-k8wn7y`. Closed by the closer (fixing guide §7a, steps 1-6) from the session's
brief: three rows moved, each already carrying its Outcome (UX-2210 got a short one); the rows moved with
`dev_close_task.py --move --note-file`.

```text
closed        UX-2210 (design: Decision v2.1), UX-2212 (--bst-patch launcher), UX-2213 (patched scheduler hook), UX-2224 (the small-file picker skips a bst-gated file)
open          UX-2211 (the patched seed landed, merge d6e50eb8f; the unpatched half, admission from the vault, remains),
              UX-2217 (the guide's owner recipe landed in 8070739c5; its Required Fix's remainder stays open)
filed         UX-2220, UX-2221, UX-2222, UX-2223 (the merged-head breaker's two Mediums and two Lows, in aa6a347f4)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The rows

- `UX-2210`: the lane's design. Decision v2.1 (`0b7543d5a`) after three breaker runs: pass 1 one High, answered in v2;
  pass 2 zero High (2 Medium, 5 Low, folded in v2.1); the merged-head breaker zero High, 2 Medium and 2 Low filed.
- `UX-2212`: `bst` runs through a launcher that hashes the 29 hooked sources and refuses any BuildStream outside 2.8.0-2.8.2
  (merge `3ac9a6ca9`); a verifier HOLD on unguarded check-mode preflight and tracer seam, closed in a fixup.
- `UX-2213`: a patched builder past the first holds one vault token (merge `e32da0727`); the verifier held once on one
  unguarded Route line, closed in a fixup (`80e9da027`).
- `UX-2211` stays open: its MVP slice (patched seed `max(0, capped_width-1)`, merge `d6e50eb8f`) landed; a verifier HOLD on
  a push-check guard line naming a not-yet-written file was fixed in `98c5d2718`.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); effort from each transcript's `.meta.json`. The session's effort is
not recorded in its transcript. Not in the transcript set, so not in this table: the second architect, the breaker's pass 1
(the 1 High), and any blind Haiku verifier. The closer's own row is appended by the session after the closer returns.
The web-fetch run is not in the brief's list; it is the round's one researcher read (`UX-1908`).

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2210 | Decision v1-v2.1 | 659k | 84 | 48 m | $7.71 |
| breaker | opus-5-5 | high | UX-2210 design pass 2 | 0 High; 2 Medium, 5 Low | 477k | 93 | 30.8 m | $7.81 |
| breaker | opus-5-5 | high | UX-2210 merged head | 0 High; 2 Medium, 2 Low filed | 193k | 106 | 21.2 m | $4.94 |
| implementer | sonnet-5-5 | high | UX-2211 | MVP slice, merge `d6e50eb8f` | 374k | 48 | 50.4 m | $1.48 |
| implementer | sonnet-5-5 | high | UX-2212 | launcher, merge `3ac9a6ca9` | 2586k | 155 | 133.6 m | $10.68 |
| implementer | opus-5-5 | medium | UX-2213 | scheduler hook, merge `e32da0727` | 508k | 189 | 111.7 m | $14.41 |
| verifier | sonnet-5-5 | high | UX-2211 | HOLD (one High, a guard line) | 66k | 28 | 10 m | $0.45 |
| verifier | sonnet-5-5 | high | UX-2212 | HOLD (2 Medium, Lows) | 113k | 46 | 11.7 m | $1.03 |
| verifier | opus-5-5 | high | UX-2213 | HOLD (narrow, one Route line) | 255k | 69 | 31.2 m | $3.83 |
| integrator | opus-5-5 | high | UX-2212, UX-2211 | three tracks merged, UX-2213 over an open red | 307k | 65 | 56.4 m | $2.59 |
| web-fetch | haiku-5-5 | - | BuildStream issue 1968 | report: open, no linked PRs | 18k | 4 | 0.3 m | $0.00 |
| session | opus-5-5 | unknown | UX-2210..UX-2217 | rows 2210, 2212, 2213 closed | 413k | 175 | 337.9 m | $11.51 |

## Next round

- The unpatched half of `UX-2211`: admission draws the element's implicit slot from the one vault in unpatched runs.
- `UX-2220`..`UX-2223`: the merged-head breaker's filed rows (a dead bst's refund; the pool controller withdrawing a token
  the scheduler holds; the ledger's scheduler-to-element join; the patched capture's run context).
- `UX-2217`: whatever its Required Fix still lists after the owner recipe and the protocol actor.
