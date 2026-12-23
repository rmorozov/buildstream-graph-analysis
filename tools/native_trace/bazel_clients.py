"""UX-3063: the bazel clients that build, per element.

Bazel starts its actions with an environment of its own: no `LD_PRELOAD`, so the hook sees a client and none of its
actions, and no `MAKEFLAGS`, so no pool reaches them. `hook_only` counts the clients no spine saw; `without_jobs` those
whose whole argv has no `--jobs` with a number: an argv cut before its end claims nothing, and a word after `--` is no
option.
"""

import re

_CLIENT = re.compile(r"^bazel(?:isk[\w-]*|-real|-\d[\w.-]*)?$")
_BUILDS = frozenset(("build", "test", "run", "coverage"))
_OTHERS = frozenset(
    ("analyze-profile", "aquery", "canonicalize-flags", "clean", "config", "cquery", "dump", "fetch", "help", "info",
     "license", "mobile-install", "mod", "print_action", "query", "shutdown", "sync", "vendor", "version")
)  # fmt: skip
_JOBS = re.compile(r"(?:^| )(?:--jobs[= ]|-j ?)\d")
#: `spine.c` reads 4,095 bytes of a command line, strips its trailing blanks and marks no cut: near it, a cut.
_SPINE_CMD_NEAR = 4000


class BazelClients:
    def __init__(self):
        self.elements: dict[str, dict[str, int]] = {}

    def add(self, record: dict, binary: str, hook_only: bool) -> None:
        if not binary.startswith("bazel") or not _CLIENT.match(binary):
            return
        words = record.get("argv_words") or (record.get("cmd") or "").split()
        options = words[: words.index("--")] if "--" in words else words
        if next((word for word in options if word in _BUILDS or word in _OTHERS), None) not in _BUILDS:
            return
        cut = record.get("argv_cut") or len((record.get("cmd") or "").encode("utf-8", "replace")) >= _SPINE_CMD_NEAR
        entry = self.elements.setdefault(record["element"], {"clients": 0, "hook_only": 0, "without_jobs": 0})
        entry["clients"] += 1
        entry["hook_only"] += hook_only
        entry["without_jobs"] += not (cut or _JOBS.search(" ".join(options)))

    def absorb(self, other: "BazelClients") -> None:
        for element, theirs in other.elements.items():
            mine = self.elements.setdefault(element, dict.fromkeys(theirs, 0))
            for key, count in theirs.items():
                mine[key] += count

    def report_keys(self) -> dict:
        """`{"bazel": {element: counts}}`, or nothing with no client."""
        return {"bazel": dict(sorted(self.elements.items()))} if self.elements else {}


def _names(elements: list) -> str:
    return ", ".join(elements[:4]) + (f" (+{len(elements) - 4} more)" if len(elements) > 4 else "")


def format_text(clients: dict) -> list:
    """The report's lines: whose actions are missing and how to see them, then whose width nothing bounds."""
    hidden = [element for element, counts in clients.items() if counts["hook_only"]]
    unbounded = [element for element, counts in clients.items() if counts["without_jobs"]]
    lines = []
    if hidden:
        lines.append(
            f"  bazel ran in {_names(hidden)} and its actions are NOT in this report: bazel starts them without "
            f"LD_PRELOAD, so the hook saw only its client. Capture with `--trace-spine=auto` to record them, or `on` where a script or a make starts bazel (UX-3062)."
        )
    if unbounded:
        lines.append(
            f"  bazel ran with no `--jobs=N` on its command line in {_names(unbounded)}: it takes no jobserver token and "
            f"does not read max-jobs, so unless a .bazelrc says otherwise it may use every core. To hold it to max-jobs with the cache key unmoved by a "
            f"host's width, set `JOBS: \"%{{max-jobs}}\"` in the element's `environment:`, list JOBS in "
            f"`environment-nocache:` and pass `--jobs=${{JOBS}}` (UX-3063)."
        )
    return ["", "Bazel:", *lines] if lines else []
