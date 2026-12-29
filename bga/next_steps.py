"""UX-2900: the `Next:` block the analysis commands end in, in the step shape `compute_next_steps` publishes.

A producer that cannot spell a command exactly returns no step.
"""

import contextlib
import io
import itertools
import json
import logging
import os
from pathlib import Path

from . import producer, run_store
from . import shown as qty
from .findings import _store_paths, measure_again_step, recorded_capture, run_token
from .ingest.loader import load_graph, load_run_context
from .plural import plural
from .run_store import sibling_plane2


def step(step_id: str, reason: str, argv: list, follows_from: str) -> dict:
    return {'id': step_id, 'reason': reason, 'argv': argv, 'follows_from': follows_from}


def render(steps: list) -> list[str]:
    """`Next:` then two lines a step; nothing at all for no steps."""
    if not steps:
        return []
    lines = ['Next:']
    for entry in steps:
        lines += [f"  {entry['reason']}", f"    {qty.command_line(entry['argv'])}"]
    return lines


def appended(text: str, steps: list) -> str:
    """`text` with the `Next:` block last."""
    block = render(steps)
    return "\n".join([text, "", *block]) if block else text


def publish(document: dict, steps: list) -> dict:
    """`UX-2906`: `document` with the steps its text ends in; `[]` where the text prints no `Next:`."""
    document['next_steps'] = steps
    return document


def _store(run_dir: str) -> tuple[str, bool]:
    """`_store_paths` with the project absolute, or `''` outside a store."""
    project, in_store = _store_paths(run_dir)
    return (os.path.abspath(project) if project else ''), in_store


def _spelled(run_dir: str) -> tuple[str, str]:
    """The run as a step spells it, and the sentence that says where a store alias resolves."""
    run = run_token(run_dir)
    project, in_store = _store(run_dir)
    return run, f" Run it in {project}." if in_store and run != run_dir else ""


def _spans(run_dir: str) -> list:
    """`(element uid, duration)` per task of the run's trace; `[]` where it cannot be read."""
    try:
        with open(os.path.join(run_dir, 'trace.json'), encoding='utf-8') as handle:
            return [(span['task_key'].split('|')[0], span.get('dur_us')) for span in json.load(handle)['spans']]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _churn_argv(project: str, element: str, run_dir: str, named):
    """`bga churn` on `element` under the build's recorded options; `None` where churn would refuse it."""
    from .blast import _build_options, _element_path_of
    from .churn import _head_of

    element_path = _element_path_of(project)
    # Before `git` is run at all: it walks up out of a project that is no checkout.
    if element_path is None or not os.path.isfile(os.path.join(project, element_path, element)):
        return None
    try:
        options = _build_options(load_graph(Path(run_dir, 'graph.json')).bst_global_options)[0]
        _head_of(project, [element], options)
    except (RuntimeError, OSError, ValueError, KeyError):
        return None
    here, home = os.path.abspath(project), _store(run_dir)[0]
    # The block's other steps may be run in the store's project, so another one is named absolutely.
    where = [here] if named or (home and here != home) else []
    given = [word for name, value in options.items() for word in ('--option', name, value)]
    return ['bga', 'churn', *where, '--target', element, *given]


def blast_steps(answer: dict, run_dir: str, project: str, named=None, durations=None) -> list:
    """`UX-2901`: what fixing the element is worth, and how often it changes; `named` is `--project`.

    `durations` is the analysis's own per element, which `whatif` prices from; none under `--no-cost`.
    """
    direct = answer.get('direct_elements') or []
    if answer.get('read_from') != 'run' or not direct:
        return []
    element = direct[0]
    run, where = _spelled(run_dir)
    which = ""
    if answer['resolved_as'] != 'element':
        which = f"{element} is the first of {plural(len(direct), 'element')} `{answer['target']}` resolved to. "
    steps = []
    if (durations or {}).get(element):
        reason = f"{which}What making {element} instant would save this build.{where}"
        steps.append(step('price-the-element', reason, ['bga', 'whatif', run, '--element', element], 'direct_elements'))
    if argv := _churn_argv(project, element, run_dir, named):
        reason = f"{which if not steps else ''}How often {element} changes, from the git log."
        steps.append(step('how-often-it-changes', reason, argv, 'direct_elements'))
    return steps


