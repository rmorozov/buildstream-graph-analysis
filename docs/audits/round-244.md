# Round 244 - what early cutoff would have saved between two builds (UX-1807)

Run on 2026-12-22 on `claude/project-thread-bl6gul`, base main `400aa292e`. Ruslan picked four open design rows to run
beside lanes B and T; this is UX-1807. One product row, designed and built by the session, with a verifier pair on it.

```text
closed        UX-1807 (`bga cutoff`, `cutoff/v1`), UX-2590 (`--artifact-weights` found no artifact on a real capture)
filed         UX-2590, UX-2591 (example 07 does not build), UX-2592 (the anonymized export refuses a current capture)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

Three real builds of `examples/07-declared-vs-used-dependencies` on BuildStream 2.8.2, one cache, this container. A
comment re-keyed five elements and changed no byte: an ideal cutoff skips four, 1.1 s of 1.1 s. A changed return value
re-keyed the same five; the two that stage only unchanged output are skipped. No freedesktop-sdk pair is read: its cache
does not hold two builds for long.

## The gates

- **Design**: taken by the session in UX-1807's Decision, not the architect; not a systems lane, so no breaker.
- **Verifiers**: the sonnet one held on a false saving under an unmoved key and on two false sentences; the blind Haiku
  one on two record-keeping fields. Each is fixed and guarded, and the task files say how.
- **Mutations**: 26 on UX-1807 and 3 on UX-2590, each red.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-1807, UX-2590 | HOLD: a false saving, two false sentences, six guard gaps (fixed) | 105k | 19 | 3.7 m | $0.67 |
| verifier | haiku-5-5 | high | UX-1807, UX-2590 | blind HOLD: two header fields (fixed) | 161k | 52 | 7.8 m | $0.37 |
| session | opus-5-6 | unknown | UX-1807, UX-2590 | designed, built, measured, closed | 526k | 105 | 33.2 m | $9.23 |
