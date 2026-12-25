# Round 319 - the next command where a measurement supports it, and a short JSON

Run on 2026-12-25 on `claude/project-thread-aixiqn`, on top of round 318. Ruslan chose three items of the analysis of 2026-12-25 for the next release.

```text
closed        UX-3705 (short JSON, `--schema` in help), UX-3706 (`compare` leads to `cutoff`, `analyze` to a pool trial),
              UX-3707 (`AGENTS.md` for an agent that uses bga), UX-3710 (the small tier is under half its bound)
filed         UX-3705..UX-3707, UX-3710, all closed here
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What was measured

- **The pool trial was followed once.** On `examples/11-serial-giant`, 4 cores, `analyze` proposed a capture under `--jobserver auto`, and that build took
  11.0 s against 14.2 s. One pair.
- **The analysis was wrong on one point.** It named an oversubscribed build as the case for a pool. The readings in `docs/guides/jobserver.md` say that
  the pool pays where cores are idle, so the step asks for idle cores.
- **The short document** of an 11-element run is 23 KB against 136 KB.

## Checks

- **Verifier**: held all three rows, right on each. It found a document that pointed at a list it left out, a pool offered to an element whose kind never
  joins one, seven conditions that no test held, and a block for agents whose last step `compare` refuses.
- **Codex**: two findings on the new steps, both fixed (UX-3706): cores that the sandboxes' file view held were called idle, and a damaged record read a cache.
- **Mutations**: each condition of the two new steps, each part of the short document and each command of the block, every one red.
- **Not measured**: whether an agent does better with the block in `AGENTS.md`.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3705, UX-3706, UX-3707 | HOLD on three, right on each: one High on the pasted block, all fixed | 921k | 59 | 55.2 m | $3.32 |
| session | opus-5-6 | - | UX-3705, UX-3706, UX-3707, UX-3710 | built, corrected, closed; the last fixes of round 318 included | 921k | 368 | 259.2 m | $23.85 |
