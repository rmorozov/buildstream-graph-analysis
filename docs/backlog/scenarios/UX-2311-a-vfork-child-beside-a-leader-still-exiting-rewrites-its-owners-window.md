# UX-2311: a vfork child beside a leader still exiting rewrites its owner's window

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** main's `timing` job on `65d6a473`, `test_a_vfork_child_beside_a_leader_gone_by_pthread_exit_writes_no_copy[page]`: `assert 3 <= 2`, 2026-12-16; the with-/proc half of UX-1920's shape | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** test_a_sharer_writes_its_owners_window_only_on_proof_it_left.py

## Motivation

A leader gone by `pthread_exit` drops its memory in `exit_mm` and reads `Z` only at `exit_notify`; between the two,
kcmp calls it another memory and `/proc` says `R`. `owner_memory` retried through a live thread only on `Z`, so a vfork
child of the surviving thread that opens in that window reads the owner as gone and writes its whole window again.

## Required Fix

`owner_memory` asks a live thread of the owner's group whenever kcmp reads another memory, whatever the state letter:
a real other memory reads 1 through its threads too, and no thread (or no `/proc`) keeps the old answer.

## Out of Scope

The no-/proc half (UX-1920).

## Acceptance Test

A leader whose exit frees 64 MB after dropping its memory, its surviving thread vforking 50 children on its exit:
the page build writes at most two blocks (container).
