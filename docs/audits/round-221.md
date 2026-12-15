# Round 221 - junctioned targets

Run on 2026-12-15 on `claude/project-thread-bl3rya`. Closed by the closer (fixing guide §7a, steps 1-6) from the session's
brief: four rows, each already carrying its Outcome; the rows moved with `dev_close_task.py --move`.

```text
closed        UX-2186 (extract's qualified target), UX-2187 (junctioned jobserver decisions keep their project),
              UX-2188 (short names with junctioned namesakes), UX-2189 (one Junctions section)
filed         UX-2190, UX-2191, UX-2192 (the Next round list below)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The rows

- `UX-2186`: `bga extract` reads a bare log's Pipeline block for the qualified target; `--target` resolves a name two
  projects ship.
- `UX-2187`: decision rows are keyed by build directory to the full name; annotations force only their own project's
  element; held tokens are credited to one element or withheld. Three breaker passes on the design (2 High, 2 High,
  0 High); the code breaker found 1 High, then 2 Medium and 3 Low in passes 2-5, then clean twice.
- `UX-2188`: `blast` and `whatif` name a top-level name's junctioned namesakes (`namesakes` key).
- `UX-2189`: real-project.md `## Working with junctions` states three rules and ten rows; jobserver.md's annotation claim
  is qualified.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`); effort from each transcript's `.meta.json`; the session's effort is
not recorded in its transcript.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2187 | Decision v1-v3 + amendments | 257k | 34 | 23.3 m | $2.46 |
| breaker | opus-5-5 | high | UX-2187 design | 3 passes: 2 High, 2 High, 0 High | 180k | 85 | 21.9 m | $4.41 |
| implementer | sonnet-5-5 | high | UX-2187 | 39 tests, 22 mutations red | 595k | 131 | 42.2 m | $5.02 |
| verifier | sonnet-5-5 | high | UX-2187 | 2 holds, 5 nits; 5 wiring mutations survived | 343k | 65 | 41.8 m | $1.69 |
| breaker | opus-5-5 | high | UX-2187 code pass 1 | 1 High 2 Medium 2 Low (F1-F5) | 240k | 86 | 25.5 m | $3.88 |
| breaker | opus-5-5 | medium | UX-2187 code passes 2-5 | 2 Medium, 3 Low, then clean twice | 123k | 46 | 19.9 m | $1.52 |
| session | opus-5-5 | unknown | UX-2186..2189 | 4 rows closed | 544k | 265 | 134.1 m | $16.90 |

## Next round

- The Broker, proxy FIFOs, `_make_probe_cache_path` and admission waits are still keyed by short element spelling (out of
  UX-2187's row): `UX-2190`.
- A capture's `report_block` `held_invocations` dict literal on the main path is read by no guard: `UX-2191`.
- `qualified: false` captures (no roots) say nothing about crediting by short spelling: `UX-2192`.