def _measure_again(run_dir: str, instance: dict) -> list:
    """`analyze`'s own measure-again step: only in a store, and only with recorded targets."""
    project, in_store = _store(run_dir)
    targets = [t for t in instance.get('targets') or [] if t]
    if not in_store or not targets or recorded_capture(run_dir, targets)[2] is False:
        return []
    try:
        run_mode = load_run_context(Path(run_dir, 'run-context.json')).run_mode
    except (OSError, ValueError, KeyError):
        run_mode = None
    return [measure_again_step(run_dir, run_mode, targets, project)]


#: How many selected elements get a step of their own.
SELECTION_STEPS = 3


def whatif_steps(document: dict, run_dir: str, instance: dict) -> list:
    """`UX-2902`: what each fix rebuilds - a dropped edge is an edit to its successor. None after a refusal."""
    edges = document.get('edges')
    if split := document.get('split'):
        edges = {'projected': split['projected'], 'dropped': [(None, split['element'])]}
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


#: `UX-3221`: the restructuring's own step, which `correlate`'s block is told about.
PRICE_THE_RESTRUCTURING = 'price-the-restructuring'


def correlate_steps(joined: dict, run_dir: str, durations=None, graph=None, scheduler=None) -> list:
    """`UX-2903`: price the first ranked element and name what it rebuilds; `UX-3221`: price the restructuring."""
    if joined.get('attribution_unreliable'):
        return []
    ranked = joined.get('actionable') or []
    run, where = _spelled(run_dir)
    price = _price_the_restructuring(joined, run, where, graph, scheduler)
    leads = bool(price) and joined['restructuring'][0]['projection']['saving_us'] > (
        (ranked[0].get('potential_saving_us') or 0) if ranked else 0
    )
    steps = []
    if ranked:
        element = ranked[0]['element']
        if (durations or {}).get(element):
            reason = f"{element} heads the ranked rows: what fixing it would save.{where}"
            # UX-3421: under a larger edges step, the element comes after it and is priced on the graph as built.
            if leads:
                one = len(joined['restructuring'][0]['edges']) == 1
                reason = (
                    f"After {'that edge' if one else 'those edges'}, {element} heads the ranked rows: "
                    f"what fixing it would save on the graph as built.{where}"
                )
            steps.append(step('price-the-element', reason, ['bga', 'whatif', run, '--element', element], 'actionable'))
        reason = f"What changing {element} rebuilds.{where}"
        steps.append(step('blast-the-element', reason, ['bga', 'blast', element, run], 'actionable'))
    if not price:
        return steps
    return [price, *steps] if leads else [*steps, price]


def _price_the_restructuring(joined: dict, run: str, where: str, graph, scheduler):
    """`whatif` over every edge of the largest restructuring; `None` where it would not print the block's figure."""
    from .correlate import RESTRUCTURING_EDGES_ON_A_COMMAND
    from .edge_whatif import figure_line

    found = joined.get('restructuring') or []
    projection = (found[0].get('projection') or {}) if found else {}
    if not projection.get('saving_us') or graph is None:
        return None
    edges = [tuple(edge) for edge in found[0]['edges']]
    if len(edges) > RESTRUCTURING_EDGES_ON_A_COMMAND:
        return None
    if not figure_line(graph, scheduler, edges, projection['projected_us'], projection['replayed_baseline_us']):
        return None
    named = "That edge priced on its own" if len(edges) == 1 else f"Those {len(edges)} edges priced together"
    argv = ['bga', 'whatif', run, *(word for edge in edges for word in ('--drop-edge', *edge))]
    return step(PRICE_THE_RESTRUCTURING, f"{named}.{where}", argv, 'restructuring')


def _without_flag(argv: list, flag: str = '--builders') -> list:
    """`argv` without its `flag` and value."""
    return argv[:1] + [
        word for before, word in zip(argv, argv[1:]) if flag not in (word, before) and not word.startswith(flag + '=')
    ]


def _unrepeated(line: str) -> bool:
    """Whether `line` of `capture-context.txt` records a `bga snapshot` flag that no step repeats."""
    if line.startswith('jobserver: '):
        return line.split()[1:2] != ['off']
    return line.startswith('bst_patch: ') or (line.startswith('plan: ') and line != 'plan: -')


