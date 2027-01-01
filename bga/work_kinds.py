"""UX-4664: what kinds of work an element's CPU went to, and what the build drops to with less of one - `bga whatif --left KIND=SHARE`.

Plane 2 times each program an element ran, and a program is one kind of work. An element is taken to shrink with its CPU, and
the run is replayed at its own builders with the shorter elements in it.
"""

import argparse
import re
from collections.abc import Iterable, Mapping
from typing import Optional

from . import shown as qty
from .plural import plural

#: `kind -> (its name, its programs)`; `REST` is what no line names.
KINDS: dict[str, tuple[str, str]] = {
    "compile": (
        "Compiling",
        "cc1 cc1plus cc1obj cc1objplus f951 cc c++ gcc g++ gfortran clang clang++ rustc cargo cargo-cbuild build-script-build "
        "build_script_build valac lt-valac javac go compile ghc",
    ),
    "lto": ("Link-time optimization", "lto1 lto-wrapper"),
    "assemble": ("Assembling", "as nasm yasm"),
    "link": ("Linking", "ld ld.bfd ld.gold ld.lld lld gold mold collect2 ar ranlib gcc-ar gcc-ranlib llvm-ar"),
    "docs": (
        "Docs and translations",
        "xsltproc doxygen sphinx-build gtkdoc-scan makeinfo man-generator xmllint xmlcatalog msgfmt msgmerge xgettext",
    ),
    "strip": (
        "Stripping and debug files",
        "strip objcopy dwz debugedit eu-elfcompress eu-strip freedesktop-sdk-stripper nm gcc-nm readelf",
    ),
}
REST = "rest"
NAMES = {**{kind: name for kind, (name, _) in KINDS.items()}, REST: "Scripts and the rest"}
_OF = {program: kind for kind, (_, programs) in KINDS.items() for program in programs.split()}
#: `x86_64-unknown-linux-gnu-gcc` and `clang-20` are `gcc` and `clang`.
_TRIPLE = re.compile(
    r"^(?:x86_64|i[3-6]86|aarch64|arm\w*|riscv\w*|powerpc\w*|ppc\w*|s390x|loongarch\w*)-(?:[\w.]+-){1,3}(?=[a-z])"
)
_VERSION = re.compile(r"-\d+(?:\.\d+)*$")

CONVENTION = (
    "An element is taken to shrink with its CPU, and the run is replayed at its own builders, in the order it started its elements; "
    "every other element keeps its recorded length. Work that is left out can come back elsewhere: without link-time optimization the compiler does part of it itself, so "
    "the gain is at most this. A re-capture is still the ground truth."
)


def kind_of(program: str) -> str:
    """The kind of work a program is: by its name, with no target triple before it and no version after it."""
    for name in (program, _VERSION.sub("", program), _TRIPLE.sub("", _VERSION.sub("", program))):
        if name in _OF:
            return _OF[name]
    return REST


#: CPU the kernel charged an element and no program of it reported: no kind of work, and always left.
UNSEEN = "unseen"


def _unattributed(native_report: Optional[Mapping]) -> bool:
    return ((native_report or {}).get("element_attribution") or {}).get("reliable") is False


def cpu_by_kind(native_report: Optional[Mapping]) -> dict[str, dict[str, int]]:
    """`{element: {kind: cpu_us}}` of the elements whose programs were read and took CPU, `UNSEEN` among the kinds; none of an
    element with most of its CPU unseen, or where the report cannot tell the elements apart."""
    costs = None if _unattributed(native_report) else (native_report or {}).get("binary_cost")
    charged = ((native_report or {}).get("cpu_time") or {}).get("per_element") or {}
    out: dict[str, dict[str, int]] = {}
    for uid, cost in costs.items() if isinstance(costs, dict) else ():
        spent: dict[str, int] = {}
        for row in cost.get("binaries") or []:
            if row.get("cpu_us"):
                kind = kind_of(row["binary"])
                spent[kind] = spent.get(kind, 0) + int(row["cpu_us"])
        seen = sum(spent.values())
        unseen = max(0, int((charged.get(uid) or {}).get("kernel_cpu_us") or 0) - seen)
        if spent and unseen <= seen:
            out[uid] = {**spent, UNSEEN: unseen} if unseen else spent
    return out


def asked(text: str) -> tuple[str, float]:
    """`lto=0.5` as its kind and the share of it that is left."""
    kind, _, share = text.partition("=")
    try:
        left = float(share)
    except ValueError:
        left = -1.0
    if kind not in NAMES or not 0 <= left <= 1:
        raise argparse.ArgumentTypeError(
            f"{text!r} is not KIND=SHARE: a kind is {', '.join(NAMES)}, and a share is 0 to 1"
        )
    return kind, left


def shares_left(work: Mapping[str, Mapping[str, int]], left: Mapping[str, float]) -> dict[str, float]:
    """`{element: the share of its build that stays}` for the elements that get shorter."""
    out = {}
    for uid, spent in work.items():
        gone = sum(cpu_us * (1 - left.get(kind, 1.0)) for kind, cpu_us in spent.items())
        if gone > 0:
            out[uid] = 1 - gone / sum(spent.values())
    return out


