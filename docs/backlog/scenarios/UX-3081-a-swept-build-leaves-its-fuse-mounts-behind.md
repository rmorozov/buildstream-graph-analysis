# UX-3081: a build swept under a deaf script leaves its FUSE mounts behind

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** the steward's joint attack on PRs 484 and 485, 2026-12-23 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Medium:** `tools/process_tree.py` · signal

**Guard:** none — open; `tests/unit/test_a_build_run_through_a_wrapper_script_is_captured.py` is where it goes

## Motivation

`bga capture run ... -- ./w.sh`, where `w.sh` is `trap '' INT TERM; bst ... build all.bst; exit 0`, then one SIGINT to the capture. Real
BuildStream 2.8.2, three elements building at once, main `18af04dee` and 484 with 485 joined alike:

```text
rc=130 after 18.0s left=0
bga: ended what the capture had left running: buildbox-fuse (…), buildbox-fuse (…), buildbox-fuse (…)
procs 0 mounts 3
```

The three mounts under `<cache>/buildstream/cas/staging/cas-tmpdir*` have no server left. `rm -rf` of the cache says `Device or resource
busy` until `umount -l`. A killed shim under a deaf script (`UX-2683`) leaves the same three. A script that hears signals leaves none.

## Decomposition

surfaces: the sweep in `tools/process_tree.py`, its callers in `tools/bst_run_wrapped.py`
input classes: a deaf script and one that hears; a stop and a killed shim; a mount of this build and of another on the same cache
guards: the mounts under the cache after each

## Required Fix

What the sweep ends leaves no mount of this capture's build. A mount of another build on the same cache is not touched.

## Out of Scope

A build whose capture itself was killed with SIGKILL.

## Acceptance Test

The command above leaves 0 mounts under the cache, and a second build's live mount on the same cache stays (container, with FUSE).