def _recorded_argv(run_dir: str, targets: list):
    """The build the snapshot ran, word for word; `None` where a capture of it cannot be spelled again."""
    try:
        context = os.path.join(os.path.dirname(os.path.normpath(run_dir)), 'capture-context.txt')
        with open(context, encoding='utf-8') as handle:
            lines = handle.read().splitlines()
    except OSError:
        return ['bst', 'build', *targets]
    except ValueError:
        return None
    if any(_unrepeated(line) for line in lines):
        return None
    return _recorded_build(lines, targets)


def _recorded_build(lines: list, targets: list):
    """The argv `lines` recorded, else `command=` where it reads back as the plain build; `None` otherwise."""
    plain = ['bst', 'build', *targets]
    recorded = dict(line.split('=', 1) for line in lines if '=' in line)
    if 'argv' in recorded:
        try:
            argv = json.loads(recorded['argv'])
        except ValueError:
            return None
        # A damaged or imported capture can hold JSON that is not a command.
        return argv if isinstance(argv, list) and argv and all(isinstance(w, str) for w in argv) else None
    # `command=` is a space join, so only the plain build reads back from it.
    words = recorded.get('command', '').split()
    return words if _without_flag(words) == plain else None


def _build_at(run_dir: str, builders: int, targets: list, max_jobs=None):
    """The recorded `bst` build at `builders` (and `max_jobs`); `None` behind a wrapper, where the flags have no place."""
    argv = _recorded_argv(run_dir, targets)
    if not argv or not (argv[0] == 'bst' or argv[0].endswith('/bst')):
        return None
    bst, *rest = _without_flag(_without_flag(argv), '--max-jobs') if max_jobs else _without_flag(argv)
    return [bst, '--builders', str(builders), *(['--max-jobs', str(max_jobs)] if max_jobs else []), *rest]


def _builders_used(run_dir: str):
    """The builders the run itself ran with; `None` where its context records none."""
    try:
        with open(os.path.join(run_dir, 'run-context.json'), encoding='utf-8') as handle:
            return json.load(handle)['resource_capacities']['PROCESS']
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _try_builders(pool: dict, why: str, follows: str, run_dir: str, instance: dict) -> list:
    """Capture at `pool`'s builders, max-jobs and jobserver, then compare with this run."""
    builders = pool.get('builders')
    project, in_store = _store(run_dir)
    targets = [t for t in instance.get('targets') or [] if t]
    if not builders or not in_store or not targets:
        return []
    ran = load_run_context(Path(run_dir, 'run-context.json'))
    build = _build_at(run_dir, builders, targets, pool.get('max_jobs'))
    jobserver = [] if pool.get('jobserver') in (None, 'off') else ['--jobserver', pool['jobserver']]
    same = builders == _builders_used(run_dir) and not jobserver and _build_at(run_dir, builders, targets) == build
    # Not the pool the run used, and not an incremental run: the cache it started from is gone.
    if build is None or same or ran.run_mode == 'incremental':
        return []
    reason = f"{why} Capture a build at {plural(builders, 'builder')} to check it, with an empty cache — run it in {project}."
    argv = ['bga', 'snapshot', '--fresh-cache', *jobserver, '--', *build]
    steps = [step('try-the-builders', reason, argv, follows)]
    moved = producer.comparison_movement({'producer': ran.producer}, {'producer': producer.stamp()})
    if not ran.incomplete_reason and not moved:
        reason = f"Then whether it helped, against this run — run it in {project}."
        argv = ['bga', 'compare', run_token(run_dir), '@last']
        steps.append(step('compare-with-this-run', reason, argv, 'run_instance.run_dir'))
    return steps


def builders_kept(knee, line) -> str:
    """UX-3419: why no build is proposed at the knee: the report's `Builders:` line, `(count, said)`, is under it."""
    if not knee or not line or knee <= line[0]:
        return ''
    return f"No build at {plural(knee, 'builder')} is proposed. {line[1]}"


