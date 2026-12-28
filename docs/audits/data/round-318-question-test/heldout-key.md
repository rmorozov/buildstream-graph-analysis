# Held-out key. Full = command plus the named switch(es); run defaults (@last) may be omitted.

| N | Accepted (full) | Also accepted (full) | Half |
|---|---|---|---|
| 21 | `bga blast layer02/mod001.bst` | `bga blast ... @last` | `bga blast ... --no-cost` (no time); `bga rebuild-set --cut layer02/mod001.bst <graph.json>` (no time) |
| 22 | `bga churn --since <date 6 months back>` (optionally `--run @last`) | | `bga churn` without `--since` (default 365 days); `bga moves --since` |
| 23 | `bga doctor --capture` (with project dir or not) | | `bga doctor` without `--capture`; `bga snapshot --diagnose` / `bga capture run --diagnose` |
| 24 | `bga snapshot --prune --max-store 2G --dry-run` | | prune with `--max-store` but no `--dry-run`; `--prune --keep/--older-than` with `--dry-run`; `bga snapshot --list` alone scores 0 |
| 25 | `bga view --export FILE.html` (`@last` optional) | | `bga bundle --export`; `bga analyze -o FILE` |
| 26 | `bga compare @prev @last --format ci-comment` (`-f ci-comment`) | `-o FILE` added | `bga compare` without the format |
| 27 | `bga analyze --explain` | `--explain` on `correlate`, `graph`, `floors`, `utilisation`, `diagnostics`, `replay` | `bga analyze -f json` |
| 28 | `bga bundle --load FILE` | | opening it with `bga view FILE` / `bga analyze FILE` (reads, does not add) |
| 29 | `bga graph --by-kind` | | `bga graph` without `--by-kind` |
| 30 | `bga sweep --max-capacity 16` (`--min-capacity 1` optional) | | `bga sweep` without the bound; repeated `bga analyze -c N --replay` / `bga replay -c N` |
| 31 | `bga whatif --split layer01/mod000.bst` | with `--interface-duration` / `--interface-rate` | `bga blast layer01/mod000.bst`; `bga moves` |
| 32 | `bga interface-churn <clone> v2.0..v2.9 'include/**'` | `--release-tags` added | right command with wrong argument order or missing range/glob |
