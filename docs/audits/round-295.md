# Round 295 - a Python build's tools take their jobs from the pool (lane Y)

Run on 2026-12-24 on `claude/project-thread-3tkrey`, base main `f0105b946`, `5baf534a9` merged in. Ruslan chose this lane from the backlog overview.

```text
closed        UX-3064, a wheel's ninja and cargo join the pool
              UX-3161, a refused diagnose record fails no step
              UX-3184, `replace` hands no make an auth it cannot read
              UX-3201, the guide names the steps `redirect` breaks
              UX-3361, `replace` counts only a ninja wrapper it mounted (filed here)
filed, open   UX-3360, a shared build-root shares one make version
              UX-3362, a notparallel cargo element is widened by the pool
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

Only under `--jobserver`, which stays off by default. Real wheels, a real bwrap, 4 cores, one token beside the sandbox's own slot:

```text
at once          before   now
meson-python     6        2
maturin          4        2
setuptools-rust  4        2
```

Beside a sandbox make 4.3 on a host whose make is 4.3 too, the wheel runs as it did without the pool. No full `bst` build was run.

## Checks

- **Breaker**: a design pass, 15 attacks, then the code. First code pass: three new Highs, two of them about a width the element composes
  itself; one combination under `replace` cannot be served by any auth and is in the wrapper contract. Second and third pass: none; a line the
  third found lost in a refactor is back, with a guard.
- **Verifier**: five rows conform; it found three new lint findings the bare `ruff` on PATH had hidden, and seven behaviours with no guard. All
  answered.
- **Guard auditor**: 26 guards, none a proxy.
- **Mutations**: 35 of 35 red.

## Breaker Lows

- low · `tools/native_trace/bwrap_shim.py` · identity · fd 2 closed at start under the `fd` style: the FIFO opens as fd 2, so the sandbox's stderr lands in the pool as tokens; pre-existing · `exec 2>&-; shim` with `BST_TRACE_JOBSERVER_AUTH=fd`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-3064 | design pass, 15 attacks | 97k | 20 | 22.6 m | $1.07 |
| breaker | opus-5-6 | high | UX-3064 | three code passes: three new Highs, then none, none | 446k | 37 | 29.1 m | $3.77 |
| verifier | opus-5-6 | high | UX-3064 | five rows conform; two red gates and seven unguarded behaviours | 128k | 34 | 15.2 m | $1.45 |
| guard-auditor | haiku-5-5 | medium | UX-3064 | 26 guards, none a proxy | 79k | 19 | 3.3 m | $0.04 |
| session | opus-5-6 | unknown | UX-3064 | five rows closed, two filed | 588k | 127 | 59 m | $11.18 |
