"""UX-2226: the sentence a replayed cached failure leads with."""


def replayed_failure_sentence(failed: list[str], replayed) -> str:
    """Names the failed elements bst replayed from its cache (no sandbox ran for them), or `""`."""
    named = [e for e in failed if e in (replayed or [])]
    shown = ", ".join(named[:3]) + (", ..." if len(named) > 3 else "")
    if len(named) == 1:
        return (
            f"{shown}'s failure was replayed from BuildStream's cache: it is an earlier build's error and no "
            "sandbox ran for it under this capture; `bst build --retry-failed` reruns it."
        )
    if not named:
        return ""
    return (
        f"The failures of {shown} were replayed from BuildStream's cache: they are earlier builds' errors and no "
        "sandbox ran for them under this capture; `bst build --retry-failed` reruns them."
    )
