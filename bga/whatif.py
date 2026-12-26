"""UX-230: what if you could choose the fixes.

`UX-219` draws the published optimization plan as the fixed sequence the
pipeline projects. The fourth external review's sketch - checkboxes,
pick your subset, see the projected build - is the interaction R8 brings
to a prioritisation meeting, and its own warning is the constraint:
**this must not pretend to simulate.**

A page that summed per-element savings would be wrong the moment two
fixes share a chain, which is exactly why the pipeline's projection
exists. `UX-219` measured the gap on the golden fixture: the published
`makespan_after_us` differs from `total - cumulative_saving_us` at every
step. So the arithmetic lives here, in the same
`compute_joint_saving` `bga analyze` already calls, and the page asks
rather than computes - the transport pattern `bga blast` established.

What this refuses, and why:

- **An element the graph does not know.** Named rather than dropped: a
  subset silently missing a member projects a different question from
  the one that was asked.
- **An element with no measured duration.** Zeroing an unmeasured
  element is not a projection, it is a guess about a number nobody
  took.
- **An empty selection.** Zero elements is not "no change projected",
  it is no question - and the two read very differently beside a
  makespan.

The convention is `UX-74`'s and unchanged: *fixed* means the element
becomes instant, over this run's measured durations, with nothing else
about the build assumed to change. It is an upper bound, not a
forecast, and the payload says so.
"""

from collections.abc import Sequence
from difflib import SequenceMatcher, get_close_matches
from typing import Optional

from . import schemas
from .plural import plural
from .report import rate

# What `fixed` means here, published with every answer so a figure that
# travels keeps its assumption attached.
CONVENTION = (
    "A structural projection over this run's measured durations: "
    "\"fixed\" means the element becomes instant and nothing else about "
    "the build changes. An upper bound on what the selection can be "
    "worth, not a forecast - a re-capture is still the ground truth."
)


#: UX-2841: the capacity-bound run's, where the chain alone is no bound: a full slot is worth more than it says.
CONVENTION_AT_BUILDERS = (
    "This build is short of slots, so the first figure replays the run at its own builder, download and upload slots "
    "with the selected builds instant. Every other build keeps its recorded length; with fewer neighbours they would "
    "run faster. The second is the critical path alone, as if every ready element had a slot. A re-capture is still "
    "the ground truth."
)


def project(result, graph, elements: Sequence[str]) -> dict:
    """`whatif/v1`: what the build drops to if all of `elements` were
    fixed together.

    Takes the analysed result and the graph rather than a run directory,
    so the page's transport and `bga whatif` reach the same function
    with the same inputs - the property the acceptance asserts
    byte-for-byte. The graph is a separate argument because
    `AnalysisResult` does not carry one: it is the analyzer's, and
    passing it explicitly is better than a second load that could
    disagree with the durations beside it.
    """
    from .graph.edg import compute_critical_path, compute_joint_saving

    durations = _durations(result)
    selected = [str(uid) for uid in elements]

    refusals = _refusals(graph, durations, selected)
    known = {getattr(element, 'uid', element) for element in (getattr(graph, 'elements', None) or [])} | set(durations)
    document = {
        "run_id": getattr(result, 'run_id', None),
        "selected": selected,
        "total_duration_us": getattr(result, 'total_duration_us', None),
        "convention": CONVENTION,
        "refusals": refusals,
        "projected": None,
        "namesakes": {uid: found for uid in selected if uid in known and (found := namesakes(uid, known))},
    }
    if refusals or graph is None:
        return schemas.stamp(document, schemas.WHATIF)

    baseline, _path = compute_critical_path(graph, durations)
    saving = compute_joint_saving(graph, durations, selected)
    document["projected"] = {
        "baseline_makespan_us": int(baseline),
        "joint_saving_us": int(saving),
        "makespan_after_us": int(baseline) - int(saving),
        # The number a page would otherwise reach for, published beside
        # the real one so the difference is visible rather than
        # reproduced: this is what "just adding the savings" would say.
        "sum_of_individual_us": _sum_of_individual(graph, durations, selected),
    }
    return schemas.stamp(document, schemas.WHATIF)


def _durations(result) -> dict[str, int]:
    durations = (getattr(result, 'signals', None) or {}).get('element_durations')
    return dict(durations or {})


def _sum_of_individual(graph, durations, selected) -> int:
    """What each element is worth *alone*, added up.

    Published as the wrong answer, deliberately. `UX-219`'s Out of Scope
    section says a page must not add savings; publishing the sum beside
    the joint projection is how a reader sees *why* - on a shared chain
    the two differ, and the difference is the whole finding.
    """
    from .graph.edg import compute_realizable_savings

    savings = compute_realizable_savings(graph, durations, list(selected))
    return int(sum(savings.get(uid, 0) for uid in selected))


def did_you_mean(name: str, known) -> list[str]:
    """Junction-qualified uids whose last `:` component is `name`, all of them, sorted."""
    return sorted(uid for uid in known if uid.rsplit(":", 1)[-1] == name)


def namesakes(name: str, known) -> list[str]:
    """UX-2188: for a top-level name, the junction-qualified uids it also ends, sorted."""
    return [] if ":" in name else [uid for uid in did_you_mean(name, known) if ":" in uid]


