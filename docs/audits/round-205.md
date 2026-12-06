# Round 205 - the harness lane: UX-1539, UX-1540, UX-1644, UX-1647 closed; UX-1880..UX-1884 filed

Run on 2026-12-05 on `claude/project-thread-szp0d3`, base `origin/main` 973fd4d6, HEAD 56d7002f7. One lane of
round 205; rounds 202, 203 and 204 are parallel lanes on other branches and have no document here. The gate
(`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1539 UX-1540 UX-1644 UX-1647 (four rows; moved in closed/0012.md before this close)
filed         UX-1880 UX-1881 (token loss, SIGINT after a stop drain read) UX-1882 UX-1883 UX-1884 (harness gaps)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1539`: the harness sweep, `python3 -m tests.jobserver_harness FIRST LAST`, exits 1 on a red seed and prints the
  rows it keeps out by signature. 0 red of 3000 seeds; 12 red with `UX-1721`'s exclusion released.
- `UX-1540`: of five named jobserver tests, one reddened under load: `test_a_relays_refused_row_keeps_its_wait_running`,
  1 of 25 runs at load 10.6. The test's wait floor now reads the clock before the rmdir. 0 of 50 after. The old bound
  put back reddens 9 of 100 runs.
- `UX-1644`: the harness interrupts after a read or write has returned, and faults `requests.jsonl`. Over seeds 0-999:
  211 stop-interrupt-after landings and 225 truncate-requests landings. Removing the new route reddens the pins; the
  two finds are filed as `UX-1880` and `UX-1881`.
- `UX-1647`: an erased acquire is signed `UX-1642` only when a tail on the same inode has an offset at or past the
  row's end byte, not when the holder key matches. 4 guard tests pass; 0 red of 1000 seeds. Both mutations redden.

## Filed

- `UX-1880`, `UX-1881`: a SIGINT landing after admission's stop drain read, and after the broker's, loses the tokens
  that read returned. Each pinned and kept out by its signature.
- `UX-1882`: the after-write interrupt and the open-site requests fault have no guard that reds when removed. After-writes
  land rarely (0 of 12 write-site interrupts over seeds 0-999).
- `UX-1883`: a before-write interrupt still lands inside `_send_home`, where production defers the signal past the booking.
- `UX-1884`: a requests regrow carries fillers only, never a real request row past the reader's offset.

## Deviations

- `UX-1647`: the Acceptance Test asked for `UX-1643`'s Violation; with `UX-1643` closed no schedule raises it, so the
  guard pins the signature instead.
- `UX-1644`: the new draws come from a second `Random` per walk, so seeds that none of them land in replay unchanged;
  no after-interrupt inside `_send_home` (the stop runs on another thread); `_readable` reads withdraw rows by text,
  since a truncate or rotate breaks the index.
- `UX-1540`: three named tests never reddened in 50 loaded runs and are left; the same `held`-after-write shape in
  sibling bounds was not edited, since none reddened in a loop.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| implementer | opus | high | `UX-1644` | closed; `UX-1880`, `UX-1881` filed | 234,724 | unknown | 2,881 s |
| implementer | sonnet | high | `UX-1540` | closed; 1 of 25 loaded runs red, 0 of 50 after | 74,773 | unknown | 3,657 s |
| verifier | sonnet | high | `UX-1644`, `UX-1647`, `UX-1539` | `UX-1882`..`UX-1884` filed among the review's finds | 89,040 | unknown | 1,255 s |
| breaker | sonnet | medium | round 205 review | findings filed with the verifier's, see `UX-1644`'s Outcome | 68,360 | unknown | 237 s |
| verifier | haiku | high | `UX-1540` | held with notes; the relay restart mutant red 3 of 3 | 70,870 | 19 | 210 s |
| closer | haiku | medium | round 205 close | rows moved before it; ledger rows, this document | 83,478 | 40 | 594 s |

