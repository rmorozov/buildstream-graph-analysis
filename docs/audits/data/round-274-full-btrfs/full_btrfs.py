"""UX-3004: one traced sandbox whose capture directory's btrfs fills while it runs.

Root, bwrap and mkfs.btrfs: `python3 full_btrfs.py TREE SCRATCH`. TREE is the checkout whose hook and shim run.
"""

import os
import pathlib
import subprocess
import sys

TREE, at = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2])
sys.path.insert(0, str(TREE))
from tools.native_trace.bwrap_shim import build_shim_argv

ROOT = "--unshare-user --unshare-pid --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --dir /tmp/a.bst".split()
#: Left free at the end: the log's next block fits, and the 64 pages of a table on the same disk do not.
ROOM = 64 * 1024
#: 3,000 paths mark pages all over the table; once the disk is full, a new process opens 400 others.
STEP = """cat $(seq -f /no/first-%g 3000) 2>/dev/null; echo filled > /tmp/.t/ready; cat /tmp/.t/go
cat $(seq -f /no/later-%g 400) 2>/dev/null; echo "the step's second cat: exit $?"; stat -f -c "table on %T" $BST_TRACE_OPENS_SEEN"""

at.mkdir(parents=True)
image, bind = at / "img", at / "bind"
bind.mkdir()
subprocess.run(["truncate", "-s", "200M", image], check=True)
subprocess.run(["mkfs.btrfs", "-q", image], check=True)
subprocess.run(["mount", "-o", "loop", image, bind], check=True)
try:
    hook = TREE / "tools/native_trace/hook.c"
    subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-o", bind / "h.so", hook, "-ldl"], check=True)
    os.mkfifo(bind / "ready")
    os.mkfifo(bind / "go")
    os.environ["BST_TRACE_OPENS"] = "1"
    argv = build_shim_argv(
        "/usr/bin/bwrap", [*ROOT, "sh", "-c", STEP], str(bind), "/tmp/.t", "/tmp/.t/h.so", "/tmp/.t/trace.log",
        invocation_id=4,
    )  # fmt: skip
    step = subprocess.Popen(argv)
    (bind / "ready").read_text()
    (bind / "room").write_bytes(b"x" * ROOM)
    os.sync()
    for size in ("1M", "4k", "512"):
        subprocess.run(["dd", "if=/dev/zero", f"of={bind}/fill-{size}", f"bs={size}"], capture_output=True)
        os.sync()
    (bind / "room").unlink()
    os.sync()
    print(subprocess.run(["df", "--output=avail", bind], capture_output=True, text=True).stdout.split()[1], "KiB free")
    sys.stdout.flush()
    (bind / "go").write_text("")
    print("sandbox exit", step.wait())
finally:
    subprocess.run(["umount", bind], check=True)
