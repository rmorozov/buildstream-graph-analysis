# Round 224 - lane P, "the patched pool is safe": UX-2199, UX-2200, UX-2201, UX-2217, UX-2220, UX-2222, UX-2223, UX-2252 closed

Run on 2026-12-18 on `claude/project-thread-wvokvd`, HEAD `09d2e1b2f` before the close commit. The rows were moved by their
own commits; the close is the closer's: derived counts printed, ledger rows, this document.

```text
closed        UX-2199 UX-2200 UX-2201 UX-2217 UX-2220 UX-2222 UX-2223 UX-2225 UX-2252
filed         UX-2230 (filed by the UX-2223 track), UX-2231 (a refused patched snapshot names the version it disproved),
              UX-2232..UX-2234 (the keeper-death breaker: 1 Med, 2 Low; filed on `573efafdc`), and a note on UX-2230 (`eb03f8948`)
index         derived: `dev_close_task.py --counts` (printed, not committed): 1828 scenarios, 197 open, 1631 closed
```

## The gates

- **Breaker**: the merged head read 0 High, 1 Med fixed in `UX-2220`, 1 Low filed as `UX-2231`. A later breaker on the
  keeper-death fix read 0 High, 1 Med and 2 Low, filed as `UX-2232`..`UX-2234`.
- **Verifiers**: each implementer track had a sonnet verifier and a blind haiku verifier; `UX-2220` had an opus verifier
  as well. Holds were answered by a fix track before the merge.
- **Real buildbox**: not run in the container. `UX-2220` adds a CI step (bst-examples: kill -9 the patched bst mid-build);
  its first live reading is CI's.

## Scope notes

- Filings `UX-2230`..`UX-2234` were read by a blind haiku verifier (`UX-2217` pass; `UX-2230`, `UX-2231` filings hold).
- `UX-2252` narrows the stock `auto` ceiling to usable CPUs; the seed formula is unchanged.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`), tokens and cost derived from the transcripts by `dev_track_cost.py --ledger`.
The session's own row is measured, not estimated; `effort` is what the run list gave.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2220 design v1+v2 | Decision v2.1 design | 371k | 73 | 60.2 m | $5.40 |
| architect | opus-5-5 | high | shape six rows | six shapes | 122k | 50 | 28.9 m | $2.20 |
| breaker | opus-5-5 | high | design pass, four small rows | pass | 124k | 73 | 37.5 m | $2.63 |
| breaker | opus-5-5 | high | UX-2220 design pass 1 | attacks filed to design | 159k | 57 | 54 m | $3.52 |
| breaker | opus-5-5 | high | UX-2220 design pass 2 | pass | 155k | 42 | 74.3 m | $3.04 |
| implementer | sonnet-5-5 | high | UX-2201 snapshot bst | UX-2201 patch | 59k | 41 | 51.6 m | $0.47 |
| verifier | sonnet-5-5 | high | UX-2201 | pass | 31k | 10 | 43 m | $0.14 |
| verifier | haiku-5-5 | high | UX-2201 (blind) | pass | 43k | 16 | 40.7 m | $0.02 |
| implementer | sonnet-5-5 | high | UX-2199 + UX-2200 refusals | patch | 119k | 75 | 75.2 m | $1.43 |
| implementer | sonnet-5-5 | high | UX-2222 ledger join | patch | 199k | 43 | 76.1 m | $1.02 |
| verifier | sonnet-5-5 | high | UX-2199/2200/2222 | holds | 74k | 43 | 100.8 m | $0.58 |
| verifier | haiku-5-5 | high | UX-2199/2200/2222 (blind) | holds | 73k | 40 | 82.4 m | $0.04 |
| implementer | sonnet-5-5 | high | UX-2199/2200 verifier fixes | fixes | 65k | 43 | 113.3 m | $0.57 |
| implementer | sonnet-5-5 | high | UX-2252 usable ceiling | patch | 96k | 27 | 110.6 m | $0.47 |
| implementer | sonnet-5-5 | high | UX-2223 run context (+UX-2230) | patch | 153k | 96 | 149.6 m | $1.96 |
| verifier | sonnet-5-5 | high | UX-2252/2223 | holds | 63k | 24 | 157.1 m | $0.38 |
| verifier | haiku-5-5 | high | UX-2252/2223 (blind) | holds | 62k | 20 | 154.5 m | $0.03 |
| implementer | opus-5-5 | medium | UX-2220 keeper | patch | 2378k | 164 | 181.2 m | $22.52 |
| verifier | opus-5-5 | high | UX-2220 | holds | 141k | 48 | 199.6 m | $2.53 |
| verifier | haiku-5-5 | high | UX-2220 (blind) | holds | 108k | 27 | 195.2 m | $0.09 |
| implementer | opus-5-5 | medium | UX-2220 verifier-hold fixes | fixes | 142k | 93 | 227.8 m | $3.52 |
| implementer | sonnet-5-5 | high | UX-2217 docs | patch | 44k | 15 | 187.7 m | $0.22 |
| breaker | opus-5-5 | high | merged head | 0 High; 1 Med fixed; 1 Low filed UX-2231 | 147k | 44 | 240.5 m | $2.78 |
| implementer | opus-5-5 | medium | UX-2220 breaker fix + UX-2231 filing | fix | 63k | 37 | 255.7 m | $0.95 |
| breaker | opus-5-5 | high | keeper-death fix | 0 High; 1 Med + 2 Low filed UX-2232..UX-2234 | 31k | 10 | 258.5 m | $0.42 |
| session | opus-5-5 | unknown | lane P, round 224 | round 224 closed | 279k | 150 | 242.1 m | $8.16 |
| verifier | haiku-5-5 | high | UX-2217/UX-2230/UX-2231 filings | 64k | 26 | 272.2 m | $0.03 | UX-2217 pass; UX-2230, UX-2231 filings hold |
| closer | haiku-5-5 | medium | round 224 close, steps 1-6 | closed; --check run | 59k | 25 | 260.4 m | $0.02 |

The closer row is measured at its last write before the close commit; the figure moves with the run.
