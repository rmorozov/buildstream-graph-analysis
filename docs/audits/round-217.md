# Round 217 - the jobserver batch, lane G: UX-2016 closed, UX-2140..UX-2143 filed

Run on 2026-12-11 on `claude/project-thread-vqf2l9`, HEAD `251e4b850` (the Decision commit). Lane G of the jobserver
batch. The row's premise (grant order) was wrong, so the route is a withdraw rule, not a rank.

```text
closed        UX-2016 (a design row; the Decision, its Proof: and the breaker's Attacks are the deliverable)
filed         UX-2140 (High, the withdraw rule); UX-2141 (does grant order ever cost); UX-2142 (ranked grants,
              depends on UX-2141); UX-2143 (memory gate, conditional)
breaker       pass 1 on the first Decision: 2 new Highs (a CPU reserve floor); pass 2 on the revision: 0 new Highs
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## The mechanism

The architect's finding, with `scratchpad/arms.sh <arm> <off|auto> 16 1` (`bga capture run --jobserver <mode> . out/<arm>.json
-- bst --builders 16 build all.bst`), 4 vCPU container, examples/13, cold cache, one repeat each:

```text
arm     wall    giant span/peak/eff
off16   195.3s  30.2/4/3.68
auto16  202.0s  36.3/4/3.05
adm16   240.9s  50.1/3/2.77   BGA_ADMISSION=1, ranked Broker, giant first
```

The 24 narrows are `pinned` (max_jobs 1, no auth) and take no token. The giant is the only token client, so its width is
1 + the vault, and the vault was empty 183.3 of 193.2 s. `cpu_psi` withdrew the pool to 0 (24.14 > 10, 7.2 s). Grant
order is not the cause; the mixed-graph loss is an empty pool.

## The passes

Pass 1 (the reserve floor) was answered by dropping the floor: a CPU reserve drops CPU withdrawals on <= 8 cores and puts
tokens out before the gate has measured. Pass 2 (own against target, prototype B, `brk217/protoB`, `e4.py` with real
processes) found 0 new Highs; its ten Mediums and Lows are folded into the Decision's `Amended:`. The close measurement
is prototype B's arm own16: 196.8 s, giant 31.0/4/3.64, against off16 3.68 and auto16 3.05.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`). Tokens are the brief's figures; cost, tool calls and wall are not
given for these runs and are left unstated here until the session supplies them.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus-5-5 | high | UX-2016 Decision, leg 1 (mechanism, reserve floor) | Decision with Proof:; breaker pass 1 found 2 Highs | 160,304 | not given | not given | not given |
| architect | opus-5-5 | high | UX-2016 Decision, leg 2 (withdraw rule) | revised Decision; prototype B | 200,946 | not given | not given | not given |
| breaker | opus-5-5 | high | brk217 pass 1 on the first Decision | 2 new Highs (reserve floor) | 117,888 | not given | not given | not given |
| breaker | opus-5-5 | high | brk217 pass 2 on the revision (`brk217/protoB`) | 0 new Highs | 173,637 | not given | not given | not given |
| closer | haiku-5-5 | medium | UX-2016 row move, Outcome, round document | row moved; ledger rows pending | not given | not given | not given | not given |
| session | not given | not given | lane G: UX-2016 closed, UX-2140..UX-2143 filed | round 217 closed | not given | not given | not given | not given |

## The round history

`docs/audits/directions-history.md` names this round (`UX-583`); `docs/audits/README.md` links it.
