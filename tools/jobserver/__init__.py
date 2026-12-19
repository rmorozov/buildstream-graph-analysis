"""UX-901: the jobserver, behind an import boundary.

Everything that acts on a sandbox - the token pool, the wrapper ledger it writes to - lives under this package so
it can later move into a separate project of BuildStream helpers. `tools/bst_native_build_tracer.py` is its only
caller; nothing here imports the tracer or `bga`, and nothing outside reaches a name not listed below, a submodule
(`.broker`, `.ledger`) included. Not a plugin system: nothing here is discovered or loaded dynamically.
"""

from . import broker as _broker
from . import controller as _controller
from ._io import (
    capped_width,
    close_jobserver,
    create_jobserver_proxies,
    open_jobserver,
    opening_seed,
    read_mem_available_bytes,
    read_plan_peak_rss,
    read_plan_slack,
)
from ._jsonl import iter_jsonl_rows, regular_file
from .admission import AdmissionBroker
from .broker import Broker
from .bst_patch import Refused as BstPatchRefused
from .bst_patch import describe as bst_patch_describe
from .bst_patch import preflight as bst_patch_preflight
from .cached_logs import cached_log_ranking, parse_cached_build_seconds, rank_admission, read_cached_build_log
from .controller import CONTROLLER_CAUSES, JOBSERVER_POOL_INTERVAL_S, REVERSAL_TICKS, PoolController
from .fdlimit import SPARE_FDS, fit_proxies_under_fd_limit, fit_target, subpool_fd
from .keeper import spawn_argv as keeper_argv
from .ledger import (
    JOBSERVER_SERIES_CAP,
    admission_wait_by_element,
    jobserver_auth_style,
    read_jobserver_decisions,
    read_jobserver_ledger,
    report_block,
    summarize_jobserver_holds,
    summarize_jobserver_leaks,
    summarize_jobserver_ledger,
    summarize_jobserver_tokens_by_element,
    tokens_by_element,
)
from .lifecycle import Pool, PoolSpec, PoolStopped
from .memory import (
    follow_sandbox_roots,
    opening_share,
    read_build_memory,
    read_cgroup_limit_bytes,
    sandbox_children,
    sandbox_tree,
)
from .shim_policy import kind_job_env
from .shutdown import _teardown_signals as teardown_signals


def bind_cpu_sampler(reader) -> None:
    """UX-901: `PoolController` samples `/proc/stat` through the
    tracer's own reader - bound here (never imported) so this package
    never reaches back into the tracer for it."""
    _controller.cpu_sampler = reader


def load_model_sensors():
    """UX-2273: `model_sensors`, imported only when `--model-manifest` asks; never at package import."""
    import importlib

    return importlib.import_module(f"{__name__}.model_sensors")


def bind_pid_to_element_reader(reader) -> None:
    """UX-901: `Broker`'s live refresh reads the raw log's pid map
    through the tracer's own reader - same reach-back as
    `bind_cpu_sampler`."""
    _broker.pid_to_element_reader = reader


__all__ = [
    "AdmissionBroker",
    "Broker",
    "BstPatchRefused",
    "CONTROLLER_CAUSES",
    "JOBSERVER_POOL_INTERVAL_S",
    "JOBSERVER_SERIES_CAP",
    "Pool",
    "PoolController",
    "PoolSpec",
    "PoolStopped",
    "REVERSAL_TICKS",
    "SPARE_FDS",
    "admission_wait_by_element",
    "bind_cpu_sampler",
    "bind_pid_to_element_reader",
    "bst_patch_describe",
    "bst_patch_preflight",
    "cached_log_ranking",
    "capped_width",
    "close_jobserver",
    "create_jobserver_proxies",
    "fit_proxies_under_fd_limit",
    "fit_target",
    "follow_sandbox_roots",
    "iter_jsonl_rows",
    "jobserver_auth_style",
    "keeper_argv",
    "kind_job_env",
    "load_model_sensors",
    "open_jobserver",
    "opening_seed",
    "opening_share",
    "parse_cached_build_seconds",
    "rank_admission",
    "read_build_memory",
    "read_cached_build_log",
    "read_cgroup_limit_bytes",
    "read_jobserver_decisions",
    "read_jobserver_ledger",
    "read_mem_available_bytes",
    "read_plan_peak_rss",
    "read_plan_slack",
    "regular_file",
    "report_block",
    "sandbox_children",
    "sandbox_tree",
    "subpool_fd",
    "summarize_jobserver_holds",
    "summarize_jobserver_leaks",
    "summarize_jobserver_ledger",
    "summarize_jobserver_tokens_by_element",
    "teardown_signals",
    "tokens_by_element",
]
