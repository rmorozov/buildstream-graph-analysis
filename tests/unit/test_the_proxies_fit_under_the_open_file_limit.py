"""UX-1464: a capture of many elements fits its proxy FIFOs under the fd limit.
`create_jobserver_proxies` holds one fd per element (two sets under
admission), so a 1024 soft limit met EMFILE at ~500 elements with FIFOs
half made. `fit_proxies_under_fd_limit` raises the soft limit to what the
sets need, or refuses naming the count and the limit before any FIFO exists.
Each case runs in a subprocess so `setrlimit` stays out of the test run.
"""

import json
import pathlib
import subprocess
import sys
import textwrap

REPO = pathlib.Path(__file__).resolve().parents[2]
ELEMENTS = 400
SPARE = 128  # `fdlimit.SPARE_FDS`

CHILD = textwrap.dedent(
    """
    import json, os, resource, sys
    sys.path.insert(0, {repo!r})
    from tools.jobserver import create_jobserver_proxies
    soft, hard, fit, sets = {soft}, {hard}, {fit}, {sets}
    if hard is None:
        hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    elements = {{f"e{{i}}.bst": "make" for i in range({n})}}
    out = {{}}
    try:
        if fit:
            from tools.jobserver import fit_proxies_under_fd_limit
            fit_proxies_under_fd_limit({n}, sets)
        fds = create_jobserver_proxies({proxies!r}, elements)
        out["made"] = len(fds)
    except Exception as error:
        out["error"] = type(error).__name__ + ": " + str(error)
    os.closerange(3, 4096)  # a listdir needs a free fd
    out["fifos"] = len(os.listdir({proxies!r})) if os.path.isdir({proxies!r}) else 0
    out["soft"] = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
    out["hard"], out["hard0"] = resource.getrlimit(resource.RLIMIT_NOFILE)[1], hard
    print(json.dumps(out))
    """
)


def _run(tmp_path, soft=256, hard=None, fit=True, sets=1):
    code = CHILD.format(
        repo=str(REPO), soft=soft, hard=hard, fit=fit, sets=sets, n=ELEMENTS, proxies=str(tmp_path / "px")
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout.strip().splitlines()[-1])
    assert out["hard"] == out["hard0"], "the raise never touches the hard limit"
    return out


def test_without_the_raise_a_low_limit_dies_with_emfile_and_half_the_fifos(tmp_path):
    out = _run(tmp_path, fit=False)
    assert "Too many open files" in out["error"]
    assert 0 < out["fifos"] < ELEMENTS


def test_the_soft_limit_is_raised_to_fit_every_proxy(tmp_path):
    out = _run(tmp_path)
    assert out.get("made") == ELEMENTS, out
    assert out["fifos"] == ELEMENTS
    assert out["soft"] >= ELEMENTS


def test_admission_doubles_the_need(tmp_path):
    out = _run(tmp_path, sets=2)
    assert out["soft"] >= 2 * ELEMENTS


def test_a_hard_limit_too_low_is_refused_naming_count_and_limit_with_no_fifo(tmp_path):
    out = _run(tmp_path, soft=256, hard=300)
    assert out["error"].startswith("ValueError"), out
    assert str(ELEMENTS) in out["error"]
    assert "300" in out["error"]
    assert out["fifos"] == 0


TRACER_CHILD = textwrap.dedent(
    """
    import json, resource, sys
    sys.path.insert(0, {repo!r})
    from tools import bst_native_build_tracer as tracer
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, {hard}))
    out = {{}}
    try:
        tracer._fit_proxy_fds({n}, {admission})
    except tracer.TraceError as error:
        out["error"] = str(error)
    out["soft"] = resource.getrlimit(resource.RLIMIT_NOFILE)[0]
    print(json.dumps(out))
    """
)


def _tracer(admission, hard):
    code = TRACER_CHILD.format(repo=str(REPO), hard=hard, n=ELEMENTS, admission=admission)
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_tracer_helper_sizes_one_set_or_two_by_admission():
    one, two = (
        _tracer(False, "resource.getrlimit(resource.RLIMIT_NOFILE)[1]"),
        _tracer(True, "resource.getrlimit(resource.RLIMIT_NOFILE)[1]"),
    )
    assert one["soft"] == ELEMENTS + SPARE and two["soft"] == 2 * ELEMENTS + SPARE


def test_the_tracer_helper_turns_a_refusal_into_a_trace_error_naming_the_count():
    out = _tracer(True, 300)
    assert str(ELEMENTS) in out["error"] and "300" in out["error"], out


def test_the_tracer_passes_admission_and_fits_before_any_creation():
    """The call site's own argument is read as text: the capture run is not cheap to drive."""
    source = (REPO / "tools" / "bst_native_build_tracer.py").read_text(encoding="utf-8")
    fit = source.index("_fit_proxy_fds(len(element_kinds), admission_pool_size is not None)")
    assert fit < source.index("proxy_fds = create_jobserver_proxies(")
    assert fit < source.index("admission_proxy_fds = create_jobserver_proxies(")
