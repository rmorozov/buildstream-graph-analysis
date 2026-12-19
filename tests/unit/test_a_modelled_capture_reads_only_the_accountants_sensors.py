"""UX-2273: a modelled capture reads its sensors from the meter only under a live manifest, and says so.

A stub meter (stat, pressure and host files, a control socket answering the nonce) stands in for UX-2271's
accountant; the seam is `bind_cpu_sampler` and `psi_paths`, `controller.py` and `memory.py` untouched. A stub
`bst` stands in for the build: the capture is the real `tracer.main`, and its output directory is listed whole.
"""

import ast
import contextlib
import json
import os
import pathlib
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import quote, unquote

import pytest

from bga import cli
from tools import bst_native_build_tracer as tracer
from tools import jobserver
from tools.jobserver import controller, lifecycle
from tools.jobserver import model_sensors as sensors
from tools.native_trace import bwrap_shim
from tools.vcpu import readers, wrap

REPO = pathlib.Path(__file__).resolve().parents[2]
CORES = 16
PRESSURE = "some avg10={:.2f} avg60=0.00 avg300=0.00 total=0\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=0\n"
FAKE_BST = """#!/bin/sh
case "$1" in
  show) printf 'core.bst\\037make\\037\\037\\037\\037\\036' ;;
  build)
    env > "$FAKE_ENV_OUT"
    printf 'START pid=2 ppid=1 ts=1.0 element=core.bst cmd=make\\nEND pid=2 ppid=1 ts=2.0 element=core.bst utime=0.1 stime=0.0 maxrss_kb=1000 cmd=make\\n' >> "$BST_TRACE_BIND_SRC/trace.log"
    [ -n "$FAKE_LEDGER" ] && echo '{"op": "acquire", "tokens": 1}' > "$BST_TRACE_BIND_SRC/jobserver_ledger.jsonl"
    exit 0 ;;
esac
"""


