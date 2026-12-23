"""UX-2900: the `Next:` block the analysis commands end in, in the step shape `compute_next_steps` publishes.

A producer that cannot spell a command exactly returns no step.
"""

import json
import os
import shlex

from .findings import _store_paths, _wrapper_command, run_token
from .plural import plural


def step(step_id: str, reason: str, argv: list, follows_from: str) -> dict:
    return {'id': step_id, 'reason': reason, 'argv': argv, 'follows_from': follows_from}


def render(steps: list) -> list[str]:
    """`Next:` then two lines a step; nothing at all for no steps."""
    if not steps:
        return []
    lines = ['Next:']
    for entry in steps:
        lines += [f"  {entry['reason']}", f"    {shlex.join(entry['argv'])}"]
    return lines


def appended(text: str, steps: list) -> str:
    """`text` with the `Next:` block last."""
    block = render(steps)
    return "\n".join([text, "", *block]) if block else text


def _store(run_dir: str) -> tuple[str, bool]:
    """`_store_paths` with the project absolute, or `''` outside a store."""
    project, in_store = _store_paths(run_dir)
    return (os.path.abspath(project) if project else ''), in_store


def _spelled(run_dir: str) -> tuple[str, str]:
    """The run as a step spells it, and the sentence that says where a store alias resolves."""
    run = run_token(run_dir)
    return run, f" Run it in {_store(run_dir)[0]}." if run != run_dir else ""


def _spans(run_dir: str) -> list:
    """`(element uid, duration)` per task of the run's trace; `[]` where it cannot be read."""
    try:
        with open(os.path.join(run_dir, 'trace.json'), encoding='utf-8') as handle:
            return [(span['task_key'].split('|')[0], span.get('dur_us')) for span in json.load(handle)['spans']]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _measured(run_dir: str) -> set:
    """The elements `whatif` can zero: it refuses one with no measured duration."""
    return {uid for uid, duration in _spans(run_dir) if duration}


def _churn_reads(project: str, element: str) -> bool:
    """Whether `bga churn --target ELEMENT` reads `project`: a git checkout holding the element's own file."""
    from .blast import _element_path_of
    from .churn import _checkout

    element_path = _element_path_of(project)
    if element_path is None or ':' in element or not os.path.isfile(os.path.join(project, element_path, element)):
        return False
    try:
        _checkout(project)
    except RuntimeError:
        return False
    return True


def blast_steps(answer: dict, run_dir: str, project: str, named=None) -> list:
    """`UX-2901`: what fixing the element is worth, and how often it changes; `named` is `--project`."""
    direct = answer.get('direct_elements') or []
    if answer.get('read_from') != 'run' or not direct:
        return []
    element = direct[0]
    run, where = _spelled(run_dir)
    which = ""
    if answer['resolved_as'] != 'element':
        which = f"{element} is the first of {plural(len(direct), 'element')} `{answer['target']}` resolved to. "
    steps = []
    if element in _measured(run_dir):
        reason = f"{which}What making {element} instant would save this build.{where}"
        steps.append(step('price-the-element', reason, ['bga', 'whatif', run, '--element', element], 'direct_elements'))
    if _churn_reads(project, element):
        argv = ['bga', 'churn', *([named] if named else []), '--target', element]
        reason = f"{which if not steps else ''}How often {element} changes, from the git log."
        steps.append(step('how-often-it-changes', reason, argv, 'direct_elements'))
    return steps


def _measure_again(run_dir: str, instance: dict) -> list:
    """`analyze`'s own measure-again step: only in a store, and only with recorded targets."""
    project, in_store = _store(run_dir)
    targets = [t for t in instance.get('targets') or [] if t]
    if not in_store or not targets:
        return []
    build = _wrapper_command(run_dir) or ['bst', 'build', *targets]
    reason = f"Make the change, then capture it the same way — run it in {project}."
    return [step('measure-again', reason, ['bga', 'snapshot', '--', *build], 'run_instance.targets')]


#: How many selected elements get a step of their own.
SELECTION_STEPS = 3


def whatif_steps(document: dict, run_dir: str, instance: dict) -> list:
    """`UX-2902`: what each fix rebuilds - a dropped edge is an edit to its successor. None after a refusal."""
    edges = document.get('edges')
    if not (edges or document).get('projected'):
        return []
    run, where = _spelled(run_dir)
    changed = [*document['selected'], *(successor for _, successor in (edges or {}).get('dropped', []))]
    changed = list(dict.fromkeys(changed))
    shown = changed[:SELECTION_STEPS]
    more = f" (+{len(changed) - len(shown)} more selected)" if len(changed) > len(shown) else ""
    steps = []
    for uid in shown:
        reason = f"What changing {uid} rebuilds{more if uid == shown[-1] else ''}.{where}"
        steps.append(step('what-the-fix-rebuilds', reason, ['bga', 'blast', uid, run], 'selected'))
    return steps + _measure_again(run_dir, instance)


def correlate_steps(joined: dict, run_dir: str) -> list:
    """`UX-2903`: price the first ranked element and name what it rebuilds."""
    ranked = joined.get('actionable') or []
    if joined.get('attribution_unreliable') or not ranked:
        return []
    element = ranked[0]['element']
    run, where = _spelled(run_dir)
    steps = []
    if element in _measured(run_dir):
        reason = f"{element} heads the ranked rows: what fixing it would save.{where}"
        steps.append(step('price-the-element', reason, ['bga', 'whatif', run, '--element', element], 'actionable'))
    reason = f"What changing {element} rebuilds.{where}"
    return steps + [step('blast-the-element', reason, ['bga', 'blast', element, run], 'actionable')]
