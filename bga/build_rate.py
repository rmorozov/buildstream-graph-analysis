"""UX-1276: the project's declared build rate, `.bga/config`'s hand-edited `builds_per_day`, or `None`."""

import os
from typing import Optional

from . import run_store

CONFIG_KEY = "builds_per_day"
SOURCE = "declared in .bga/config"
MAX_PER_DAY = 1_000_000_000  # past it a typing slip, and past 1e308 no float


def build_rate(project: str) -> Optional[dict]:
    """`{per_day, source}` for a positive declared rate; `None` when undeclared or not a number."""
    declared = run_store.read_config(project).get(CONFIG_KEY)
    if isinstance(declared, bool) or not isinstance(declared, (int, float)):
        return None
    if not 0 < declared <= MAX_PER_DAY:
        return None
    return {"per_day": declared, "source": SOURCE}


def of_run(run: str) -> Optional[dict]:
    """The declared rate of the project that holds this run; `None` for a run outside any, a bundle's copy included."""
    project = run_store.project_root(os.path.abspath(run))
    return build_rate(project) if project else None


def agent_hours_per_day(saving_us: float, per_day: float) -> float:
    """A saving of one build, in agent-hours a day at the declared rate."""
    return saving_us / 1e6 * per_day / 3600
