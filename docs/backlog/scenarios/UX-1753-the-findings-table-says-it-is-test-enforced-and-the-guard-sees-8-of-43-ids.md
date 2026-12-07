# UX-1753: `cli.md`'s findings table says its set is test-enforced, and the guard sees 8 of the 43 ids the code emits; `upstream-exposure` is one of three missing

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** architecture review 46, 2026-12-05 | **Serves:** a reader looking up a finding id in `cli.md` | **Topic:** guards | **Area:** unassigned | **Shape:** judgement | **Reading:** container

**Guard:** none — open; `tests/unit/test_docs_links_and_commands.py`'s `_declared_finding_ids` is the guard that misses them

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
