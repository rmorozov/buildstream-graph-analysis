"""UX-596: build seconds in the unit the reader argues in.

R8 funds infrastructure and argues in engineer-hours or in currency;
every price `bga` prints is in build seconds. The conversion is one
multiplication, which is why this is an item about honesty rather than
about arithmetic.

**No default rate.** A made-up rate presented as a figure is the
anecdote this replaces. With nothing supplied, a saving is priced in
core-hours alone, and not at all where no CPU count was recorded.

**Every converted figure names the rate that converted it**, inline. A
converted figure travels alone - pasted into an issue, screenshotted
into a deck - and one that arrived without its rate reads as something
this tool measured.

**Not in the payload.** The rate is the reader's input, not this run's
measurement, so writing it into `analyze/v5` would put an input inside a
schema-described record of what was observed. The seconds are published;
the multiplication is a rendering.

**Supplied through the environment**, once in a CI config, and in no
help: core-hours need no setting (`UX-3735`).
"""

import os
import re
from typing import Optional

from ..build_rate import agent_hours_per_day

ENV_VAR = "BGA_RATE"

# `<amount> <unit>/<denominator>`. Two denominators, both an hour of
# this build's wall clock, kept apart because they are different
# arguments: what the runner cost, and what the wait cost.
DENOMINATORS = ("machine-hour", "build-hour")

_GRAMMAR = re.compile(r"^\s*(-?[0-9]+(?:\.[0-9]+)?)\s+([^/\s]+)\s*/\s*([a-z-]+)\s*$")

#: What a build is taken to reserve; `decision.js` says it in the same words.
_CPUS = {
    "cpu_budget": "the {} CPUs declared for this build",
    "host_cpu_count": "this host's {} logical CPUs, as if the build had them to itself",
}

_EXAMPLE = "90 USD/machine-hour"
MAX_AMOUNT = 1e12


def parse(text: str) -> dict:
    """The supplied string, or an `error` saying why it was not used.

    A malformed rate is **named, not swallowed**: silence here is
    indistinguishable from no rate at all, and a reader who set one and
    got the unconverted report would have no way to learn why.
    """
    match = _GRAMMAR.match(text or "")
    if not match:
        return {
            "error": f"{ENV_VAR}={text!r} is not "
            f"`<amount> <unit>/<{'|'.join(DENOMINATORS)}>` "
            f"(for example `{_EXAMPLE}`)"
        }
    amount, unit, per = match.group(1), match.group(2), match.group(3)
    if per not in DENOMINATORS:
        return {
            "error": f"{ENV_VAR}={text!r} is per {per!r}; this converts "
            f"build seconds, so the denominator has to be one "
            f"of {', '.join(DENOMINATORS)}"
        }
    if float(amount) <= 0:
        return {"error": f"{ENV_VAR}={text!r} is not a positive rate"}
    if float(amount) > MAX_AMOUNT:
        return {"error": f"{ENV_VAR} is over {MAX_AMOUNT:.0e} {unit} an hour, which is no rate"}
    return {"amount": float(amount), "unit": unit, "per": per, "text": f"{amount} {unit}/{per}"}


def supplied(environ=None) -> Optional[dict]:
    """The reader's rate, or `None` when they supplied none."""
    raw = (environ if environ is not None else os.environ).get(ENV_VAR)
    return parse(raw) if raw else None


def convert(duration_us: float, rate: dict) -> float:
    return duration_us / 3_600_000_000 * rate["amount"]


def _amount(value: float) -> str:
    return f"{value:,.2f}" if abs(value) >= 0.01 else f"{value:.3g}"


def phrase(duration_us: float, rate: dict) -> str:
    """The converted figure with the rate that converted it, welded on.

    One function, so no surface can print half of it - which is the
    whole guard this item asks for.
    """
    return f"{_amount(convert(duration_us, rate))} {rate['unit']} at {rate['text']}"


def cores_held(instance: Optional[dict]) -> Optional[dict]:
    """The CPUs a build is priced at, `{count, source}`, as `analyzer` publishes them."""
    return (instance or {}).get("priced_cpus")


def core_hours(duration_us: float, cores: dict) -> str:
    """The compute that much of the machine's time is, to three figures and four decimals; `decision.js` says it in the same words."""
    value = duration_us / 3_600_000_000 * cores["count"]
    if 0 < value < 0.00005:
        return "under 0.0001 core-hours"
    return f"{f'{value:,.0f}' if value >= 100 else f'{round(value, 4):.3g}'} core-hours"


def priced(saving_us: float, supplied: Optional[dict], builds: Optional[dict], cores: Optional[dict]) -> str:
    """One duration in the machine's core-hours, at the rate the reader supplied, and what a day of it is."""
    said = [core_hours(saving_us, cores)] if cores else []
    if supplied:
        said.append(phrase(saving_us, supplied))
    if builds:
        day = f"{_amount(agent_hours_per_day(saving_us, builds['per_day']))} agent-hours"
        if cores:
            day = f"{core_hours(saving_us * builds['per_day'], cores)} ({day})"
        said.append(f"{day} a day at {builds['per_day']:g} builds/day")
    return "; ".join(said)


def preambles(supplied: Optional[dict], builds: Optional[dict], cores: Optional[dict]) -> list[str]:
    """Where each figure's factor comes from: measured, supplied or declared."""
    said = [f"core-hours: an estimate, time x {_CPUS[cores['source']].format(cores['count'])}"] if cores else []
    if supplied:
        said.append(preamble(supplied))
    if builds:
        said.append(f"rate: {builds['per_day']:g} builds/day, {builds['source']} - never counted")
    return said


def preamble(rate: dict) -> str:
    return f"rate: {rate['text']} - an input you supplied ({ENV_VAR}), not anything this run measured"