class Meter:
    """The accountant's files and control socket: stat rewritten every 25 ms at `busy` cores, pressure at `psi`."""

    def __init__(self, cores=CORES, busy=12.0, psi=50.0, nonce="ab" * 16, fresh=True, listening=True):
        self.dir = tempfile.mkdtemp(prefix="bga-ux2273-", dir="/tmp")
        self.cores, self.busy, self.nonce, self.fresh = cores, busy, nonce, fresh
        for sub in ("pressure", "cgroup"):
            os.makedirs(os.path.join(self.dir, sub))
        for name, body in (
            ("pressure/cpu", PRESSURE.format(psi)),
            ("pressure/memory", PRESSURE.format(0.0)),
            ("meminfo", "MemTotal: 67108864 kB\nMemAvailable: 67108864 kB\n"),
            ("self_cgroup", "0::/\n"),
        ):
            with open(os.path.join(self.dir, name), "w") as handle:
                handle.write(body)
        self.control = os.path.join(self.dir, "c.sock")
        self.listens, self.drops, self.stop = [], [], threading.Event()
        self._write_stat(time.monotonic(), 0.0)
        self.threads = [threading.Thread(target=self._stat_loop, daemon=True)]
        if listening:
            self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.server.bind(self.control)
            self.server.listen(4)
            self.server.settimeout(0.1)
            self.threads.append(threading.Thread(target=self._serve, daemon=True))
        for thread in self.threads:
            thread.start()
        self.manifest_path = self.write_manifest()

    def write_manifest(self, **over):
        manifest = {"schema": "bga-vcpu-manifest/4", "cores": self.cores, "ram_kb": 67108864, "control": self.control}
        manifest |= {"t_cap": 4, "real_cpus": 4, "jitter": 0.0, "pid": os.getpid()}
        manifest |= {"nonce": self.nonce, "dir": self.dir, "mono0": time.monotonic(), **over}
        path = os.path.join(self.dir, "manifest.json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as handle:
            json.dump(manifest, handle)
        return path

    def _write_stat(self, mono, jiffies):
        stat = {"cpu_busy_jiffies": jiffies * self.busy, "cpu_total_jiffies": jiffies * self.cores, "mono": mono}
        stat |= {"busy_rate": self.busy, "cores": self.cores}
        tmp = os.path.join(self.dir, "stat.tmp")
        with open(tmp, "w") as handle:
            json.dump(stat, handle)
        os.replace(tmp, os.path.join(self.dir, "stat"))

    def _stat_loop(self):
        start = time.monotonic()
        while not self.stop.is_set():
            if self.fresh:
                now = time.monotonic()
                self._write_stat(now, (now - start) * sensors.HZ)
            time.sleep(0.025)

    def _serve(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.server.accept()
            except OSError:
                continue
            with conn:
                words = conn.recv(4096).decode().split()
                if len(words) == 3 and words[0] == "listen" and words[2] == self.nonce:
                    self.listens.append(unquote(words[1]))
                    conn.sendall(f"ok 1 {self.nonce}\n".encode())
                elif len(words) == 2 and words[0] == "drop":
                    self.drops.append(words[1])
                    conn.sendall(b"ok 0\n")
                else:
                    conn.sendall(b"err nonce\n")

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(2)


@pytest.fixture
def meter():
    made = []

    def make(**kwargs):
        made.append(Meter(**kwargs))
        return made[-1]

    yield make
    for each in made:
        each.close()


@pytest.fixture(autouse=True)
def host_sampler_returns():
    yield
    jobserver.bind_cpu_sampler(tracer.read_cpu_sample)


def _model(meter_):
    return sensors.replaced(sensors.load_manifest(meter_.manifest_path), readers.SITES)


def _controller(tmp_path, model, width=16, seed=7):
    scratch = tmp_path / "fifo"
    scratch.mkdir(exist_ok=True)
    _path, fd, _tokens = jobserver.open_jobserver(width, str(scratch), seed=seed)
    paths = {"seed": seed, **model.psi_paths}
    return jobserver.PoolController(
        fd, width, capacity=model.cores, ledger_path=str(tmp_path / "l.jsonl"), psi_paths=paths
    )


class TestTheSeam:
    def test_the_controller_reads_busy_pressure_and_capacity_from_the_meter(self, meter, tmp_path):
        model = _model(meter())
        assert cli.resolve_jobserver_ceiling("auto", [], cpu_count=model.cores) == ("auto", 16, 15)
        assert jobserver.opening_seed(15, 8, "auto", False) == 7
        assert tracer._opening_share(model) == 1.0
        assert tracer.pool_capacity(model.cores) == 16
        jobserver.bind_cpu_sampler(model.sampler)
        controller = _controller(tmp_path, model)
        assert controller.capacity == 16
        assert controller._sample_busy_cores() is None  # a first reading is a baseline
        time.sleep(0.15)
        assert controller._sample_busy_cores() == pytest.approx(12.0, abs=0.05)
        row = controller.tick()
        assert (row["action"], row["cause"]) == ("withdraw", "cpu_psi"), row

    def test_the_cli_resolves_auto_at_the_manifests_cores_and_types_the_capacity(self, meter, monkeypatch):
        monkeypatch.delenv("BGA_JOBSERVER_MODE", raising=False)
        tail = ["--", "bst", "build", "a.bst"]
        flag = ["--model-manifest", meter().manifest_path]
        out = cli._translate_capture_jobserver(["capture", "run", *flag, "--jobserver", "auto", *tail])
        assert out[2:] == [*flag, "--jobserver-capacity", "16", "--jobserver", "16", "--jobserver-seed", "15", *tail]
        typed = ["--jobserver-capacity", "8"]
        out = cli._translate_capture_jobserver(["capture", "run", *flag, *typed, "--jobserver=auto", *tail])
        assert out.count("--jobserver-capacity") == 1 and "8" in out and "--jobserver=16" in out
        plain = cli._translate_capture_jobserver(["capture", "run", "--jobserver", "auto", *tail])
        assert "--jobserver-capacity" not in plain

    def test_the_sample_carries_no_affine_keys(self, meter):
        sample = _model(meter()).sampler()
        assert sorted(sample) == ["cores", "cpu_busy_jiffies", "cpu_total_jiffies"]
        assert sample["cores"] == CORES

    def test_a_stat_older_than_half_a_second_is_no_sample(self, meter, tmp_path):
        model = _model(meter(fresh=False))
        time.sleep(0.6)
        assert model.sampler() is None
        jobserver.bind_cpu_sampler(model.sampler)
        controller = _controller(tmp_path, model)
        assert controller._sample_busy_cores() is None
        assert controller.tick(psi_some10=0.0, psi_mem10=0.0)["cause"] == "no_sample"

    def test_without_the_flag_the_host_paths_stand_and_the_module_is_never_imported(self):
        code = (
            "import sys; from tools import bst_native_build_tracer as t, jobserver as j\n"
            "from tools.jobserver import controller as c\n"
            "assert c.cpu_sampler is t.read_cpu_sample\n"
            "assert 'tools.jobserver.model_sensors' not in sys.modules and 'tools.vcpu.wrap' not in sys.modules\n"
        )
        done = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr

    def test_the_stamp_names_every_replaced_input_and_every_reader(self, meter):
        model = _model(meter())
        assert {row["source"] for row in model.stamp["replaced"]} == {"accountant", "manifest"}
        assert len(model.stamp["readers"]) == len(readers.SITES)
        assert model.stamp["cores"] == CORES


class Capture:
    """`tracer.main run` over a stub bst, project and output directories apart."""

    def __init__(self, tmp_path, monkeypatch, meter_):
        self.tmp, self.meter = tmp_path, meter_
        self.project, self.out = tmp_path / "proj", tmp_path / "out"
        self.project.mkdir()
        self.out.mkdir()
        self.bst = tmp_path / "bst"
        self.bst.write_text(FAKE_BST)
        self.bst.chmod(0o755)
        self.env_out = tmp_path / "bst.env"
        monkeypatch.setenv("FAKE_ENV_OUT", str(self.env_out))
        monkeypatch.setenv("FAKE_LEDGER", "1")
        monkeypatch.setenv("BST_TRACE_LTO_CAP", "2")
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        monkeypatch.setenv("BGA_JOBSERVER_MODE", "n")
        for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
            monkeypatch.setattr(tracer, name, lambda *a, **k: None)
        monkeypatch.setattr(tracer, "install_bwrap_shim", lambda directory: "/usr/bin/bwrap")
        monkeypatch.setattr(tracer.native_prebuilt, "find", lambda name: None)

    def run(self, *extra, manifest=True, name="cap", logs=True, jobserver=True, capacity=CORES, marked=None):
        marked = manifest if marked is None else marked
        mark = ".modelled" if marked else ""
        argv = ["run", *(["--jobserver", "4", "--jobserver-seed", "3"] * jobserver)]
        argv += ["--jobserver-capacity", str(capacity)] * (jobserver and capacity is not None)
        argv += list(extra)
        if manifest:
            argv += ["--model-manifest", self.meter.manifest_path]
        if logs:
            for flag, ext in (("--raw-log", "log"), ("--wrapped-log", "log"), ("--invocation-log", "jsonl")):
                argv += [flag, str(self.out / f"{name}{mark}.{ext}")]
            argv += ["--cpu-samples", str(self.out / f"{name}{mark}.cpu.jsonl")]
        output = self.out / f"{name}{mark}.json"
        argv += [str(self.project), str(output), "--", str(self.bst), "build", "core.bst"]
        return tracer.main(argv), output

    def bst_env(self):
        return dict(line.split("=", 1) for line in self.env_out.read_text().splitlines() if "=" in line)


@pytest.fixture
def capture(tmp_path, monkeypatch, meter):
    return Capture(tmp_path, monkeypatch, meter())


class TestTheNameAndTheFlagsAreRefusedBeforeAnythingIsWritten:
    @pytest.mark.parametrize(
        "extra",
        [["--raw-log", "raw.log"], ["--run-dir", "run"], ["--json"], ["--plan", "p.json"]],
        ids=["raw-log", "run-dir", "json", "plan"],
    )
    def test_a_refused_flag_exits_2(self, capture, extra):
        code, _ = capture.run(*extra, logs=False)
        assert code == 2
        assert not list(capture.out.iterdir())

    def test_an_output_without_the_modelled_name_exits_2(self, capture):
        argv = [
            "run",
            "--model-manifest",
            capture.meter.manifest_path,
            str(capture.project),
            str(capture.out / "x.json"),
        ]
        assert tracer.main([*argv, "--", str(capture.bst), "build", "core.bst"]) == 2
        assert not list(capture.out.iterdir())

    def test_admission_exits_2(self, capture, monkeypatch):
        monkeypatch.setenv("BGA_ADMISSION", "1")
        assert capture.run()[0] == 2

    def test_no_pressure_files_exit_2(self, capture):
        os.unlink(os.path.join(capture.meter.dir, "pressure", "cpu"))
        assert capture.run()[0] == 2

    def test_a_dead_control_socket_exits_2(self, tmp_path, monkeypatch, meter):
        assert Capture(tmp_path, monkeypatch, meter(listening=False)).run()[0] == 2

    def test_a_wrong_nonce_exits_2(self, capture):
        capture.meter.write_manifest(nonce="cd" * 16)
        assert capture.run()[0] == 2

    def test_a_manifest_others_can_read_exits_2(self, capture):
        os.chmod(capture.meter.manifest_path, 0o644)
        assert capture.run()[0] == 2


class TestEveryFileItLeavesSaysModelled:
    def test_the_directory_is_listed_whole(self, capture):
        code, output = capture.run("--diagnose", name="arm")
        assert code == 0
        files = sorted(p.name for p in capture.out.rglob("*") if p.is_file())
        assert files, "the capture left nothing"
        assert all(".modelled." in name for name in files), files
        stamp, report = wrap.unwrap(str(output))
        assert stamp["cores"] == CORES and report["wrapped_command_exit_code"] == 0
        profile = capture.out / f"{output.name}.plane2-resource.json"
        if profile.exists():
            assert wrap.unwrap(str(profile))[0]["cores"] == CORES

    def test_the_two_reports_hold_no_measured_key_a_consumer_reads(self, capture, tmp_path):
        _, output = capture.run(name="arm")
        profile = capture.out / f"{output.name}.plane2-resource.json"
        measured = set(wrap.unwrap(str(output))[1]) - {"schema"}
        assert {"jobserver_status_path", "process_count"} & measured
        consumers = [REPO / "tools" / f"{name}.py" for name in ("jobserver_arms", "recc_arms", "owner_reading")]
        consumers += list((REPO / "examples").rglob("check_jobserver_width.py"))
        read = set()
        for path in consumers:
            read |= {n.value for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Constant)} & measured
        assert read, "no consumer names a measured key: the guard reads nothing"
        for path in (output, profile):
            top = set(json.loads(path.read_text()))
            assert top == {"schema", "modelled", "capture"}, path
            assert not read & top, (path, read & top)
        done = subprocess.run(
            [sys.executable, "-m", "bga.cli", "compare", str(output), str(output)],
            cwd=REPO,
            capture_output=True,
            text=True,
        )
        assert done.returncode != 0, "bga compare read a modelled file as a run"

    def test_an_unwrapped_file_is_refused(self, tmp_path):
        plain = tmp_path / "plain.modelled.json"
        plain.write_text(json.dumps({"process_count": 3}))
        with pytest.raises(wrap.NotModelled):
            wrap.unwrap(str(plain))
        with pytest.raises(ValueError):
            wrap.write(str(tmp_path / "plain.json"), {}, {})

    def test_the_text_report_opens_on_the_banner(self, capture, capsys):
        assert capture.run(name="arm")[0] == 0
        assert capsys.readouterr().out.lstrip().startswith("MODELLED at 16 virtual cores")


class TestTheLtoCapTheLedgerAndTheHook:
    def test_a_wrapper_environment_carries_the_lto_cap_at_n(self, capture):
        assert capture.run("--jobserver-pool", "fixed")[0] == 0
        assert capture.bst_env()["BST_TRACE_LTO_CAP"] == str(CORES)  # the environment typed 2

    def test_a_fixed_modelled_capture_holds_the_ledger_and_a_close_vault_count(self, capture):
        code, output = capture.run("--jobserver-pool", "fixed", name="fx")
        assert code == 0
        ledger = capture.out / f"{output.name}.jobserver_ledger.jsonl"
        assert ledger.read_text().strip(), "the bind's ledger was not copied under fixed"
        assert wrap.unwrap(str(output))[0]["vault_close"] == 3  # the seed, untouched by a stub build

    def test_no_hook_on_a_controlled_pool_exits_2_naming_p6_1(self, capture, capsys):
        assert capture.run("--model-no-hook")[0] == 2
        assert "P6-1" in capsys.readouterr().err

    def test_no_hook_with_no_jobserver_runs_and_drops_the_hook(self, capture):
        assert capture.run("--model-no-hook", jobserver=False)[0] == 0
        assert "hook.so" not in capture.bst_env()["BST_TRACE_PRELOAD_SO"]
        assert capture.run(jobserver=False)[0] == 0
        assert "hook.so" in capture.bst_env()["BST_TRACE_PRELOAD_SO"]

    def test_a_fixed_pool_without_the_flag_writes_no_ledger_output(self, capture):
        code, output = capture.run("--jobserver-pool", "fixed", manifest=False, name="host")
        assert code == 0
        assert not list(capture.out.glob("*jobserver_ledger*")), sorted(p.name for p in capture.out.iterdir())

    def test_no_hook_on_fixed_leaves_the_gate_in_the_preload_and_the_hook_out(self, capture, monkeypatch):
        for found in (None, "/x/hook.so"):  # a compiled hook, then the wheel's neutral one
            monkeypatch.setattr(tracer.native_prebuilt, "find", lambda name, found=found: found)
            assert capture.run("--jobserver-pool", "fixed")[0] == 0
            hooked = bwrap_shim.preload_list(capture.bst_env()["BST_TRACE_PRELOAD_SO"], "/b", True)
            assert "hook.so" in hooked, hooked
            assert capture.run("--jobserver-pool", "fixed", "--model-no-hook")[0] == 0
            bare = bwrap_shim.preload_list(capture.bst_env()["BST_TRACE_PRELOAD_SO"], "/b", True)
            assert "hook.so" not in bare and bare.startswith("/b/jsgate.so"), bare
            assert ("libdl.so.2" in bare) == (found is not None)


class TestTheBreakersFindingsOnTheMergedHead:
    """Round 226: the pool's width in the report, the listener and the sampler released, names, escaped paths."""

    def test_the_report_names_the_manifests_n_when_no_capacity_is_typed(self, capture, monkeypatch):
        monkeypatch.setattr(tracer, "usable_cpus", lambda: 3)
        code, output = capture.run(capacity=None, name="cap")
        assert code == 0
        report = wrap.unwrap(str(output))[1]
        assert report["jobserver_pool"]["capacity"] == CORES

    @pytest.mark.parametrize("arm", ["off", "auto", "4"])
    def test_bga_capture_run_with_positionals_and_a_bst_tail_reaches_the_tracer_whole(self, capture, monkeypatch, arm):
        monkeypatch.delenv("BGA_JOBSERVER_MODE", raising=False)
        out = capture.out / "tr.modelled.json"
        argv = ["capture", "run", "--model-manifest", capture.meter.manifest_path, "--jobserver", arm]
        argv += [str(capture.project), str(out), "--", str(capture.bst), "build", "core.bst"]
        translated = cli._translate_capture_jobserver(argv)
        positionals = translated.index(str(capture.project))
        assert translated.index("--jobserver-capacity") < positionals and translated.count("--jobserver-capacity") == 1
        assert tracer.main(translated[1:]) == 0  # `capture` is bga's word, the tracer's subcommand is `run`
        assert wrap.unwrap(str(out))[0]["cores"] == CORES

    def test_a_typed_capacity_beside_positionals_is_kept_once_and_the_tracer_refuses_it_unless_n(self, capture):
        flag = ["--model-manifest", capture.meter.manifest_path, "--jobserver-capacity=8", "--jobserver", "4"]
        out = capture.out / "t8.modelled.json"
        argv = ["capture", "run", *flag, str(capture.project), str(out), "--", str(capture.bst), "build", "core.bst"]
        translated = cli._translate_capture_jobserver(argv)
        assert sum(t.startswith("--jobserver-capacity") for t in translated) == 1
        assert tracer.main(translated[1:]) == 2

    def test_a_typed_capacity_other_than_n_exits_2_naming_the_manifests_n(self, capture, capsys):
        code, _ = capture.run(capacity=CORES // 2)
        assert code == 2
        err = capsys.readouterr().err
        assert f"manifest's N ({CORES})" in err and "--jobserver-capacity 8" in err
        assert not list(capture.out.iterdir())
        assert capture.run(capacity=CORES)[0] == 0

    def test_the_listener_is_dropped_after_a_capture_and_after_one_that_fails(self, capture, monkeypatch):
        assert capture.run(name="ok")[0] == 0
        assert capture.meter.drops == ["1"]

        def broken(self):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(lifecycle.Pool, "_open", broken)
        with contextlib.suppress(OSError):
            capture.run(name="bad")
        assert capture.meter.drops == ["1", "1"]
        assert controller.cpu_sampler is tracer.read_cpu_sample

    def test_an_interrupt_right_after_the_bind_leaves_the_host_sampler_bound_and_drops(self, capture, monkeypatch):
        real = tracer.bind_cpu_sampler

        def bind(reader):
            real(reader)
            if reader is not tracer.read_cpu_sample:
                raise KeyboardInterrupt

        monkeypatch.setattr(tracer, "bind_cpu_sampler", bind)
        with contextlib.suppress(KeyboardInterrupt):
            capture.run(name="int")
        assert controller.cpu_sampler is tracer.read_cpu_sample
        assert capture.meter.drops == ["1"]

    def test_the_diagnostics_stderr_files_carry_the_mark(self, capture):
        capture.bst.write_text(
            FAKE_BST.replace(
                "exit 0 ;;",
                'd="$BST_TRACE_BIND_SRC/capture-diagnostics.jsonl.stderr"; mkdir -p "$d"; echo oops > "$d/sandbox-1.txt"; '
                'ln -s sandbox-1.txt "$d/link"; echo x > "$d/bare"; exit 0 ;;',
            )
        )
        code, output = capture.run("--diagnose", name="dg")
        assert code == 0
        files = sorted(p.relative_to(capture.out).as_posix() for p in capture.out.rglob("*") if not p.is_dir())
        assert all(".modelled." in os.path.basename(name) for name in files), files
        assert any(name.endswith("sandbox-1.modelled.txt") for name in files), files
        stderr_dir = pathlib.Path(f"{output}.diagnostics.jsonl.stderr")
        assert sorted(p.name for p in stderr_dir.iterdir()) == [
            "bare.modelled.out",
            "link.modelled.out",
            "sandbox-1.modelled.txt",
        ]

    def test_a_modelled_stderr_file_is_found_by_the_summary(self, tmp_path):
        diagnostics = tmp_path / "x.modelled.json.diagnostics.jsonl"
        os.makedirs(f"{diagnostics}.stderr")
        wanted = pathlib.Path(f"{diagnostics}.stderr") / "7.modelled.stderr"
        wanted.write_text("boom\n")
        assert tracer.sandbox_stderr_path(str(diagnostics), {"pid": 7}) == str(wanted)

    @pytest.mark.parametrize("flag", ["output", "--raw-log", "--wrapped-log", "--invocation-log", "--argv-log"])
    def test_a_modelled_name_without_the_flag_exits_2_and_writes_nothing(
        self, tmp_path, monkeypatch, meter, flag, capsys
    ):
        plain = Capture(tmp_path, monkeypatch, meter())
        argv = ["run"]
        if flag != "output":
            argv += [flag, str(plain.out / "x.modelled.log")]
        out = plain.out / ("x.modelled.json" if flag == "output" else "x.json")
        code = tracer.main([*argv, str(plain.project), str(out), "--", str(plain.bst), "build", "core.bst"])
        assert code == 2 and ".modelled." in capsys.readouterr().err
        assert not list(plain.out.iterdir())

    def test_a_no_hook_capture_with_no_start_end_lines_fails_closed_without_a_report(self, capture, capsys):
        capture.bst.write_text(
            "#!/bin/sh\ncase \"$1\" in show) printf 'core.bst\\037make\\037\\037\\037\\037\\036';; build) exit 0;; esac\n"
        )
        code, output = capture.run("--model-no-hook", jobserver=False, name="nh")
        assert code == 1 and not output.exists()
        assert "left no START/END lines" in capsys.readouterr().err

    def test_the_tracers_mark_is_the_wrap_modules(self):
        assert tracer._MODELLED_MARK == wrap.MARK

    def test_a_bind_directory_with_a_space_travels_escaped_and_is_dropped_by_id(self, meter, tmp_path):
        stub = meter()
        manifest = sensors.load_manifest(stub.manifest_path)
        bind = tmp_path / "my proj" / "50% off"
        listener = sensors.verify(manifest, str(bind))
        assert stub.listens == [str(bind / "model")] and (bind / "model").is_dir()
        assert sensors.drop(manifest, listener) and stub.drops == [listener]
        stub.close()
        assert not sensors.drop(manifest, listener)  # a meter already gone is no error


@pytest.fixture
def real_meter(tmp_path):
    """The real accountant as a process over a model directory with a space in its path."""
    topology = tmp_path / "topo.json"
    topology.write_text(json.dumps({"defaults": {"cc1": 0.0}}))
    mdir = tmp_path / "a model" / "m"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "tools.vcpu.accountant",
            "--manifest-out",
            str(mdir),
            "--cores",
            str(CORES),
            "--topology",
            str(topology),
        ],
        cwd=REPO,
        env={**os.environ, "PYTHONPATH": str(REPO)},
        stderr=subprocess.PIPE,
    )
    manifest = mdir / "manifest.json"
    for _ in range(200):
        if manifest.exists() or proc.poll() is not None:
            break
        time.sleep(0.05)
    if not manifest.exists():
        pytest.fail(f"the accountant did not start: {proc.communicate()[1][:200]!r}")

    class Real:
        manifest_path = str(manifest)
        pid = proc.pid

        def control(self, line):
            with socket.socket(socket.AF_UNIX) as sock:
                sock.settimeout(10)
                sock.connect(json.loads(manifest.read_text())["control"])
                sock.sendall(line.encode() + b"\n")
                return sock.recv(256).decode().strip()

        def fds(self, want=None, wait=5.0):
            """The meter's settled fd count: its tick and stat writes open one briefly, a leak stays open."""
            seen, deadline = [], time.monotonic() + (wait if want is not None else 0.2)
            while not seen or time.monotonic() < deadline:
                seen.append(len(os.listdir(f"/proc/{proc.pid}/fd")))
                if seen[-1] == want:
                    return want
                time.sleep(0.02)
            return min(seen)

    yield Real()
    proc.terminate()
    proc.communicate(timeout=20)


