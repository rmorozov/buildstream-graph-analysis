# Round 252 - the quality gate, faster and stricter

Run on 2026-12-22 on `claude/project-thread-dde0qe`, base main `b3d24cb11`. Ruslan asked for a gate that is quicker and
catches more, then for an advisor's review of the change before it merges.

```text
closed        UX-2690 (the suite over four runners), UX-2691 (main's second small tier, now daily), UX-2692 (a budget
              for the push check), UX-2693 (the new-test repeats over three hosts), UX-2694 (one `gate` status),
              UX-2695 (two linear-time clauses)
filed         UX-2696 (`bst-examples`, now the longest job), UX-2697 (the minted pool's stop bound)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| | before | after |
|---|---|---|
| a pull request's `ci.yml`, first job to last | 42.6 min, the median of 73 green runs | 15 min 22 s, one run |
| `make push-check` on a diff that holds `conftest.py` | the whole suite, 30.7 min on CI's clock | 7 min 27 s, the tests 5 min 15 s |
| a push to main, per cell | 84 to 99 min | not read yet; the step removed took 48 to 56 |

## The gates

- **Advisor**: merge after fixes. Seven findings, six fixed here: the ratio's early stop, the census per shard, a plan
  never compared with what ran, a gate that passed any skip, an empty record sha, and a harness diff's unspent budget. The
  seventh, ten repeats a host, is accepted in UX-2693.
- **Its count of red runs**: about 20 of 38 to the jobserver and make family. Read by cause, most predate a fix already on
  main. Since 2026-12-20 what recurs is the stop bound (UX-2697), the two ratios (UX-2695) and the pipe pages (UX-2435).
- **Not done**: its proposal to re-run a failed test once in the same shard, which would turn a flake into a green.
- **Open with the owner**: requiring `gate` on main (UX-2411).

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| advisor | fable-5-2 | unknown | UX-2690 | merge after fixes, 7 findings | 146k | 39 | 20.2 m | $3.55 |
| session | opus-5-6 | unknown | UX-2690 | measured, sharded, bounded, reviewed and closed six rows | 541k | 157 | 109.1 m | $10.50 |

`PRICES` gained the 5.2 fable card, from third-party price lists: Anthropic's own page is not reachable from here. This
document's commit ran with `BGA_SKIP_SELECTOR=1`: its dateline guard reads the first commit, which an uncommitted document
cannot have.
