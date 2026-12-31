"""`UX-4240`: what a pilot's `builds.tsv` and `verdicts.tsv` say, class by class.

`examples/ci/bga-pilot.sh` appends a line to each; `docs/guides/pilot.md` says what the columns are. A pull request's lines leave its job only as
an artifact that repeats the lines of the cache, so any number of folders is read as one pilot and a line counts once.
"""

import math
import os
import re
import statistics
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Optional

from .plural import plural
from .project_graph import printable

BUILDS, VERDICTS = "builds.tsv", "verdicts.tsv"
WINDOW = 10  # the last builds that say whether a class has its history: the kit's default band
#: UX-4342: the efficiency gate's 5 points were read on builds of 24 to 40 s; 2 of 17 builds of 8 s were red with nothing slowed.
MIN_WALL_S = 30
_SHOWN = 10
_STAMP = re.compile(r"\d{8}T\d{6}Z(-\d\d)?")
#: What judged a build -> how it is said. The first two are the class's own history, and only they may fail a job.
_JUDGES = {
    "elements": "by each element's own earlier times",
    "band": "by the total time of earlier builds",
    "rule": "by the fixed 1% rule, which fails no job",
}
_OWN_HISTORY = ("elements", "band")
_VERDICTS = {0: "passed", 4: "slower", 5: "less efficient"}
_Class = tuple[str, str]


@dataclass(frozen=True, order=True)
class Build:
    stamp: str
    kind: str
    variant: str
    arm: str  # captured, plain (outside the sample) or unready (bga could not start)
    wall_s: Optional[int]  # None, as `code`: only its verdict was kept
    code: Optional[int]


@dataclass(frozen=True, order=True)
class Verdict:
    judged: str
    code: int

    @property
    def given(self) -> bool:
        return self.judged != "none" and self.code in _VERDICTS

    @property
    def fails_a_job(self) -> bool:
        return self.judged in _OWN_HISTORY and self.code in (4, 5)


class Unreadable(Exception):
    """No pilot here: the message says what was looked for."""


@dataclass
class Pilot:
    builds: dict[Build, Optional[Verdict]]
    folders: int
    torn: set[str]  # lines that are not one of the kit's; artifacts repeat these too


