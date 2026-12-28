# UX-4002: `prune --older-than` counts from the directory's date, not the capture's

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 337, reading the store at the owner's daily load ([`UX-3743`](UX-3743-the-store-is-not-read-at-hundreds-of-builds-a-day.md)) | **Serves:** R5 | **Topic:** store | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_snapshots_age_is_its_stamps.py`

## Motivation

`_prune` compares `os.path.getmtime(snapshot)` with the cutoff. A store that was copied, restored from a cache, or filled by `bga bundle --load` has today's
dates, so its old captures never go and nothing says so. `list_snapshots` reads the stamp for this very reason.

```text
$ date                                          2026-12-26
$ bga snapshot prune --older-than 5 --dry-run   # 3,000 captures stamped 2026-12-01 to 2026-12-10, planted today
Nothing to prune: 3,000 snapshots, 2 of them still referred to by @last/@prev.
```

## Decomposition

surfaces: `tools/bga_snapshot.py` (`_prune`), `docs/guides/real-project.md`
inputs: a stamp older than its directory; a directory older than its stamp; a stamp with the `-01` ending; a directory whose name is no stamp
track: judgement

## Required Fix

The age is the stamp's. A name that holds no stamp keeps the directory's date.

## Out of Scope

`--keep` and `--max-store`, which already go by name.

## Acceptance Test

The command above lists the captures of the first ten days. Mutation: the directory's date again.

## Outcome (round 340, 2026-12-27)

**Premise:** held. 3,000 captures stamped over the ten days that ended 16 days ago, all planted today
([`age_and_pairs.py`](../../audits/data/round-340/age_and_pairs.py)):

```text
main at 0d14e8ad7   --older-than 5: 0 listed      --older-than 20: 0 listed
this tree           --older-than 5: 2998 listed   --older-than 20: 1801 listed   (@last and @prev stay)
```

**What a user will see:** a store that was copied or restored is pruned at the next `--older-than`, where nothing went before.

**Mutations** (9 tests): the directory's date 3 red; a `-01` name read as no stamp 3; local time 2; a date that does not exist raises 2.