class TestTheRealAccountantAfterCaptures:
    def test_repeated_captures_in_a_project_with_a_space_leave_no_listener_and_no_fd(
        self, real_meter, tmp_path, monkeypatch
    ):
        base = tmp_path / "my proj"
        base.mkdir()
        capture = Capture(base, monkeypatch, real_meter)
        before = None
        for index in range(4):
            code, _ = capture.run(name=f"r{index}")
            assert code == 0, index
            if index == 0:
                before = real_meter.fds()
        assert real_meter.fds(want=before) == before
        assert real_meter.control("mark after") == "ok"  # `err live` while a listener stays
        nonce = json.loads(pathlib.Path(real_meter.manifest_path).read_text())["nonce"]
        (base / "second dir").mkdir()
        assert real_meter.control(f"listen {quote(str(base / 'second dir'), safe='/')} {nonce}").startswith("ok ")


class TestTheSecondBreakerPass:
    @pytest.fixture
    def dispositions(self):
        """HUP and QUIT set to a recording handler; whatever the test does to them is undone."""
        seen = []
        saved = {n: signal.getsignal(n) for n in (signal.SIGHUP, signal.SIGQUIT)}
        for number in saved:
            signal.signal(number, lambda signum, frame: seen.append(signum))
        yield seen, saved
        for number, handler in saved.items():
            signal.signal(number, handler)

    @pytest.mark.parametrize("number", [signal.SIGHUP, signal.SIGQUIT])
    def test_hup_and_quit_unwind_the_capture_and_drop_the_listener(self, capture, monkeypatch, dispositions, number):
        seen, _ = dispositions
        before = signal.getsignal(number)
        real = tracer.bind_cpu_sampler

        def bind(reader):
            real(reader)
            if reader is not tracer.read_cpu_sample:
                os.kill(os.getpid(), number)
                time.sleep(0.5)

        monkeypatch.setattr(tracer, "bind_cpu_sampler", bind)
        code, _ = capture.run(name="sig")
        assert code == 128 + number and not seen, (code, seen)
        assert capture.meter.drops == ["1"] and controller.cpu_sampler is tracer.read_cpu_sample
        assert signal.getsignal(number) is before  # the handler returns once the capture is over

    def test_a_signal_the_parent_left_ignored_is_still_ignored_and_the_capture_completes(
        self, capture, monkeypatch, dispositions
    ):
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        real = tracer.bind_cpu_sampler

        def bind(reader):
            real(reader)
            if reader is not tracer.read_cpu_sample:
                os.kill(os.getpid(), signal.SIGHUP)
                time.sleep(0.3)

        monkeypatch.setattr(tracer, "bind_cpu_sampler", bind)
        assert capture.run(name="ign")[0] == 0
        assert signal.getsignal(signal.SIGHUP) is signal.SIG_IGN

    @pytest.mark.parametrize("flag", ["--cpu-samples", "--host-samples"])
    def test_every_path_flag_is_checked_for_the_mark_without_the_model(
        self, tmp_path, monkeypatch, meter, flag, capsys
    ):
        plain = Capture(tmp_path, monkeypatch, meter())
        argv = ["run", flag, str(plain.out / "x.modelled.jsonl"), str(plain.project), str(plain.out / "x.json")]
        assert tracer.main([*argv, "--", str(plain.bst), "build", "core.bst"]) == 2
        err = capsys.readouterr().err
        assert ".modelled." in err and flag in err
        assert not list(plain.out.iterdir())