def _agreed_builders(knee, binding, envelope, line=()):
    """The knee, unless the report's builders line or the sweep's memory lines say another count or no fit."""
    if builders_kept(knee, line) or (binding and binding.get('builders') != knee):
        return None
    at_knee = next((p for p in (envelope or {}).get('projections') or [] if p['builders'] == knee), None)
    return None if at_knee and not at_knee['fits'] else knee


def sweep_steps(knees: dict, run_dir: str, instance: dict, bindings=None, limits=(None, ())) -> list:
    """`UX-2904`: the builders at the sweep's knee; `PROCESS` is the builders resource.

    `limits` is `(memory envelope, the report's builders line)`."""
    envelope, line = limits
    binding = (bindings or {}).get('PROCESS')
    knee = _agreed_builders((knees or {}).get('PROCESS'), binding, envelope, line)
    why = "The sweep's knee is where more builders stop paying."
    return _try_builders({'builders': knee}, why, 'knee_points', run_dir, instance)


def floors_steps(recommendation: dict, run_dir: str, instance: dict) -> list:
    """`UX-2904`: the pool the `Builders:` line proposes: builders, max-jobs and jobserver."""
    why = "The builders line above proposes this pool."
    return _pool_trial(recommendation, why, 'builder_pool_recommendation', run_dir, instance)


def _pool_trial(recommendation: dict, why: str, follows: str, run_dir: str, instance: dict) -> list:
    pool = dict(recommendation or {})
    pool['builders'] = None if pool.get('refused') else pool.get('builders')
    ran_jobs = (pool.get('configured') or (None, None, None))[1]
    # Where the run's own max-jobs is unknown, the proposal is bst's default: the recorded command already says it.
    pool['max_jobs'] = pool.get('max_jobs') if ran_jobs and pool.get('max_jobs') != ran_jobs else None
    return _try_builders(pool, why, follows, run_dir, instance)


#: A chain element busy on this share of its jobs would use more of them; `below-granted-width` is the other end.
FULL_WIDTH_SHARE = 0.75

#: Past this share the element runs more jobs than its own width says, so the pool would not add any.
OVER_WIDTH_SHARE = 1.25

#: The kinds that join a pool with nothing declared (`docs/guides/jobserver.md`, "Which build systems join").
POOL_KINDS = frozenset({'make', 'autotools', 'cmake', 'meson', 'cargo', 'pyproject'})

#: A trial is a whole build, so the element it may shorten is worth at least this share of one.
POOL_WORTH_SHARE = 0.1


def _fills_its_width(result, plane2: dict):
    """The chain element worth the most that keeps its jobs busy and never waited for a core: `(uid, its row)`."""
    from .correlate import short_of_cores

    if (getattr(result, 'slot_savings', None) or {}).get('rows'):
        return None  # the slots set the wall, so a chain element's saving is not the build's
    found = []
    for entry in (getattr(result, 'signals', None) or {}).get('critical_path_detail') or []:
        row, saving = plane2.get(entry['element_uid']) or {}, entry.get('realizable_saving_us') or 0
        jobs, busy = row.get('resolved_jobs') or 0, row.get('cores_busy') or 0
        worth = saving >= POOL_WORTH_SHARE * (result.total_duration_us or 0)
        full = jobs > 1 and FULL_WIDTH_SHARE <= busy / jobs <= OVER_WIDTH_SHARE
        if worth and full and entry.get('element_kind') in POOL_KINDS and not short_of_cores(row):
            found.append((saving, entry['element_uid'], row))
    return max(found, key=lambda one: one[0])[1:] if found else None


def pool_steps(result, plane2: dict, run_dir: str, instance: dict) -> list:
    """`UX-3706`: a capture under the pool the `Builders:` line proposes, where this run had cores to lend and a use for them."""
    pool = getattr(result, 'builder_pool_recommendation', None) or {}
    measured = getattr(result, 'plane2_capacity', None) or {}
    busy, cores = measured.get('cores_busy'), pool.get('host_cpu_count')
    ran = (pool.get('configured') or (None, None, None))[2]
    if pool.get('jobserver') != 'auto' or ran not in (None, 'off') or pool.get('memory_bound') or busy is None:
        return []
    wide = _fills_its_width(result, plane2)
    view = measured.get('file_view_cores') or 0.0  # `buildbox-fuse` holds these, and `cores_busy` leaves them out
    if wide is None or cores - busy - view < 1:
        return []
    uid, row = wide
    held = f" ({view:.1f} of them on the sandboxes' file view)" if view >= 0.05 else ""
    why = (
        f"{uid} kept {min(row['cores_busy'], row['resolved_jobs']):.1f} of its {row['resolved_jobs']} jobs busy on the critical path while the build "
        f"used {busy + view:.1f} of {cores} cores on average{held}: a job pool lends it the idle ones."
    )
    return _pool_trial(pool, why, 'builder_pool_recommendation', run_dir, instance)[:1]


