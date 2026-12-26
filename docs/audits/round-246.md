# Round 246 - UX-2440 designed: the sandbox daemons' CPU, read directly and with its miss stated

Run on 2026-12-22 on `claude/project-thread-iswo1e`, base main `400aa292e`. Ruslan chose this row as design only, on the
project card (09:34Z): the build waits until lane T (round 241) lands, since both edit where `run_traced_build` enters
its samplers. No product code changed; the one tool edit is `PRICES`. Every probe, prototype and output is in
`/mnt/project-files/daemon-cpu-round-246/`.

```text
closed        none (UX-2440 stays open, with its Decision and two passes under `## Attacks`)
filed         UX-2630 (a write-heavy element is told it waits, when its buildbox-fuse is computing for it),
              UX-2631 (what the FUSE view costs against copy-or-link staging is unread on a real build),
              UX-2632 (a torn last invocation row kills the whole report)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

A toy of four write storms and two compute elements, `bga capture run` on this container: 25.82 s of traced CPU and
6.99 s in the daemons, 27% on top. Each storm element used 1.74-1.82 s itself and its fuse 1.68-1.72 s more. The same
four storms took 7.94-8.11 s of wall through FUSE and 1.09-1.16 s staged with `copy-or-link`.

## The gates

- **Design**: pass 1 found 3 Highs in v1 (short fuses missed, two writers on one file, a static element with nowhere to
  land), pass 2 found 1 in v2 (a short casd never seen). v3 re-ran the reproducers: read plus unread is within 0.05 s of
  the truth in each but one, 0.09 s where casd itself left inside a forced 0.6 s gap. No breaker pass has read v3 itself;
  the build's own passes will.
- **Not run**: the bounded join against a stuck `/proc` read, the shared `_write` with the real `ElementCpuSampler`.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | high | UX-2440 | design passes 1 and 2: 3 + 1 new Highs, all answered | 158k | 40 | 29 m | $2.37 |
| session | opus-5-6 | unknown | UX-2440 | measured, designed v1-v3, prototyped; three rows filed | 481k | 68 | 30.5 m | $7.30 |

`PRICES` gained the 5.6 opus and sonnet cards, the same figures as 5.5. This document's commit ran with
`BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted document cannot have.

## Breaker Lows

- low · `tools/bst_native_build_tracer.py` · capacity · stops · a refused sampler thread stops the build in `ElementCpuSampler` · `patch Thread.start to raise`
