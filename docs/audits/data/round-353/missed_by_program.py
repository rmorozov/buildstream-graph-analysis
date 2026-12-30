"""UX-4320: CPU by the kernel, read from outside, beside what a capture publishes. Run in an empty folder, with PYTHONPATH at the tree."""

import os
import resource
import subprocess

from tools.bst_native_build_tracer import _HOOK_C, load_and_summarize

open("big.c", "w").writelines(
    f"int f{i}(int a){{int s=0;for(int k=0;k<a;k++)s+=k*{i}^a;return s;}}\n" for i in range(4000)
)
open("huge.c", "w").writelines(f"int g{i}(int a){{return a*{i};}}\n" for i in range(60000))
os.mkdir("go")
open("go/main.go", "w").write(
    'package main\nimport ("fmt";"net/http")\nfunc main(){fmt.Println(http.StatusText(200))}\n'
)
open("go/go.mod", "w").write("module x\ngo 1.20\n")
subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", "hook.so", str(_HOOK_C), "-ldl"], check=True)
subprocess.run(["gcc", "-O0", "-ffunction-sections", "-fPIC", "-c", "huge.c", "-o", "huge.o"], check=True)
THREADS = "import threading,hashlib;b=b'x'*(1<<28);[threading.Thread(target=lambda:hashlib.sha256(b).digest()).start() for _ in range(4)]"
for command in (
    "gcc -O2 -c big.c -o a.o; true",
    f'python3 -c "{THREADS}"; true',
    "i=0; while [ $i -lt 3000 ]; do x=$(j=0; while [ $j -lt 40 ]; do j=$((j+1)); done); i=$((i+1)); done",
    "cd go; GOCACHE=$PWD/cache go build -o x .; true",
    "for i in 1 2 3 4 5 6 7 8 9 10 11 12; do ld.lld --threads=4 -shared -o l.so huge.o; done; true",
):
    log = open("t.log", "w").name
    env = {**os.environ, "LD_PRELOAD": os.path.abspath("hook.so"), "BST_TRACE_LOG": os.path.abspath(log)}
    env.update(BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="7")
    was = resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run(["sh", "-c", command], env=env, check=True)
    now = resource.getrusage(resource.RUSAGE_CHILDREN)
    text = open(log).read().replace(f" ppid={os.getpid()} ", " ppid=1 ")  # as in a sandbox
    open(log, "w").write(text)
    e = load_and_summarize(log)["cpu_time"]["per_element"]["e.bst"]
    seen = now.ru_utime + now.ru_stime - was.ru_utime - was.ru_stime
    print(
        f"{command[:22]:22}  getrusage {seen:6.2f}  kernel {e['kernel_cpu_us'] / 1e6:6.2f}  cpu {e['cpu_us'] / 1e6:6.2f}  missed {e['missed_cpu_us'] / e['kernel_cpu_us']:4.0%}"
    )