#: How many earlier runs are put to `compare` before no pair is named.
PAIRS_TRIED = 5


@contextlib.contextmanager
def _unheard():
    """Nothing logged or printed: a run tried is not one the reader asked about."""
    before = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            yield
    finally:
        logging.disable(before)


def _same_work(baseline: str, candidate: str) -> bool:
    """Whether `bga compare BASELINE CANDIDATE` accepts the pair and builds the same elements in both."""
    from .compare import compare_runs

    try:
        with _unheard():
            pair = compare_runs(Path(baseline), Path(candidate))
    except (OSError, ValueError, KeyError, TypeError):
        return False
    rows = (pair.element_deltas or {}).get('rows', [])
    return (
        pair.verdict_kind != 'not_comparable' and not pair.mismatches and all(row['presence'] == 'both' for row in rows)
    )


def _same_work_run(project: str, comparison, candidate: str):
    """The newest run before `candidate` that did the same work, by `compare`'s own reading."""
    from .compare import BASELINE_ONLY

    rows = (comparison.element_deltas or {}).get('rows', [])
    built = {row['element_uid'] for row in rows if row['presence'] not in BASELINE_ONLY}
    newest = os.path.basename(os.path.dirname(os.path.abspath(candidate)))
    try:
        snapshots = run_store.list_runs(project)
    except (OSError, ValueError, KeyError):
        return None
    runs = (os.path.join(s, 'run') for s in reversed(snapshots) if os.path.basename(s) < newest)
    # A trace lacking an element the candidate built cannot pair, and is not analyzed to find that out.
    possible = (run for run in runs if built <= {uid for uid, _ in _spans(run)})
    return next((run for run in itertools.islice(possible, PAIRS_TRIED) if _same_work(run, candidate)), None)


def _loads_plane2(path) -> bool:
    """Whether `correlate` has something to join in `path`: elements under `by_element`, reliably attributed."""
    try:
        with open(path, encoding='utf-8') as handle:
            report = json.load(handle)
    except (OSError, ValueError):
        return False
    if not isinstance(report, dict) or (report.get('element_attribution') or {}).get('reliable') is False:
        return False
    rows = report.get('by_element')
    return isinstance(rows, dict) and bool(rows)


def _correlate_argv(candidate: str, run: str, report):
    """`correlate` on the candidate's passed report, else the one beside it; `None` where neither loads."""
    sibling = sibling_plane2(candidate)
    if report and _loads_plane2(report):
        beside = sibling and os.path.realpath(report) == os.path.realpath(sibling)
        # Absolute: the step may be run from the store's project, not from here.
        return ['bga', 'correlate', run, *([] if beside else [os.path.abspath(report)])]
    return ['bga', 'correlate', run] if sibling and _loads_plane2(sibling) else None


def _why_it_regressed(comparison, candidate: str, report) -> list:
    """The element furthest above what compare ranks by, then what Plane 2 measured."""
    from .compare import within_noise

    run, where = _spelled(candidate)
    deltas = comparison.element_deltas or {}
    total_us = comparison.baseline_metrics.get('total_duration_us') or 0
    ratio = deltas.get('median_ratio')
    moved = 'delta_us' if ratio is None else 'residual_us'
    grew = [row for row in deltas.get('rows', []) if row.get('presence') == 'both' and (row.get(moved) or 0) > 0]
    # `UX-3777`: every element slower by the machine's ratio leaves only rounding above it.
    grew = [row for row in grew if not within_noise(row[moved] / (ratio or 1), total_us, comparison.baseline_band)]
    steps = []
    # `UX-3416`: where no element was re-keyed, none grew because of a change, so there is nothing to open up.
    if grew and not getattr(comparison, 'nothing_rekeyed', False):
        uid = max(grew, key=lambda row: row[moved])['element_uid']
        most = "grew the most" if ratio is None else f"grew the most beyond the median ratio x{ratio:.3f}"
        reason = f"{uid} {most}: what changing it rebuilds.{where}"
        steps.append(step('blast-the-largest-grower', reason, ['bga', 'blast', uid, run], 'element_deltas'))
    return steps + _look_inside(candidate, report)