class TestTheThirdBreakerPass:
    @pytest.mark.parametrize("number", [signal.SIGHUP, signal.SIGQUIT])
    def test_hup_and_quit_in_the_teardown_wait_for_the_books(self, capture, monkeypatch, number):
        saved = {n: signal.getsignal(n) for n in (signal.SIGHUP, signal.SIGQUIT)}
        real = sensors.ModelRun.note_close

        def note_close(self, fifo):
            os.kill(os.getpid(), number)
            time.sleep(0.05)
            return real(self, fifo)

        monkeypatch.setattr(sensors.ModelRun, "note_close", note_close)
        code, out = capture.run(name="td")
        assert {n: signal.getsignal(n) for n in saved} == saved
        assert code == 128 + number, code
        assert (capture.out / "td.modelled.log").stat().st_size > 0
        assert (capture.out / "td.modelled.json.jobserver_ledger.jsonl").exists()

    @pytest.mark.parametrize("number", [signal.SIGHUP, signal.SIGQUIT])
    @pytest.mark.parametrize("block", ["jobserver.teardown_signals", "_io._signals_held"])
    def test_without_the_model_hup_and_quit_still_kill_inside_a_teardown(self, number, block):
        code = (
            "import os, signal, time\nfrom tools import jobserver\nfrom tools.jobserver import _io\n"
            f"with {block}():\n"
            f"    os.kill(os.getpid(), {int(number)}); time.sleep(0.5); print('held', flush=True)\n"
        )
        done = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, timeout=30)
        assert done.returncode == -number and not done.stdout, (done.returncode, done.stdout, done.stderr[-300:])

    @pytest.mark.parametrize("flag", ["--plan", "--run-dir"])
    def test_without_the_model_an_input_or_a_directory_may_carry_the_mark(
        self, tmp_path, monkeypatch, meter, flag, capsys
    ):
        plain = Capture(tmp_path, monkeypatch, meter())
        named = tmp_path / ("slack.modelled.json" if flag == "--plan" else "runs.modelled.d")
        if flag == "--plan":
            named.write_text('{"core.bst": {"slack": 1}}')
        code, _ = plain.run(flag, str(named), manifest=False, name="real", capacity=None)
        assert code == 0, capsys.readouterr().err[-400:]

    def test_the_outputs_scanned_without_the_model_are_the_ones_it_refuses(self):
        assert ("output", *sensors.OUTPUTS) == tracer._MODELLED_OUTPUTS

    def test_a_second_interrupt_during_the_drop_still_drops_and_restores_the_handlers(self, capture, monkeypatch):
        saved = {n: signal.getsignal(n) for n in (signal.SIGHUP, signal.SIGQUIT)}
        real = sensors.drop

        def drop(manifest, listener, timeout=sensors.DROP_S):
            os.kill(os.getpid(), signal.SIGINT)
            time.sleep(0.05)
            return real(manifest, listener, timeout)

        monkeypatch.setattr(sensors, "drop", drop)
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            with contextlib.suppress(KeyboardInterrupt):
                capture.run(name="drop")
        finally:
            signal.signal(signal.SIGINT, previous)
        assert {n: signal.getsignal(n) for n in saved} == saved
        assert capture.meter.drops == ["1"]
