"""`UX-4000`: the one rule for which past builds another build may be judged by.

A band, a baseline, the page and the store's trend all ask it. A build counts when it finished and built
something, and is of the wanted kind (caches off, or on top of a cache), of one build class and one machine.
"""

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from . import buildclass, hostinfo, run_store
from .exceptions import IngestionError
from .plural import plural

#: Why a build does not count, and how a sentence says it.
FAILED, INTERRUPTED, SUSPENDED = "failed", "interrupted", "suspended"
UNREADABLE, BUILT_NOTHING, OTHER_KIND = "unreadable", "built_nothing", "other_kind"
OTHER_CLASS, OTHER_HOST = "other_class", "other_host"
SLOWER = "slower"  # of a baseline alone (UX-4160): the band keeps it
SAID = {
    FAILED: "failed",
    INTERRUPTED: "interrupted",
    SUSPENDED: "spanning a suspend",
    UNREADABLE: "unreadable",
    BUILT_NOTHING: "with everything cached",
    OTHER_KIND: "of another kind (full or incremental)",
    OTHER_CLASS: "of another build class",
    OTHER_HOST: "from another host",
    SLOWER: "slower than the rest of its class",
}

_UNKNOWN = "unknown"


def _context(run_dir: str):
    """The run's context, `None` where it cannot be read: an extraction that never finished (`UX-2682`)."""
    from .ingest.loader import load_run_context

    for name in ("run-context.json", "run_context.json"):
        path = os.path.join(run_dir, name)
        if os.path.isfile(path):
            try:
                return load_run_context(Path(path))
            except (OSError, ValueError, TypeError, AttributeError, RecursionError, IngestionError):
                return None
    return None


def length_of(run_dir: str) -> Optional[float]:
    """The wall clock the capture recorded, in us; `None` where it recorded none."""
    context = _context(run_dir)
    return context.wall_clock_us if context is not None else None


def did_the_work_of(run_dir: str, others: list[str]) -> bool:
    """`UX-4160`: one of `others` built every element that this build built. No where a trace cannot be read."""
    built = run_store.built_elements(run_dir)
    return built is not None and any(built <= (run_store.built_elements(other) or set()) for other in others)


def kind_of(run_dir: str) -> str:
    """`full`, `incremental` or `unknown`: `RunContext.run_mode`."""
    context = _context(run_dir)
    return context.run_mode if context is not None else _UNKNOWN


def kinds_match(one: Optional[str], other: Optional[str]) -> bool:
    """`UX-55`: a run that does not say its kind is not refused for it."""
    return one == other or bool({None, _UNKNOWN} & {one, other})


def _built_nothing(context, run_dir: str) -> bool:
    return not context.built_element_count and run_store.built_nothing(run_dir)


def why_not(run_dir: str, kind: Optional[str] = None, cached_too: bool = False) -> Optional[str]:
    """Why this build does not count, `None` where it does. `cached_too` counts one that built nothing."""
    context = _context(run_dir)
    if context is None:
        return UNREADABLE
    if context.incomplete_reason:
        return context.incomplete_reason
    if not cached_too and _built_nothing(context, run_dir):
        return BUILT_NOTHING
    return None if kinds_match(kind, context.run_mode) else OTHER_KIND


def population(run_dir: str) -> Optional[tuple]:
    """A finished build's class, host, kind and whether it built nothing: builds with one value count for the same builds.

    `UX-4003`: so the last of each is all that a build not yet known can be judged by. `None` for one that never counts.
    """
    context, recorded = _context(run_dir), run_store.run_context(run_dir)
    if context is None or context.incomplete_reason:
        return None
    built_nothing = _built_nothing(context, run_dir)
    return buildclass.key(recorded.get("build_class")), _host(recorded), context.run_mode, built_nothing


def _host(recorded: dict) -> Optional[str]:
    manifest = recorded.get("host_manifest")
    return json.dumps(hostinfo.keyed(manifest), sort_keys=True) if manifest else None


def said(by_reason: dict[str, int]) -> str:
    """`{"failed": 3, "other_kind": 1}` as `3 failed, 1 of another kind (full or incremental)`."""
    return ", ".join(f"{count} {SAID.get(reason, reason)}" for reason, count in by_reason.items() if count)


def passed_over(by_reason: dict[str, int]) -> str:
    """`4 earlier builds passed over: 3 failed, 1 ...`, or an empty string."""
    count = sum(by_reason.values())
    return f"{plural(count, 'earlier build')} passed over: {said(by_reason)}" if count else ""


@dataclass(frozen=True)
class Like:
    """What a build has to share with the one it is judged beside."""

    build_class: Optional[dict]
    host: Optional[dict]
    kind: Optional[str]
    cached: bool

    @classmethod
    def of(cls, run_dir: str, any_host: bool = False) -> "Like":
        """The candidate's own: one that built nothing is judged beside whatever its neighbours built (`UX-2851`)."""
        recorded = run_store.run_context(run_dir)
        context = _context(run_dir)
        return cls(
            build_class=recorded.get("build_class"),
            host=None if any_host else recorded.get("host_manifest"),
            kind=context.run_mode if context is not None else None,
            cached=context is not None and _built_nothing(context, run_dir),
        )

    def why_not(self, run_dir: str) -> Optional[str]:
        """The rule above, after the class and the machine (`UX-899`, `UX-1285`)."""
        recorded = run_store.run_context(run_dir)
        if not buildclass.same_class(self.build_class, recorded.get("build_class")):
            return OTHER_CLASS
        if self.host and hostinfo.differing_fields(recorded.get("host_manifest"), self.host):
            return OTHER_HOST
        return why_not(run_dir, self.kind, cached_too=self.cached)

    def shares(self, past: Optional[tuple]) -> bool:
        """The class, host and kind of the rule above, for the `population` of a build that is no longer there."""
        if past is None or past[0] != buildclass.key(self.build_class):
            return False
        own = _host({"host_manifest": self.host})
        return (past[1] == own or None in (past[1], own)) and kinds_match(past[2], self.kind)
