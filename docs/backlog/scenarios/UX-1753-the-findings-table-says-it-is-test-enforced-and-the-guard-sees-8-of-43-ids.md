# UX-1753: `cli.md`'s findings table says its set is test-enforced, and the guard sees 8 of the 43 ids the code emits; `upstream-exposure` is one of three missing

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader looking up a finding id in `cli.md` | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_docs_links_and_commands.py`

## Motivation

`cli.md:781`: "all defined in `bga/findings.py`; the set is test-enforced against this table".
`tests/unit/test_docs_links_and_commands.py:139` `FINDINGS_ID_RE` matches only a call whose id and severity share a
line; `bga/findings.py` writes `_finding(` then the id on the next line, so the guard returns 8 ids of 43.

```text
$ python3 - <<'PY'
import sys,re; sys.path.insert(0,'tests/unit'); import test_docs_links_and_commands as t
src=open('bga/findings.py').read(); alln=set(re.findall(r"_finding\(\s*'([a-z0-9-]+)'",src)); doc=open('docs/guides/cli.md').read()
print(len(t._declared_finding_ids()), len(alln), [i for i in sorted(alln) if f"`{i}`" not in doc])
PY
8 43 ['junction-cache-gap', 'pruning-edge', 'upstream-exposure']
$ bga analyze tests/fixtures/golden/mixed_task_kinds --format json | python3 -c "import json,sys;print([f['id'] for f in json.load(sys.stdin)['findings'] if f['id']=='upstream-exposure'])"
['upstream-exposure']
```

`UX-1578` (round 192) added `upstream-exposure` (`findings.py:2244`) and nothing reddened.

## Decomposition

surfaces: `tests/unit/test_docs_links_and_commands.py:139`; `docs/guides/cli.md:783-818`
guards: `tests/unit/test_docs_links_and_commands.py`
gap: the guard's regex reads one call form of two
track: bounded

## Required Fix

`_declared_finding_ids` reads every id `_finding(` is called with (both call forms, or an AST walk), and the table gains
`upstream-exposure`, `pruning-edge` and `junction-cache-gap`, each severity and sentence read from its `_finding` call.

## Out of Scope

The other finding tables (`correlate`'s) and their own counts.

## Acceptance Test

The guard reads 43 ids; deleting `upstream-exposure`'s row from `cli.md` reddens it naming that id.

## Outcome

**The gap and the close.** The old pattern had stopped matching anything in `bga/findings.py`; the ids it still returned came from three other modules.

```text
ids read from bga/findings.py    main 0    now 46
missing from cli.md's table      main junction-cache-gap, pruning-edge, upstream-exposure    now none
```

The guard walks the syntax tree. `_low_cores_finding` hands its caller's id on, so two ids are read at its callers; an id built any other way
is an error and not a skip. An id must now have a table row: a mention in a sentence no longer counts.

**Mutations**

| mutation | red |
|---|---|
| `upstream-exposure`'s row deleted; `jobs-starved`'s row deleted (a handed-on id) | 1 failed each |
| an id renamed in `findings.py`; `_finding` called under another name | 1 failed each |
| analyze's `serial-stretch` row deleted, correlate's kept | 1 failed |

**Verifier: HOLD, answered.** `pruning-edge`'s row had the edge backwards: the dependency leaves, not its dependent. The guard looked in the whole page, where correlate's
table repeats three ids.

**Deviation from the Required Fix:** 46 ids and not 43; three were added since it was filed.
