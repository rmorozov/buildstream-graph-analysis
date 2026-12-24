"""UX-3064: `python -mbuild` of a small package in a real bwrap under REPO's shim, one token beside the implicit slot.

wheel_peak.py REPO meson|maturin|setuptools-rust|setuptools-make NINJA(1.13|1.11|none) MAKE(4.3|4.4|none) [fd|fifo] [wrap|none|replace]
A venv `v` beside this file holds build, meson-python, meson, ninja==1.13.0, setuptools-rust, maturin and patchelf; `v/pe/patchelf` links to its
own. The host gives bwrap, make 4.3, ninja 1.11, cargo and git. ROOT, CBJ and POOL set the build root, CARGO_BUILD_JOBS and the tokens; COMP one composed NAME=VALUE."""
import json, os, pathlib, shutil, subprocess, sys, tempfile
HERE = pathlib.Path(__file__).resolve().parent
repo, backend, ninja, make = sys.argv[1:5]
auth = sys.argv[5] if len(sys.argv) > 5 else "fd"
wrap = sys.argv[6] if len(sys.argv) > 6 else "wrap"
sys.path.insert(0, repo)
from tests import jobserver_peak as jp
top = pathlib.Path(tempfile.mkdtemp(prefix="r-", dir=HERE)); src = top/"src"; src.mkdir(); (top/"bind").mkdir(); (top/"bin").mkdir()
log = top/"log"
def link(name, to): os.symlink(to, top/"bin"/name)
for t in ("sh bash env cat cp mv ln ls mkdir rm rmdir touch chmod date sleep echo head tail sort tr wc tee dirname basename readlink realpath test true uname id stat mktemp expr xargs find grep sed awk gcc cc ld ar as nm objcopy strip which git ldd").split():
    p = shutil.which(t, path="/usr/bin:/bin")
    if p: link(t, p)
(top/"bin/python3").write_text(f"#!/bin/sh\nexec {HERE}/v/bin/python3 \"$@\"\n"); (top/"bin/python3").chmod(0o755)
for t in ("meson","maturin"): link(t, HERE/"v/bin"/t)
for t in ("cargo","rustc"): link(t, f"/root/.cargo/bin/{t}")
if ninja != "none": link("ninja", {"1.13": HERE/"v/bin/ninja", "1.11": "/usr/bin/ninja"}[ninja])
if make != "none": link("make", {"4.3": "/usr/bin/make", "4.4": jp.client("make")}[make])
job = f'echo "$(date +%s.%N) +1" >> {log}; sleep 0.4; echo "$(date +%s.%N) -1" >> {log}'
extra = []
if backend == "meson":
    (src/"job.sh").write_text(f'{job}\n: > "$1"\n')
    (src/"pyproject.toml").write_text('[build-system]\nbuild-backend="mesonpy"\nrequires=["meson-python"]\n[project]\nname="p"\nversion="1"\n')
    (src/"meson.build").write_text("project('p')\npy=import('python').find_installation(pure:false)\nsh=find_program('sh')\nforeach i:range(12)\n custom_target('o'+i.to_string(),output:'o'+i.to_string(),command:[sh,files('job.sh'),'@OUTPUT@'],build_by_default:true)\nendforeach\nmeson.add_install_script('true')\n")
elif backend == "setuptools-make":
    (src/"Makefile").write_text("all: "+" ".join(f"o{i}" for i in range(6))+"\no%:\n\t"+job.replace("$","$$")+"\n")
    (src/"pyproject.toml").write_text('[build-system]\nbuild-backend="setuptools.build_meta"\nrequires=["setuptools"]\n[project]\nname="p"\nversion="1"\n')
    (src/"setup.py").write_text("import subprocess,sys,setuptools\n'bdist_wheel' in sys.argv and subprocess.check_call(['make'])\nsetuptools.setup(py_modules=[])\n")
