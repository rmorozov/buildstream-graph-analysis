# UX-3709: `bga reuse --help` names a file the package lacks

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-3704`'s guard, when the branch met `bga reuse`, 2026-12-25 | **Serves:** anyone who installed the wheel | **Topic:** cli | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_help_names_no_file_the_package_lacks.py`

## Motivation

The help ends with "Read docs/guides/reuse.md before a shared cache or a build whose times you compare." The wheel has no `docs/`, so the reader has no such file.

## Decomposition

surfaces: `tools/reuse/cli.py`
guards: the one above, already red on the joined tree
track: mechanical

## Required Fix

The help gives the document's address, as every other command's does.

## Out of Scope

What the document says.

## Acceptance Test

`test_no_printed_string_names_a_document_by_its_path` is green on the joined tree.

## Outcome (round 318, 2026-12-25)

**Premise:** held; the guard named `tools/reuse/cli.py` as soon as the two branches met.

```text
$ python3 -m pytest -q tests/unit/test_the_help_names_no_file_the_package_lacks.py
before: AssertionError: {'tools/reuse/cli.py': ['docs/guides/reuse.md']} == {}     after: passed
```

| # | mutation | reddened |
|---|---|---|
| M1 | the epilog as it was on main | `test_no_printed_string_names_a_document_by_its_path` |
| M2 | no `formatter_class` | `test_reuse_prints_its_address_whole` |

`argparse` broke the address at the hyphen in `graph-analysis`, so the parser now keeps the lines it is given, and one test reads the address whole.
