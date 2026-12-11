# 20-forced-width (UX-1858)

What the jobserver's gate buys, read as the jobs' own peak (cores busy is printed beside it, not gated), never as wall.

Three elements (`makefile.bst`, `eval.bst`, `expand.bst`) each force `-j%{width}` (the first of 8/16/32/64 strictly above nproc: 8 on 4 vCPU, 32 on 16 cores; a 64-core host is refused; it exceeds any ceiling the pool can have) by a spelling the pool's `-j` rewrite does
not read: a Makefile's `MAKEFLAGS += -j%{width}`, `--eval=MAKEFLAGS+=-j%{width}` (UX-1846), `'MAKEFLAGS=-j$(N)' N=%{width}` (UX-1848;
`$$(N)` in a Makefile recipe). Each runs 64 CPU-bound jobs, `sh -c <loop> burn <name>`, a shell arithmetic loop so cores
busy reads the jobs and not a sleep, and prints its `make --version` (once into the build log, once into a traced argv).

```
examples/stage_cpp_toolchain.sh
examples/20-forced-width/arms.sh            # OUT=... REPEATS=3; gate off, then on, x REPEATS
python3 examples/20-forced-width/check_gate.py "$OUT"                  # exit 0 / 1 / 2
python3 examples/20-forced-width/check_gate.py "$OUT" --gated off      # the mutation: exit 1, a FAIL line naming the peak
python3 examples/20-forced-width/census.py OFF/native-report.json ON/native-report.json
```

`arms.sh` captures `$OUT/{off,on}-N/` (`off` = `BST_TRACE_JSGATE=off`, the gate left out of `LD_PRELOAD`) at
`--jobserver auto --jobserver-capacity nproc/2`, `--builders max(1, nproc/8)`: the capacity sits below the cores, so a
process that escapes the pool takes cores it never granted and cores busy can tell the arms apart.

`check_gate.py` reads, per repeat and arm: the most `burn` jobs alive at once per element (the hook's START/END in
`trace.log`; dash leaves by `_exit` and writes no END, so each job ends by `exec cat`) and `plane2.json`'s
`jobserver_pool` ceiling, seed and `pool_max` (never an argument). An element escapes when its ungated peak is above the
ceiling; gated it holds when its peak is at most max(seed, pool_max) + 1, the tokens the pool held plus make's
implicit slot. It exits 0 when every repeat has an escaping element and each holds; 1 naming the repeat, element and
peak; 2 ("no contrast") with fewer than `--repeats` (3) paired arms, fewer than 20 host samples in an arm, no element
escaping ungated (named, with its make version), elements or pools that differ or are unlabelled, or arms from
different hosts (`host.json`: nproc, CPU model, kernel). Cores-busy p95 and max (over the jobs' window), the control
ticks whose `busy_cores` exceeded the capacity and the max PSI cpu `some avg10` (`absent` without PSI) are printed per
repeat and gate nothing: the controller withdraws only unread tokens, so under a saturating make the gated pool holds at
its seed and keeps the cores as busy as the escape does. A host is compared only with itself: 4 vCPU on CI, 16 cores on
CodSpeed's Graviton (`graviton_arms.sh gate`).

`census.py` reads two field captures of one ref (`real-project-capture.yml`, `jobserver: auto`, `gate: off` then
`on`): the minted pools by `(reason, minter, width)`, their count and descendant CPU-seconds. The gate-on column is the
residue, priced; a row whose CPU was not measured for every descendant is left out of the sum.

The CI mutation leg (`check_gate.py "$OUT" --gated off`) reads the gate-off captures as both arms. It proves only that
the checker refuses equal arms, not that the gate is loaded in the gated arm: only the on arms' own contrast with the off arms shows that.
