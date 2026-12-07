"""What a capture that recorded no process says about the shim, when the shim ran."""


def shim_ran_count(report: dict) -> int:
    """Sandboxes the shim's invocations reached: resolved, ambiguous or unmatched (the attribution line's total)."""
    correlation = report.get("invocation_correlation") or {}
    return sum(len(correlation.get(key) or []) for key in ("resolved", "ambiguous", "unmatched"))


def untraced_cause(report: dict) -> str:
    """The cause line of the no-plane-2 message: a static sysroot when the shim ran, else the shim never reached."""
    sandboxes = shim_ran_count(report)
    if not sandboxes:
        return (
            "  What produces this: the bwrap shim was never reached. Check that "
            "`bwrap` resolves to bga's shim inside the build (a `PATH` bga "
            "cannot control, a sandbox that resets the environment), and re-run "
            "with --diagnose - it records what the shim received, and an "
            "invocation count of 0 separates 'never called' from 'called and "
            "failed'."
        )
    return (
        f"  What produces this: the shim ran in {sandboxes} sandbox(es) and the hook recorded "
        f"nothing - most likely a static (busybox-style) sysroot, where no dynamically linked "
        f"process ran for LD_PRELOAD to see. A hook .so that failed to load (glibc/ELF mismatch) "
        f"or an unwritable BST_TRACE_LOG reads the same; re-run with --diagnose to tell them apart."
    )