def _rows(path: str, columns: int):
    """Each line and its cells, with no cells where the kit did not write it whole; later columns are a newer kit's."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in filter(str.strip, handle):
                cells = line.rstrip("\r\n").split("\t")
                whole = len(cells) >= columns and _STAMP.fullmatch(cells[0]) and line.endswith("\n")
                yield line, cells if whole else None
    except FileNotFoundError:
        return
    except OSError as error:
        raise Unreadable(f"cannot read {path}: {error.strerror}.") from error


def _number(text: str) -> Optional[int]:
    return int(text) if re.fullmatch(r"[0-9]{1,9}", text) else None


def _read_folder(folder: str, pilot: Pilot, alone: dict) -> None:
    """A verdict goes to the build beside it: two jobs of two folders can share a second, and so a name."""
    here: dict[tuple, Build] = {}
    for line, cells in _rows(os.path.join(folder, BUILDS), 6):
        wall, code = (_number(cells[4]), _number(cells[5])) if cells else (None, None)
        if cells is None or wall is None or code is None:
            pilot.torn.add(line)
            continue
        stamp, kind, variant, arm = cells[:4]
        build = Build(stamp, kind, variant, arm, wall, code)
        pilot.builds.setdefault(build, None)
        if build.arm == "captured":
            here[tuple(cells[:3])] = build
    for line, cells in _rows(os.path.join(folder, VERDICTS), 5):
        code = _number(cells[4]) if cells else None
        if cells is None or code is None:
            pilot.torn.add(line)
            continue
        name = tuple(cells[:3])
        if name in here:
            pilot.builds[here[name]] = Verdict(cells[3], code)
        else:
            alone[name] = Verdict(cells[3], code)


def _place(alone: dict, pilot: Pilot) -> None:
    """A verdict with no build beside it: the one build of its name elsewhere, or a build of which only this was kept."""
    named = defaultdict(list)
    for build in pilot.builds:
        if build.arm == "captured":
            named[build.stamp, build.kind, build.variant].append(build)
    for name, verdict in alone.items():
        found = named[name]
        build = found[0] if len(found) == 1 else Build(name[0], name[1], name[2], "captured", None, None)
        pilot.builds[build] = pilot.builds.get(build) or verdict


def read(roots: list[str]) -> Pilot:
    """Every folder at or under `roots` that holds one of the two files."""

    def refuse(error: OSError) -> None:
        raise Unreadable(f"cannot read {error.filename}: {error.strerror}.")

    pilot = Pilot({}, 0, set())
    seen: set[str] = set()
    alone: dict[tuple, Verdict] = {}
    for root in roots:
        for folder, _, names in os.walk(root, onerror=refuse):
            if BUILDS in names or VERDICTS in names:
                seen.add(os.path.realpath(folder))
                _read_folder(folder, pilot, alone)
    _place(alone, pilot)
    pilot.folders = len(seen)
    if not pilot.builds:
        found = "hold no line of the pilot kit" if seen else f"hold no {BUILDS} and no {VERDICTS}"
        raise Unreadable(f"{', '.join(roots)}: {found}. Name the kit's PILOT_KEEP_DIR, or its downloaded artifacts.")
    return pilot


def overhead(captured: list[int], uncaptured: list[int]) -> Optional[tuple[float, float, float]]:
    """How many times as long a captured build took: the middle of all pairs' ratios (Hodges-Lehmann), and its 95% range.

    None under about 4 builds a side. The two arms are different builds, so the range is wide where the class's builds are unlike.
    """
    ours, theirs = sorted(filter(None, captured)), sorted(filter(None, uncaptured))
    pairs = len(ours) * len(theirs)
    outside = math.floor(pairs / 2 - 1.96 * math.sqrt(pairs * (len(ours) + len(theirs) + 1) / 12))
    if outside < 1:
        return None

    def ranked(rank: int) -> float:
        """The `rank`-th smallest ratio, found by halving: thousands of builds a side are millions of pairs."""
        low, high = 0.0, ours[-1] / theirs[0]
        for _ in range(60):
            middle = (low + high) / 2
            if sum(len(theirs) - bisect_left(theirs, wall / middle) for wall in ours) >= rank:
                high = middle
            else:
                low = middle
        return high

    middle = (ranked((pairs + 1) // 2) + ranked(pairs // 2 + 1)) / 2
    return middle, ranked(outside), ranked(pairs + 1 - outside)


def _more(ratio: float) -> str:
    share = round(abs(ratio - 1) * 100)
    return f"{share}% {'longer' if ratio > 1 else 'less'}" if share else "the same"


def _overhead_line(finished: dict[str, list[Build]]) -> str:
    walls = {arm: [build.wall_s for build in finished[arm] if build.wall_s] for arm in ("captured", "plain")}
    counts = f"{len(walls['captured'])} captured and {len(walls['plain'])} uncaptured builds"
    if not walls["plain"]:
        return "not known: no finished build of this class ran without bga"
    found = overhead(walls["captured"], walls["plain"])
    if found is None:
        return f"not known yet: {counts} are too few"
    middle, low, high = found
    unclear = "; too wide to tell an overhead from none" if low <= 1 <= high else ""
    return f"a captured build took {_more(middle)} (95% range: {_more(low)} to {_more(high)}){unclear}, from {counts}"


def _judged_lines(judged: list[tuple[Build, Verdict]]) -> list[str]:
    lines = []
    by = Counter(verdict.judged for _, verdict in judged)
    for word in sorted(by, key=lambda one: (list(_JUDGES).index(one) if one in _JUDGES else len(_JUDGES), one)):
        codes = Counter(verdict.code for _, verdict in judged if verdict.judged == word)
        said = ", ".join(f"{codes[code]} {named}" for code, named in _VERDICTS.items() if codes[code])
        how = _JUDGES.get(word, f'by "{printable(word)}", a word this bga does not know')
        lines.append(f"{by[word]} {how}: {said}")
    return lines


def _unjudged_line(finished: list[tuple[Build, Optional[Verdict]]]) -> Optional[str]:
    why: Counter = Counter()
    for _, verdict in finished:
        if verdict is None:
            why["with no verdict, as the first build of a class has none"] += 1
        elif verdict.judged == "none":
            why["with too little history to judge by"] += 1
        elif not verdict.given:
            why[f"where the comparison was refused or failed (exit {verdict.code})"] += 1
    return ", ".join(f"{count} {said}" for said, count in why.items()) or None


def _history_lines(finished: list[tuple[Build, Optional[Verdict]]]) -> list[str]:
    last = [verdict for _, verdict in finished[-WINDOW:]]
    own = [verdict for verdict in last if verdict and verdict.given and verdict.judged in _OWN_HISTORY]
    if len(last) < WINDOW:
        lines = [f"not known yet: {plural(len(last), 'captured build')} finished, {WINDOW} are needed to say"]
    elif len(own) == WINDOW:
        lines = [f"yes: each of the last {WINDOW} captured builds was judged by the class's own history"]
        walls = [build.wall_s for build, _ in finished[-WINDOW:] if build.wall_s is not None]
        if walls and (usual := statistics.median(walls)) < MIN_WALL_S:
            lines = [
                f"no: its builds take {int(usual)} s, and under {MIN_WALL_S} s a second that comes and goes fails the total or the "
                "efficiency gate with nothing slowed"
            ]
    else:
        lines = [f"no: {len(own)} of the last {WINDOW} captured builds were judged by the class's own history"]
        lines.append("PILOT_ENFORCE=on would let the others pass, whatever they took")
    if any(verdict.judged == "band" for verdict in own):
        lines.append("total times are a fair measure only where each build builds the same elements")
    return lines


def _class_lines(named: _Class, builds: list[tuple[Build, Optional[Verdict]]]) -> list[str]:
    arms = Counter(build.arm for build, _ in builds)
    done = [(build, verdict) for build, verdict in builds if build.code == 0]
    finished: dict[str, list[Build]] = defaultdict(list)
    for build, _ in done:
        finished[build.arm].append(build)
    ours = [(build, verdict) for build, verdict in done if build.arm == "captured"]
    judged = [(build, verdict) for build, verdict in ours if verdict and verdict.given]
    red = [(build, verdict) for build, verdict in judged if verdict.fails_a_job]
    lost = sum(build.code is None for build, _ in builds)
    unfinished = arms["captured"] - len(ours) - lost
    ended = f", {unfinished} of them failed or cancelled and not counted below" if unfinished else ""
    rows: list[tuple[str, list[str]]] = [("captured", [f"{arms['captured']}{ended}"])]
    if lost:
        rows.append(("end unknown", [f"{lost} of them: a verdict with no line in {BUILDS}, not counted below"]))
    rows.append(("uncaptured", [f"{arms['plain']}, left out by the sample"]))
    if arms["unready"]:
        rows.append(("bga not run", [f"{arms['unready']}: its setup failed or the recording did not begin"]))
    rows.append(("judged", [f"{len(judged)} of {len(ours)}", *(f"  {line}" for line in _judged_lines(judged))]))
    rows.append(("not judged", [_unjudged_line(ours) or "0"]))
    rows.append(("would fail", [f"{len(red)} with PILOT_ENFORCE=on", *_red_lines(red)]))
    rows.append(("overhead", [_overhead_line(finished)]))
    rows.append(("can enforce", _history_lines(ours)))
    kind, variant = map(printable, named)
    lines = [f"{kind}, {variant}: {plural(len(builds), 'build')}"]
    for label, said in rows:
        lines += [f"  {label if at == 0 else '':<13}{line}" for at, line in enumerate(said)]
    return lines


def _red_lines(red: list[tuple[Build, Verdict]]) -> list[str]:
    lines = [f"  {build.stamp}  {_VERDICTS[verdict.code]}" for build, verdict in red[-_SHOWN:]]
    more = len(red) - len(lines)
    return [f"  the last {_SHOWN}, after {more} earlier:", *lines] if more else lines


def _when(stamp: str) -> str:
    return f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"


def render(pilot: Pilot) -> str:
    classes: dict[_Class, list] = defaultdict(list)
    for build in sorted(pilot.builds, key=lambda one: (one.stamp, one.kind, one.variant)):
        classes[build.kind, build.variant].append((build, pilot.builds[build]))
    stamps = [build.stamp for build in pilot.builds]
    folders = f", from {pilot.folders} folders" if pilot.folders > 1 else ""
    lines = [f"The pilot: {plural(len(stamps), 'build')}, {_when(min(stamps))} to {_when(max(stamps))}{folders}"]
    for named in sorted(classes, key=lambda one: (-len(classes[one]), one)):
        lines += ["", *_class_lines(named, classes[named])]
    if pilot.torn:
        lines += ["", f"Not read: {plural(len(pilot.torn), 'line')} that the kit did not write whole."]
    return "\n".join(lines)
