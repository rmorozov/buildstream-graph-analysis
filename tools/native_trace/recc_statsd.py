"""UX-1808, UX-3272: recc's own statsd lines, summed.

`parse_statsd` reads `name[,tags]:value|type` left to right; a metric ends at the first `:value|type` the line or
another name follows, so a tag that names a metric moves nothing (UX-1972), and a torn or odd one is counted in
`unparsed_lines`.
"""

import bisect
import re
from typing import Optional

#: A metric's name, then `:value|type` or a tag run; ASCII digits alone are a count (UX-1981).
_NAME = re.compile(r"([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)(?:,|:(-?[0-9]+(?:\.[0-9]+)?)\|(c|ms|g|h|s))")
#: Where a tag run ends: the first `:value|type` the line, or another metric's name, follows (UX-1972).
_TAGS_END = re.compile(r":(-?[0-9]+(?:\.[0-9]+)?)\|(c|ms|g|h|s)(?=$|[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+[,:])")
#: Where a glued line may be cut: a `recc.` that begins one of recc's metric names.
_KNOWN = re.compile(
    r"(?=recc\.(?:action_cache_(?:hit|miss)|compiler_deps|execute_[a-z]|query_action_cache|input_size_bytes"
    r"|unsupported_command|build_merkle_tree|find_missing_blobs|download_blobs|upload_[a-z]))"
)
MAX_LINE = 4096
#: A counter beyond a double's exact integers is a hostile line, unparsed, never an OverflowError out of the copy-out.
MAX_VALUE = 2**53
#: metric -> (counter, the statsd type it is written with); recc writes a `blocks` metric once per command (UX-1988).
_COUNTERS = {
    "recc.action_cache_hit": ("hits", "c"),
    "recc.action_cache_miss": ("misses", "c"),
    "recc.execute_local_with_action_result": ("execute_local", "ms"),
    "recc.execute_remote_with_action_result": ("execute_remote", "ms"),
    "recc.compiler_deps": ("compiler_deps_ms", "ms"),
    "recc.input_size_bytes": ("blocks", "c"),
    "recc.unsupported_command": ("blocks", "c"),
    "recc.query_action_cache": ("lookup_ms", "ms"),
    "recc.download_blobs": ("fetch_ms", "ms"),
    "recc.find_missing_blobs": ("upload_ms", "ms"),
    "recc.upload_missing_input_blobs": ("upload_ms", "ms"),
    "recc.upload_missing_local_build_output_blobs": ("upload_ms", "ms"),
}
#: metric -> the lines of it counted beside its value: a lookup that failed writes no hit and no miss (UX-3272)
_LINES = {"recc.query_action_cache": "lookups", "recc.upload_missing_local_build_output_blobs": "uploads"}
#: The counters a report publishes, and each a row must carry to be one (UX-1976).
PUBLISHED = ("hits", "misses", "execute_local", "execute_remote", "compiler_deps_ms", "unparsed_lines")
#: What recc spent on the network, read since UX-3272: `None`, never 0, from a sidecar older than that.
NETWORK = ("lookups", "lookup_ms", "fetch_ms", "upload_ms", "uploads")
_SUMMED = frozenset(("hits", "misses", "compiler_deps_ms", "lookup_ms", "fetch_ms", "upload_ms"))  # else lines count


def parse_statsd(lines) -> dict:
    """The summed counters of a statsd stream. `lines` yields str lines, newline or not."""
    out = dict.fromkeys((*PUBLISHED, *NETWORK, "blocks", "_counted"), 0)
    # `_counted`: lines that named a recc counter; `write_sidecar` drops it, and a file with none is no row
    for line in lines:
        _parse_line(line.rstrip("\r\n"), out)
    return out


def _parse_line(line: str, out: dict) -> None:
    """`line`'s metrics into `out`, left to right: each step ends past all it read (UX-1975, UX-1993)."""
    if len(line) > MAX_LINE:
        out["unparsed_lines"] += 1
        return
    line = line.rstrip()
    at = 0
    starts = [m.start() for m in _KNOWN.finditer(line)]
    while at < len(line):
        found = _NAME.match(line, at)
        cut = _next(starts, at)
        if found and (cut is None or cut >= found.end(1)):  # a name with a known one inside it was cut there
            value, kind, end = found[2], found[3], found.end()
            if value is None:
                tail = _TAGS_END.search(line, end)
                if tail is None:
                    break  # cut in its tags, and no metric ends after them
                value = None if _cut_in_tags(line[end : tail.start()], end, cut) else tail[1]
                kind, end, whole = tail[2], tail.end(), True
            else:
                end = len(line) if line[end : end + 1] == "|" else end  # a sample rate or a dogstatsd tail
                whole = end == len(line) or _NAME.match(line, end)
            if whole:
                if value is None:  # two metrics, one cut: which the value belongs to is not said
                    out["unparsed_lines"] += 1
                else:
                    _count(found[1], value, kind, out)
                at = end
                continue
        if cut is None:
            break
        out["unparsed_lines"] += 1  # what stands before `cut` is a torn metric
        at = cut
    out["unparsed_lines"] += at < len(line)


def _next(starts: list, at: int) -> Optional[int]:
    """The first known name after `at`."""
    index = bisect.bisect_right(starts, at)
    return starts[index] if index < len(starts) else None


def _cut_in_tags(tags: str, at: int, known: Optional[int]) -> bool:
    """Whether a tag run, which begins at `at`, holds a second metric from the name at `known` on. recc writes one tag
    list on each line, so past that name the first key comes again, unless the run was cut before its first `=`. A
    known name with neither is a tag's own value."""
    if known is None or known >= at + len(tags):
        return False
    keys: set = set()
    for piece in tags.split(","):
        key, equals, _value = piece.partition("=")
        if (at > known and key in keys) if equals else (at + len(piece) > known and not keys):
            return True
        if equals:
            keys.add(key)
        at += len(piece) + 1
    return False


def _count(name: str, value: str, kind: str, out: dict) -> None:
    key, wants = _COUNTERS.get(name, (None, None))
    whole = value.split(".", 1)[0].lstrip("0") or "0"  # UX-1992: significant digits
    # UX-1985: the bound reads the text, never its rounded float; UX-1981: a count has no sign
    if key and (kind != wants or value.startswith("-") or len(whole) > len(str(MAX_VALUE)) or int(whole) > MAX_VALUE):
        out["unparsed_lines"] += 1
    elif key:
        out[key] += int(whole) if key in _SUMMED else 1
        if name in _LINES:
            out[_LINES[name]] += 1
        out["_counted"] += 1