def nearest(name: str, known) -> list[str]:
    """The three uids spelled most like `name`, nearest first; `.bst`, which every uid has, and the directory do not count."""

    def spellings(uid: str) -> tuple[str, str]:
        whole = uid.removesuffix(".bst")
        return whole, whole.rsplit(":", 1)[-1].rsplit("/", 1)[-1]

    by_spelling: dict[str, set] = {}
    for uid in known:
        for spelling in spellings(uid):
            by_spelling.setdefault(spelling, set()).add(uid)
    found = [
        (-SequenceMatcher(None, asked, match).ratio(), uid)
        for asked in set(spellings(name))
        for match in get_close_matches(asked, sorted(by_spelling), n=6, cutoff=0.5)
        for uid in by_spelling[match]
    ]
    return list(dict.fromkeys(uid for _, uid in sorted(found)))[:3]


def _suggestion(name: str, known) -> str:
    if matches := did_you_mean(name, known):
        return f" Did you mean {', '.join(matches)}?"
    return f" Nearest to {name}: {', '.join(nearest(name, known)) or 'none'}."


def _suggestions(unknown, known) -> str:
    return "".join(_suggestion(name, known) for name in unknown)


def _refusals(graph, durations, selected) -> list[dict]:
    if not selected:
        return [
            {
                "check": "empty_selection",
                "elements": [],
                "sentence": "No elements selected: that is not a question "
                "about this build, and a makespan beside it "
                "would read as an answer.",
            }
        ]
    known = {getattr(element, 'uid', element) for element in (getattr(graph, 'elements', None) or [])}
    known |= set(durations)
    unknown = [uid for uid in selected if uid not in known]
    if unknown:
        return [
            {
                "check": "unknown_element",
                "elements": unknown,
                "sentence": f"Not in this run's graph: {', '.join(unknown)}. "
                f"A subset quietly missing a member projects a "
                f"different question from the one asked." + _suggestions(unknown, known),
            }
        ]
    unmeasured = [uid for uid in selected if not durations.get(uid)]
    if unmeasured:
        return [
            {
                "check": "no_measured_duration",
                "elements": unmeasured,
                "sentence": f"No measured duration: {', '.join(unmeasured)}. "
                f"Zeroing an unmeasured element is a guess about "
                f"a number nobody took, not a projection.",
            }
        ]
    return []


def _saved(saving_us: int) -> str:
    """A replay's signed saving; list scheduling can end later with a shorter build in it."""
    if saving_us >= 0:
        return f"saves {saving_us / 1e6:.3f}s"
    return f"{-saving_us / 1e6:.3f}s longer: the builders then start the other builds in a worse order"


def render(document: dict, builds: Optional[dict] = None, cores: Optional[dict] = None) -> list[str]:
    """The answer as text. One renderer, so `bga whatif` and
    `bga whatif --format json` cannot describe one selection two ways."""
    chosen = ", ".join(document["selected"]) or "(nothing selected)"
    lines = [f"What if these were fixed: {chosen}"]
    for uid, found in (document.get("namesakes") or {}).items():
        lines.append(f"  {uid} is the top project's; junctions ship the same name too: {', '.join(found)}")
    for refusal in document.get("refusals") or []:
        lines.append(f"  Refused: {refusal['sentence']}")
    projected = document.get("projected")
    if projected:
        slots = projected.get("at_builders")
        if slots:
            lines.append(
                f"  At this run's {plural(slots['builders'], 'builder')}: {slots['baseline_makespan_us'] / 1e6:.3f}s -> "
                f"{slots['makespan_after_us'] / 1e6:.3f}s ({_saved(slots['saving_us'])})"
            )
        lines.append(
            f"  {'On the chain alone: ' if slots else 'Makespan '}{projected['baseline_makespan_us'] / 1e6:.3f}s -> "
            f"{projected['makespan_after_us'] / 1e6:.3f}s "
            f"(saves {projected['joint_saving_us'] / 1e6:.3f}s)"
        )
        if projected["sum_of_individual_us"] != projected["joint_saving_us"]:
            # Not "they share a chain": the sum can also be *larger*
            # than the joint figure when the elements sit on parallel
            # branches and the projection takes a maximum. Which of the
            # two holds is a property of this graph, and the numbers
            # beside each other say it without the renderer guessing.
            lines.append(
                f"  Their individual savings add up to "
                f"{projected['sum_of_individual_us'] / 1e6:.3f}s, which is "
                f"not what they are worth together "
                f"({projected['joint_saving_us'] / 1e6:.3f}s) - what one "
                f"fix is worth depends on the others."
            )
        lines.extend(_compute_cost(projected, builds, cores))
        lines.append(f"  {document['convention']}")
    return lines


def _compute_cost(projected: dict, builds: Optional[dict], cores: Optional[dict]) -> list[str]:
    """`UX-611`: the projected saving in core-hours, and in the unit the reader supplied.

    Through `report.rate` - the converter the headline and the plan
    already call - so a saving is priced by one rule and not two.
    """
    supplied = rate.supplied()
    if supplied is None and builds is None and cores is None:
        return []
    refused = []
    if supplied and supplied.get("error"):
        # Named rather than swallowed: silence here is indistinguishable
        # from having supplied no rate at all.
        refused = [f"  Compute cost: not applied: {supplied['error']}"]
        supplied = None
        if builds is None and cores is None:
            return refused
    saving_us = (projected.get("at_builders") or {}).get("saving_us", projected["joint_saving_us"])
    if saving_us < 0:
        return [*refused, "  Compute cost: nothing, this selection saves no time."]
    return [
        *refused,
        f"  Compute cost: saves {saving_us / 1e6:.3f}s = {rate.priced(saving_us, supplied, builds, cores)}",
        *(f"    {said}" for said in rate.preambles(supplied, builds, cores)),
    ]
