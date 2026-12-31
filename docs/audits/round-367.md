# Round 367 - advice that cannot mislead the pilot

Run on 2026-12-30 on `claude/project-thread-zxc0o5`, base main `f3c564b37`. Five findings of the 0.11.0 walk and of the first whole project,
each a sentence that a team could act on and be wrong.

```text
closed        UX-4344, UX-4342 (Medium); UX-4343, UX-4465, UX-4466 (Low)
filed         UX-4580 (Low)
unused        UX-4581 to UX-4599
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What changed

- **A dependency that a static program may have read is not called never read** (`UX-4344`). The capture knows how much CPU no record holds; from 0.25 s
  on, or 5% and over 50 ms, the pair is under `skipped` with the figure. On the three real captures all 37 candidates stay.
- **A class of builds under 30 s is not called ready to enforce** (`UX-4342`). No verdict changes.
- **Nine messages say what is so** (`UX-4343`); the pilot kit says which gate decided and comments on the first build of a class.
- **One line of 11,451 characters is 222** (`UX-4465`), and **no probe folder is a source subtree** (`UX-4466`): 347 of 419 elements named one.

## Checks

- Real builds under BuildStream 2.8.2: the two static-program elements before and after, with the spine off and on; the pilot kit on 13 builds.
- A real meson project, traced by the hook and folded with and without the new rule.
- 26 mutations, each alone, all red; they are in the tasks' Outcomes.
- A breaker on the tracer's change found three Mediums. Two are fixed: with the spine on for some elements the others were not checked, and 5% alone
  took the true candidate of a build of 0.3 s. The third is older and is in `UX-4580`: a process that nobody waits for hides the unseen CPU.
- Its Lows: a `*.dir` folder above a cmake probe hid it (fixed); a log without `inv=` loses every candidate, which is meant; a TERM just after the
  bundle is kept leaves the kit's work folder, as before.
- A verifier held `UX-4344` on the first of the breaker's findings and `UX-4343` on a sentence that promised a failure where a gate can pass. Both are
  fixed, with five smaller wordings.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| session | opus-5-6 | - | UX-4342 to UX-4344, UX-4465, UX-4466 | five rows closed, one filed | 558k | 123 | 45.6 m | $9.74 |
| verifier | sonnet-5-6 | - | the five rows | two held, seven smaller findings; all answered | 176k | 49 | 14.1 m | $1.22 |
| breaker | opus-5-6 | - | UX-4344, UX-4466, the pilot kit | three Mediums, three Lows; two Mediums and one Low fixed | 129k | 27 | 5.0 m | $1.37 |