else:
    leaves = [f"leaf{i}" for i in range(8)]
    (src/"src").mkdir(); 
    for n in leaves:
        (src/n/"src").mkdir(parents=True); (src/n/"src/lib.rs").write_text("pub fn f()->u32{1}\n")
        (src/n/"Cargo.toml").write_text(f'[package]\nname="{n}"\nversion="0.1.0"\nedition="2021"\n')
    (src/"src/main.rs").write_text("fn main(){}\n")
    (src/"Cargo.toml").write_text('[package]\nname="p"\nversion="0.1.0"\nedition="2021"\n[[bin]]\nname="p"\npath="src/main.rs"\n[dependencies]\n'+"".join(f'{n}={{path="{n}"}}\n' for n in leaves))
    if backend == "maturin":
        (src/"pyproject.toml").write_text('[build-system]\nbuild-backend="maturin"\nrequires=["maturin"]\n[project]\nname="p"\nversion="0.1.0"\n[tool.maturin]\nbindings="bin"\n')
    else:
        (src/"pyproject.toml").write_text('[build-system]\nbuild-backend="setuptools.build_meta"\nrequires=["setuptools","setuptools-rust"]\n[project]\nname="p"\nversion="0.1.0"\n[[tool.setuptools-rust.bins]]\ntarget="p"\n[tool.setuptools]\npy-modules=[]\n')
    w = top/"rw"; w.write_text('#!/bin/sh\ncase " $* " in *" --crate-name ___ "*) exec "$@" ;; *" --crate-name "*) ;; *) exec "$@" ;; esac\n'+f'echo "$(date +%s.%N) +1" >> {log}; sleep 0.4; "$@"; rc=$?; echo "$(date +%s.%N) -1" >> {log}; exit $rc\n'); w.chmod(0o755)
    extra = ["--setenv","RUSTC_WRAPPER",str(w),"--setenv","CARGO_HOME",str(top/"ch"),"--setenv","RUSTUP_HOME","/root/.rustup","--setenv","CARGO_NET_OFFLINE","true"]
fifo = top/"bind/js.fifo"; os.mkfifo(fifo); held = os.open(fifo, os.O_RDWR|os.O_NONBLOCK); os.write(held, b"+"*int(os.environ.get("POOL","1")))
(top/"kinds.json").write_text(json.dumps({"p.bst":"pyproject"}))
token = top/"bind/bga-token"; subprocess.run(["gcc","-O1","-static","-o",str(token),f"{repo}/tools/jobserver/client/token.c"],capture_output=True)
env = {**os.environ,"BST_TRACE_BIND_SRC":f"{top}/bind","BST_TRACE_BIND_DST":"/tmp/bgt","BST_TRACE_PRELOAD_SO":"","BST_TRACE_LOG_DST":"/tmp/bgt/l","BST_TRACE_JOBSERVER":str(fifo),"BST_TRACE_JOBSERVER_AUTH":auth,"BST_TRACE_JOBSERVER_AUTH_REQUESTED":"auto","BST_TRACE_PROJECT_MAX_JOBS":"4","BST_TRACE_REAL_BWRAP":"/usr/bin/bwrap","BST_TRACE_ELEMENT_KINDS":f"{top}/kinds.json","BST_TRACE_JOBSERVER_DECISIONS":f"{top}/dec"}
if wrap != "none": env["BST_TRACE_WRAPPER_DIR"] = f"{repo}/tools/jobserver/client/wrappers"
if wrap == "replace": (top/"op").mkdir(); env.update(BST_TRACE_WRAPPER_DIR_OVERRIDE=f"{top}/op",BST_TRACE_WRAPPER_MODE="replace")
argv = ["--bind","/","/","--dev","/dev","--proc","/proc","--dir",os.environ.get("ROOT","/buildstream/p/p.bst"),"--setenv","PATH",f"{top}/bin:{HERE}/v/pe","--setenv","HOME",str(top),*extra,"--chdir",str(src),"sh","-c","-e","(set -ex; sh -c -e 'python3 -P -mbuild --no-isolation --wheel --outdir dist --skip-dependency-check . || python3 -minstaller dist/*.whl --destdir i\n') || exit 1"]
if os.environ.get("CBJ"): extra2=["--setenv","CARGO_BUILD_JOBS",os.environ["CBJ"]]; argv[argv.index("--setenv"):argv.index("--setenv")]=extra2
if os.environ.get("COMP"): i=argv.index("--setenv"); argv[i:i]=["--setenv",*os.environ["COMP"].split("=",1)]
argv.insert(0,"--clearenv")
shim = f"import sys; sys.path.insert(0,{repo!r}); from tools.native_trace import bwrap_shim; sys.exit(bwrap_shim.main())"
r = subprocess.run([sys.executable,"-c",shim,*argv],env=env,capture_output=True,text=True,timeout=120)
left = 0
try: left = len(os.read(held, 100))
except BlockingIOError: pass
pk = jp.peak(log) if log.exists() else (0,[],0)
pol = json.loads((top/"dec").read_text().strip().splitlines()[-1])["policy"]
print(f"{backend:16} ninja {ninja:5} make {make:5} {auth:5}{wrap:8} policy {pol:14} rc {r.returncode} peak {pk[0]} of {len(pk[1])} jobs, tokens left {left}/1", flush=True)
if r.returncode or os.environ.get("V"): print((r.stdout+r.stderr)[-1500:])
if not os.environ.get("KEEP"): shutil.rmtree(top)
