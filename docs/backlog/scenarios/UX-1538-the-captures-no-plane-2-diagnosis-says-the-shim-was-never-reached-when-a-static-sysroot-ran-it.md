# UX-1538: the capture's no-plane-2 diagnosis says the shim was never reached when a static sysroot ran it

**Priority:** Low | **Status:** 🟢 Done | **Depends on:** — | **Found by:** the UX-1523 CI investigation | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** tests/unit/test_a_static_sysroot_is_not_called_a_missed_shim.py

## Motivation

The 18-jobserver-leak capture printed `PLANE 2 CAPTURED NOTHING ... the bwrap shim was never reached`. The shim ran: Sandboxes attributed 1 of 1 and the invocation joined. The hook recorded no process inside that sysroot, because its applets are static (busybox-style). The diagnosis is wrong for this shape.

## Decomposition

surfaces: the capture's `PLANE 2 CAPTURED NOTHING` message and the branch that picks its text
guards: a fixture whose shim is attributed and joined, with only static applets in its sysroot, prints no "never reached" text
gap: the message assumes a shim that ran always leaves a hook process in the sysroot
track: bounded; the message names the static-applet case and stops claiming the shim was never reached

## Required Fix

In `tools/bst_native_build_tracer.py`'s no-plane-2 message: when the shim is attributed and joined but no hook process lies in its sysroot, say that the sysroot ran no dynamically hooked process. Do not change the capture's verdict.

## Out of Scope

Making the hook see static applets. The verdict's exit status.

## Acceptance Test

The fixture prints no "never reached" text and names the static-applet case. Mutation: restore the old sentence (red).

## Outcome

Gap measured: with 0 hook processes and the shim attributed, `format_untraced_build_warning` printed "the bwrap shim was never reached" unconditionally.

Close measured: the function takes the report; `bst_untraced_cause.untraced_cause` counts the shim as run when `invocation_correlation` has resolved + ambiguous + unmatched > 0 (the attribution line's total) and then says "the shim ran in N sandbox(es) and the hook recorded nothing - most likely a static (busybox-style) sysroot", naming a hook .so load failure and an unwritable BST_TRACE_LOG as reading the same. Otherwise the old text. The verdict and exit status are untouched. `dev_sizes.py --check` exits 0; `docs/guides/real-project.md` troubleshooting updated.

| mutation | red |
|---|---|
| count only `resolved` in `shim_ran_count` | `test_an_ambiguous_or_unmatched_invocation_is_still_a_shim_that_ran` (1 failed, 5 passed) |
| `main()` passes `None` for the report | `test_main_hands_the_report_to_the_warning` (1 failed, 5 passed) |
| invert the `if not sandboxes` branch (old text always for a ran shim) | 4 failed, 2 passed |

Deviation: the cause text and witness live in a new `tools/bst_untraced_cause.py` because `dev_sizes.py` allows `bst_native_build_tracer.py` no growth in file lines.
