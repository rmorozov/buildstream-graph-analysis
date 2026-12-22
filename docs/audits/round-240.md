# Round 240 - the owner's reading leaves the owner's host alone (UX-2500)

Run on 2026-12-22 on `claude/project-thread-y7tw3b`, base main `400aa292e`. Ruslan ran `tools/owner_reading.py` on their
own host; its cold arms emptied their BuildStream cache. Five rows and four readings, the session's own: no agents launched.

```text
closed        UX-2500 (cold arms own their cache; /nix on ARM only; TMPDIR inside the clone)
              UX-2501 (the generator writes in blocks; a C++ `heavy` leg)
              UX-1548 (the 16-core subpool table), UX-1520 (the saving, re-read)
              UX-2502 (the `width` leg and its reading)
              UX-2503 (the `uneven` leg and its reading)
              UX-2504 (`graviton_arms.sh` names a missing `/usr/bin/time`)
in progress   UX-1280 (memgiant owed), UX-1858 (its 16-core arm holds)
filed         UX-2500, UX-2501, UX-2502, UX-2503, UX-2504
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

All four entry points built with real BuildStream beside a mounted cache and a noexec `/tmp`; the caller's files
survived each. Twelve mutations, each red. The numbers are in the task file.

Ruslan's run then finished on main: auto saves 19% at `max-jobs` 3 and nothing at the default 8, because the example's
giant spent 54 of its 70 s writing its own sources through FUSE. The gate held on 3 of 3.
On the fixed generator the same host reads -41% on the C++ giant, -7% on `pairs` and `widechain` (`UX-1280`); 16 slots
take 38% off 8, and 32 take 9% more for 56% more CPU (`UX-2502`).
With four unequal C++ elements at once no fixed `-j` beats auto, which holds half the memory of the nearest (`UX-2503`).
