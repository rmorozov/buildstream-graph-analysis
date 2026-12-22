# Round 241 - one owner for a capture's signals and streams: Ctrl-C or a hangup leaves nothing running

Run on 2026-12-22 on `claude/project-thread-50ebaw`, base main `400aa292e`, caught up to `1c438bde4`. Ruslan chose the
interrupt lane from the robustness batch. One systems lane: designed before built (UX-1904), a keeper track and an owner
track, a verifier pair on each, and three breaker passes, two of them on the code with real BuildStream 2.8.2.

```text
closed        UX-1931 (the owner), UX-1825, UX-2431, UX-2432 (built in it), UX-2232, UX-2233, UX-2234 (the keeper)
filed         UX-2530 (under gnome-session-inhibit an interrupt ends the inhibitor and bst builds on)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| cell | base | now |
|---|---|---|
| the terminal closes | exit -1, bst and casd left, no status file | 129, none left, both status files whole |
| Ctrl-C with a dead `tee` | 120, bst and casd left | 130, none left |
| bst on the terminal, which closes (2.8.2) | over 45 s, 15 sandboxes stopped | 0.1 s, none left |
| 500 seeded storm captures (3.13, 3.11) | - | 0 wrong |

UX-1931's Outcome carries the commands and the 86 mutations.

## What a user sees change

- `--json > /dev/full` exits 1 where it exited 0, and stderr says why; an interrupt's own status is never replaced.
- A second Ctrl-C a second or more after the first ends the wait it lands in; the third step is SIGKILL for the tree.
- A service that the user's own `--wrapper` put in a session of its own is named on stderr and left running.
- `--bst-patch jobserver` refuses an interpreter on which the keeper's death signal does not survive the exec.