def _look_inside(candidate: str, report) -> list:
    run, where = _spelled(candidate)
    if argv := _correlate_argv(candidate, run, report):
        reason = f"Plane 2 of the candidate; it ranks elements by their impact on this run, not by what changed.{where}"
        return [step('look-inside-the-candidate', reason, argv, 'verdict_kind')]
    return []


def _why_its_elements_failed(history: dict, candidate: str, report) -> list:
    """`UX-4143`: the total is no verdict there, so the element is the one that added most over its own usual time."""
    from .by_element import failed

    if not failed(history):
        return []
    run, where = _spelled(candidate)
    uid = history['elements'][0]['element_uid']
    reason = f"{uid} took the most time beyond its usual: what changing it rebuilds.{where}"
    return [
        step('blast-the-largest-grower', reason, ['bga', 'blast', uid, run], 'element_history'),
        *_look_inside(candidate, report),
    ]


#: `cutoff` is suggested where the pair's avoidable rebuilds are at least this share of its re-keyed build work.
CUTOFF_SHARE = 0.05


def cutoff_steps(sides, baseline: str, candidate: str) -> list:
    """`UX-3706`: `cutoff`, where it measures that elements rebuilt over a dependency whose output had not changed."""
    from .cutoff import _recorded, project, run_view

    # `sides`: the runs as `compare` loaded them. With no outputs recorded, `cutoff` would look for them in a cache.
    if not sides:
        return []
    try:
        if any(_recorded(getattr(side.run_context, 'artifact_outputs', None)) is None for side in sides):
            return []
        before, after = ({**run_view(side), 'run': run} for side, run in zip(sides, (baseline, candidate)))
        priced = project(before, after)['cutoff']
    except (ValueError, KeyError, TypeError, AttributeError):
        return []  # a damaged record, which `cutoff` names itself
    if not priced or not priced['saved_us'] or priced['saved_us'] < CUTOFF_SHARE * priced['rekeyed_build_us']:
        return []
    home, in_store = _store(candidate)
    tokens = [run_token(run) for run in (baseline, candidate)]
    shared = in_store and _store(baseline) == (home, True) and all(token.startswith('@') for token in tokens)
    runs = tokens if shared else [run_store.as_typed(run) for run in (baseline, candidate)]
    where = _spelled(candidate)[1] if shared else ""
    built = priced['skipped'] - priced['skipped_not_built']
    reason = (
        f"{built} of {plural(priced['rekeyed'], 're-keyed element')} {'was' if built == 1 else 'were'} built again from "
        f"unchanged inputs: {qty.duration(priced['saved_us'])} of {qty.duration(priced['rekeyed_build_us'])} build work.{where}"
    )
    return [step('rebuilt-for-nothing', reason, ['bga', 'cutoff', *runs], 'cutoff.saved_us')]


def compare_steps(comparison, candidate: str, report=None) -> list:
    """`UX-2905`: by verdict - why it regressed, or a pair that does the same work. Else nothing."""
    from .compare import total_unjudged_line

    if total_unjudged_line(comparison):
        return _why_its_elements_failed(comparison.element_history, candidate, report)
    if comparison.verdict_kind == 'regressed':
        return _why_it_regressed(comparison, candidate, report)
    project, in_store = _store(candidate)
    if comparison.verdict_kind != 'different_work' or not in_store:
        return []
    older = _same_work_run(project, comparison, candidate)
    if older is None:
        return []
    run, where = _spelled(candidate)
    argv = ['bga', 'compare', run_token(older), run]
    reason = f"An earlier run built the same elements as the candidate, so the two compare.{where}"
    return [step('compare-with-a-run-that-pairs', reason, argv, 'element_deltas')]
