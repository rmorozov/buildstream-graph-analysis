# Round 226 - the scenario lab: UX-2271..UX-2277 closed, UX-2270 left open

Run on 2026-12-19 on `close/226`, base `258e01210`. Seven build rows closed by the closer's recipe (guide §7a);
the design row stays open.

```text
closed        UX-2271 meter, UX-2272 payload, UX-2273 sensors and manifest, UX-2274 topology generator,
              UX-2275 lab driver with a cgroup per run, UX-2276 checkers, UX-2277 cost table (opt-in --acct)
filed         UX-2280..UX-2287 (UX-2278 and UX-2279 were filed with the route rows, 77d8d380e)
open          UX-2270 (design, see below), UX-2278, UX-2279 (deferred), UX-2280..UX-2282, UX-2283 (designed,
              not built), UX-2284..UX-2287
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The design gate

- UX-2270, Decision v1 to v4.3 (the `## Attacks` section, passes 1-6). New Highs per pass: 4, 2, 1, 1, 1, 1.
  Pass 6 was answered by v4.3 with no new route.
- The lab's re-shape, v4.4 (`decision-v4.4-lab.md`): a pid namespace per run. Rejected: it changes every
  instrument's pids. Pass 7 on v4.4: 3 new Highs.
- v4.5 (`decision-v4.5-lab.md`): a cgroup v2 per run in the host pid namespace, members treated as sloppy, not
  adversarial. Pass 8 on v4.5: 1 new High.
- v4.6 (`decision-v4.6-lab.md`): pass 9, 2 new Highs. v4.7 (`decision-v4.7-lab.md`) answers them, with no
  breaker pass on v4.7.
- Source notes: `/mnt/project-files/sim-lane-226/` (`attacks-pass1.md` to `attacks-pass9-v4.6.md`).

## Breaker record

The design passes are in the bullets above. Code passes on the round's head are in the Outcomes: UX-2271
(e7cefdea7, then 259207504), UX-2272 finding 4, UX-2273 findings 2, 3, 7, 9, 10 and the tracer's half of 11.
The per-pass High counts for code passes 1-7 are not written here until they are confirmed against the record.

## Session rulings

- `acct` is opt-in under `--acct`, a documented takeover of process accounting (UX-2277).
- Threat model: members of a lab cgroup are sloppy, not adversarial (v4.5); no per-run controller files (v4.7).

## Fact

`/proc/self/schedstat` does account on this container. A bare read shows `0 0 1` until
`clock_gettime(CLOCK_THREAD_CPUTIME_ID)` flushes the slice (commit `79858a7a9`).

## What stays open

- **UX-2270** stays open. Its Acceptance Test's literal conditions hold on the row's text: the Decision names
  Files, Guard, Mutation and Proof per route row, and `dev_breaker_due.py --design` reads it as `designed`
  (exit 0). But the row's Decision stops at v4.3 and its `## Attacks` at pass 6. The route the lab was built on
  (v4.5-v4.7) is not in the row, and v4.7 has no breaker pass.
- UX-2278 and UX-2279 are deferred. UX-2280..UX-2282 (replay, generator from a capture, blast radius) and
  UX-2284..UX-2287 are open. UX-2283 is designed, not built.

## Agents

Each run is a row in `docs/audits/agent-runs.md` (`UX-1908`); `—` is unknown: no transcript in the container,
and a model is read from the Decision or the agent's file, never guessed (`NO_TRANSCRIPT_WAIVER`).

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| implementer | sonnet-5-5 | high | UX-2271, UX-2272, UX-2273, UX-2274, UX-2275, UX-2276, UX-2277 first builds (seven runs, one row) | seven rows built and merged; UX-2275 and UX-2277 re-built as tracks A and B | — | — | — | — |
| verifier | sonnet-5-5 | high | UX-2271, UX-2272, UX-2273, UX-2274, UX-2275, UX-2276 verifier, first builds (one row; run count not given) | — | — | — | — | — |
| verifier | haiku-5-5 | high | UX-2271, UX-2272, UX-2273, UX-2274, UX-2275, UX-2276 blind verifier, first builds (one row; run count not given) | — | — | — | — | — |
| verifier | sonnet-5-5 | high | UX-2277 verify-2277-s | HOLD, then fixed | 63k | — | — | — |
| verifier | haiku-5-5 | high | UX-2277 verify-2277-h | pass | — | — | — | — |
| fix | — | — | fix 226a | — | — | — | — | — |
| fix | — | — | fix 226b | — | 162k | — | — | — |
| fix | — | — | fix 2277b | — | 208k | — | — | — |
| integrator | opus-5-5 | medium | integrator 226b | — | 248k | — | — | — |
| breaker | opus-5-5 | high | breaker passes 1-3 (tokens are pass 3's) | — | 144k | — | — | — |
| breaker | opus-5-5 | high | breaker pass 4 | — | 101k | — | — | — |
| architect | opus-5-5 | high | architect v4.4-v4.6 | — | 184k | — | — | — |
| breaker | opus-5-5 | high | design breakers on v4.4 | — | 129k | — | — | — |
| breaker | opus-5-5 | high | design breakers on v4.5 | — | 119k | — | — | — |
| breaker | opus-5-5 | high | design breakers on v4.6 | — | 112k | — | — | — |
| implementer | opus-5-5 | medium | UX-2275 track A, the re-build on a cgroup per run (1fc16efce) | merged; read by code breaker passes 5-7, no verifier pair | 341k | — | — | — |
| implementer | sonnet-5-5 | high | UX-2277 track B, the re-build on A's contract (3710e922d) | merged; read by code breaker passes 5-7, no verifier pair | 279k | — | — | — |
| breaker | opus-5-5 | high | breaker pass 5 | — | 174k | — | — | — |
| fix | — | — | fix pass 5 | — | 247k | — | — | — |
| breaker | opus-5-5 | high | breaker pass 6 | — | 89k | — | — | — |
| fix | — | — | fix pass 6 | — | 120k | — | — | — |
| breaker | opus-5-5 | high | breaker pass 7 | — | 62k | — | — | — |
| fix | — | — | fix pass 7 | — | 62k | — | — | — |
| architect | opus-5-5 | high | architect-2283 | — | 172k | — | — | — |
| breaker | opus-5-5 | high | UX-2283 design breaker 1 | — | — | — | — | — |
| breaker | opus-5-5 | high | UX-2283 design breaker 2 | — | 100k | — | — | — |
| breaker | opus-5-5 | high | UX-2283 design breaker 3 | — | 101k | — | — | — |
| session | opus-5-5 | — | round 226: the scenario lab lane's session | round 226 closed | — | — | — | — |