def _refusal(check: str, elements: Iterable[str], sentence: str) -> list[dict]:
    return [{"check": check, "elements": list(elements), "sentence": sentence}]


def _refused(native_report, work, selected, left) -> list[dict]:
    if all(share == 1 for share in left.values()):
        return []  # nothing is asked of any program
    if why := (native_report or {}).get("plane2_refusal"):
        return _refusal("no_programs_read", selected, f"{str(why).rstrip('.')}.")
    if _unattributed(native_report):
        return _refusal(
            "no_programs_read",
            selected,
            "The capture could not tell which element a program ran for, so no element's kinds of work are known.",
        )
    if not work:
        return _refusal(
            "no_programs_read",
            selected,
            "Nothing was read inside the elements of this run, so their kinds of work are not known.",
        )
    costs = (native_report or {}).get("binary_cost") or {}
    if hidden := [uid for uid in selected if uid not in work and (costs.get(uid) or {}).get("binaries")]:
        return _refusal(
            "no_programs_read",
            hidden,
            f"Most of the CPU of {', '.join(hidden)} was in programs the capture did not see, so its kinds of work are not known.",
        )
    if unread := [uid for uid in selected if uid not in work]:
        return _refusal(
            "no_programs_read",
            unread,
            f"No program of {', '.join(unread)} was read, so its kinds of work are not known.",
        )
    return []


def answer(analyzer, native_report, left: Mapping[str, float], document: dict, edges: list[tuple[str, str]]) -> dict:
    """The `left` of the `whatif/v1` `document`: less of some kinds of work in the elements it selects, or in every one where it
    selects none, and the `edges` dropped with it, as one change."""
    from .edge_whatif import build_durations, replayed_with

    work, selected = cpu_by_kind(native_report), document["selected"]
    refusals = [] if document["refusals"] else _refused(native_report, work, selected, left)
    found = {
        "kinds": dict(left),
        "every_element": not selected,
        "dropped": [list(edge) for edge in edges],
        "refusals": refusals,
        "projected": None,
    }
    scheduler = getattr(analyzer, "replay_scheduler", None)
    if refusals or document["refusals"] or scheduler is None:
        return found
    took = build_durations(scheduler.tasks)
    shares = shares_left({uid: work[uid] for uid in selected or work if uid in work and uid in took}, left)
    replay = replayed_with(analyzer.graph, scheduler, edges, shares)
    if replay is None:
        return found
    after = {uid: round(took[uid] * share) for uid, share in shares.items() if uid not in replay["pruned"]}
    found["projected"] = {
        **replay,
        "elements": [
            {"element": uid, "duration_us": took[uid], "after_us": after[uid]}
            for uid in sorted(after, key=lambda uid: (after[uid] - took[uid], uid))
        ],
        "not_read": len(set(took) - set(work)),
    }
    return found


#: How many of the elements that get shorter the text names.
_SHOWN = 5


def render(document: dict) -> list[str]:
    """The answer as text."""
    left, selected = document["left"], document["selected"]
    kinds = ", ".join(f"{NAMES[kind].lower()} at {share:.0%}" for kind, share in left["kinds"].items())
    where = ", ".join(selected) if selected else "every element whose programs were read"
    also = "".join(f", without {p} -> {s}" for p, s in left["dropped"])
    lines = [f"What if this much of the work were left: {kinds}, in {where}{also}"]
    lines += [f"  Refused: {refusal['sentence']}" for refusal in [*document["refusals"], *left["refusals"]]]
    projected = left["projected"]
    if not projected:
        return lines
    before, after = (qty.duration(projected[key]) for key in ("baseline_makespan_us", "makespan_after_us"))
    kept, at = projected["kept_elements_us"], f"At this run's {plural(projected['builders'], 'builder')}"
    if kept is not None:
        lines.append(f"  {at}, as runtime edges with every element still built: {before} -> {qty.duration(kept)}")
        at = "Deleted outright"
    lines.append(f"  {at}: {before} -> {after} ({_saved(projected['saving_us'])})")
    lines.append(
        f"  On the critical path alone: {qty.duration(projected['chain_us'])} -> {qty.duration(projected['chain_after_us'])}"
    )
    if entering := projected["entering"]:
        lines.append(f"  The critical path then takes in {_named(entering)}")
    if pruned := projected["pruned"]:
        lines.append(f"  No longer built: {_named(pruned)}")
    rows = projected["elements"]
    lines += [
        f"    {row['element']}: {qty.duration(row['duration_us'])} -> {qty.duration(row['after_us'])}"
        for row in rows[:_SHOWN]
    ]
    if len(rows) > _SHOWN:
        lines.append(f"    and {plural(len(rows) - _SHOWN, 'more element')} that would be shorter")
    if not selected and projected["not_read"]:
        lines.append(
            f"  {plural(projected['not_read'], 'built element')} had too little of their CPU read, and stay as they were."
        )
    return [*lines, f"  {document['convention']}"]


def _saved(saving_us: int) -> str:
    if saving_us >= 0:
        return f"saves {qty.duration(saving_us)}"
    return f"{qty.duration(-saving_us)} longer: a shorter build then lets another in first"


def _named(names: list[str]) -> str:
    return ", ".join(names[:_SHOWN]) + (f" and {len(names) - _SHOWN} more" if len(names) > _SHOWN else "")
