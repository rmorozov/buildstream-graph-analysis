# Round 265 - every analysis command ends in a step that runs

Run on 2026-12-23 on `claude/project-thread-odkxjm`, base round 264's head `567443f65`. The six rows change what `bga blast`, `whatif`,
`correlate`, `sweep`, `floors` and `compare` print after their answer, so the merge waits for Ruslan's yes.

```text
closed        UX-2900, UX-2901, UX-2902, UX-2903, UX-2904, UX-2905
filed         UX-2906 (Not Started, still open), UX-2907 (Low), UX-2908 (Low)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What changed for users

Every analysis command now ends in a `Next:` block whose steps run. `blast` names what fixing an element rebuilds and how
often; `whatif` ends by asking what the fix rebuilds; `correlate` ends by pricing its top element; `sweep` and `floors`
end in the builders value to try; `compare` ends in a step chosen by its verdict. A guard runs every printed step on its
fixture. UX-2906 carries the same steps into the JSON outputs and stays open.

## The verifier holds and their fixes

- `sweep` advised builders against its own memory-bound recommendation; fixed.
- `compare` named the largest raw grower instead of the largest residual; fixed.
- A `correlate` step with a relative report path failed from outside the project; fixed.
- Seven guard gaps closed.

Filed by the verifiers, not fixed here: a uniform slowdown names a blast step on noise (UX-2908), and a sibling
`plane2.json` holding a JSON list crashes `analyze` and `compare` (UX-2907).

## The incident

The guard's git fixture inherited `GIT_DIR` under `git rebase --exec` and set `core.bare=true` on the shared checkout for
about 30 seconds. Fixed in UX-2901's guard; proven with a fake `GIT_DIR`.

## The deviations

- No baseline step: a printed `bga baseline` needs a remote that publishes captures, which a printed line cannot know.
- Nothing outside a store: `sweep` and `floors` print no step there, because their knee and Builders lines already carry the number and a capture step needs recorded targets.
- Snapshot steps are parsed, not run.

## The gates

- `dev_close_task.py --check`: 0 problems over 11 properties, 2056 backlog rows.
- `make lint`: clean (ruff and PyMarkdown).
- `dev_sizes.py --check`: 230 files measured, none above the cell.
- `tests/unit/test_the_register_is_terse.py` and `tests/unit/test_a_run_row_carries_its_model_and_cost.py`: green.
- `tests/unit/test_a_run_is_priced.py`: green with `runs/round-265.md`.

## Agents

Rows in [`runs/round-265.md`](runs/round-265.md); the implementer and verifier rows each sum a first pass and a fix pass.
Five rows, $22.68 in all; the session's row is the whole thread's transcript, design work since 2026-12-19 included.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-5 | — | UX-2900..2905 | 6 rows closed | 975k | 102 | 95 m | $12.33 |
| implementer | sonnet-5-6 | high | UX-2900..2905 | done after one fix pass | 1983k | 129 | 95 m | $8.94 |
| verifier | sonnet-5-6 | high | UX-2900..2905 | 2 holds, then pass | 274k | 41 | 12 m | $1.35 |
| verifier (blind) | haiku-5-5 | high | UX-2900..2905 | holds were declared deviations | 71k | 29 | 3 m | $0.03 |
| closer | haiku-5-5 | medium | close | filings | 61k | 25 | 6 m | $0.03 |
