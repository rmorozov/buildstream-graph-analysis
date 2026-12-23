# UX-2849: the shared-source headline counts a different row from its own body

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the outsider walk's round 5, 2026-12-23 (`/mnt/project-files/outsider-walk-2026-12-23/`) | **Serves:** R3 | **Topic:** analysis | **Area:** bga | **Shape:** judgement | **Reading:** container

**Guard:** none — open; the Acceptance Test names the guard to write

## Motivation

```text
108 of 126 elements rebuild on any commit to one shared source
    any commit to ftp_gnu_org/autoconf/autoconf-2.69.tar.xz rebuilds 96 of 126 elements
```

On LLVM's capture it is 142 of 161 above 130. The headline takes `rows[0]`, an `anitya` source whose own table row
says "keying unknown ... blast not estimated"; the body takes the first row it can estimate. That capture also has two
rows both labelled `savannah/gnulib`, 20 and 19 of 161.

## Decomposition

surfaces: `_shared_source_findings` in `bga/findings.py`, `bga/sources.py`'s rows and labels
inputs: an unestimated first row, two references of one repository, none estimated
journey: the shared-source question
gap: the number a reader quotes belongs to a row the tool says it did not estimate

## Required Fix

The finding takes its count, evidence and elements from the row its headline names. A row with unknown keying carries
no count, and two references of one repository are told apart.

## Out of Scope

Reading `anitya`'s version files to learn its keying.

## Acceptance Test

With an unestimated row first the headline and the body name one count; taking `rows[0]` again reddens it.
