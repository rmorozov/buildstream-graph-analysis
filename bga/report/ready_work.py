"""What the report says about idle capacity that had work ready."""

from ..findings import _plane2_hint_after_proposal
from ..ingest.models import AnalysisResult


def ready_work_lever(result: AnalysisResult) -> str:
    """UX-3725: whether more builders would take the ready work, as this report's own recommendations have it."""
    recommendation = getattr(result, 'capacity_recommendation', None) or {}
    pool = getattr(result, 'builder_pool_recommendation', None) or {}
    readings = [
        ('capacity recommendation', recommendation.get('recommended_builders'), recommendation.get('builders')),
        ('Builders line', pool.get('builders'), (pool.get('configured') or (None,))[0]),
    ]
    readings = [(name, count, had) for name, count, had in readings if count is not None and had]
    for name, count, had in readings:
        if count <= had:
            return f"but more builders is not the lever: the {name} supports {count}, and this run had {had}."
    if (getattr(result, 'capacity_verdict', None) or {}).get('oversubscribed'):
        return "but more builders is not the lever: this run is already oversubscribed (see Violations)."
    held = _plane2_hint_after_proposal(result, 'resource_wait_us')
    if held:
        return f"but more builders is not the first step: {held}"
    if readings:
        name, count, had = readings[0]
        return f"and more builders may take it: the {name} supports {count}, and this run had {had}. Time that before keeping it."
    return "and nothing here measured whether more builders would take it: `bga sweep` estimates the payoff."
