# Walk, seed 11 - 0.8.0 release gate, 2026-12-16, commit bb15f7c8

The 0.8.0 release walk (release guide condition 3). Base `bb15f7c8`, 2026-12-16 (main `2346e988` merged into the 0.7.2
cut); the candidate is #423's `--bst-patch` (`bga/cli.py`, 2026-12-15), so the walk is after it. Driven on the
reporters' model (~99k tokens, 32 calls, 4.0 m); judged here: three new findings, `UX-2199`..`UX-2201`. 3 is
`UX-1301`'s design (the capture flags live in the epilog), 6 and 7 hold the guide's refusal table, 11 is `UX-2193`
unchanged, 12 is `UX-2000`'s, 13 is environmental. No bst or bwrap here, so no patched build ran: BuildStream 2.8.2 and
2.5.0 were pip-installed into throwaway venvs to reach the launcher.

```text
seed         11 (tests/unit, R4 CI gatekeeper, Plane 2 absent, incremental, current contract, this host, population many, reader = DOM shim). `bga doctor`: "[FAIL] bst-present", "[FAIL] bwrap-present"
capture      none possible; launcher read on pip BuildStream 2.8.2 and 2.5.0 venvs; page on tests/fixtures/same_build_twice_cold/run
answer key   jobserver.md's "BuildStream's builders, through the patch" table and its "Trying it on your own project" steps
findings     (raw; verdicts are the judge's)
 1. step 1 as printed: `bga capture run --jobserver off -- $V --builders 4 build all.bst` · ".../venv/bin/bst/.bga/tmp is not writable (Not a directory)", "Error: no real bwrap found on PATH", exit 1: the recipe has no PROJECT_DIR OUTPUT -> UX-2199
 2. step 2 as printed · "bga: --bst-patch: needs `bst` itself after --, not a wrapper command; nothing was captured", exit 2: the positionals are what is missing -> UX-2199
 3. a bare `--bst-patch` before the positionals · the usage block, which does not list it (the epilog does, UX-1301)
 4. options after the positionals · "'--jobserver' was taken as the start of the wrapped command ...", exit 2: clear
 5. a `#!/bin/sh` wrapper named bst · "(its interpreter is not an executable path)"; a wrapper named otherwise · no remedy -> UX-2200
 6. `--jobserver off`, `--jobserver-pool fixed`, `--plan`, `BGA_ADMISSION=1`, `-- make` · each "nothing was captured", exit 2: match
 7. BuildStream 2.5.0 · "bga: bst-patch: refused: Scheduler.run moved on BuildStream 2.5.0; nothing patched", exit 2, before any capture dir: match
 8. 2.8.2 · `BGA_BST_PATCH=check` "check passed on BuildStream 2.8.2; 29 hooked sources matched", exit 0; the "jobserver live" line not reached (no bwrap)
 9. `bga snapshot --bst-patch jobserver --jobserver auto -- $V build all.bst`, $V off PATH · "Error: bst is not on PATH, so this build cannot start", exit 2 -> UX-2201
10. "the protocol page's patched-scheduler row is the contract" · names no file (docs/design/jobserver-protocol.md) -> folded into UX-2199
11. UX-2193 re-read: blast/whatif on a junction-only short name and on `nosuch.bst` · exit 0, unchanged
12. census: "Open timeline in Perfetto" sits in a hidden paragraph beside "No Perfetto timeline in it" (UX-2000)
13. environmental: no bst, no bwrap, no BuildStream logs; the proxy refused redirector.gvt1.com
rows added   3 - UX-2199 (1, 2, 10), UX-2200 (5), UX-2201 (9)
friction     a patched build needs bst and bwrap; the walker's first wrapper dropped exit codes and was re-run
```
