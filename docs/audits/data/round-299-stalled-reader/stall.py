"""stall.py [ctrl-s|pipe|none] [two|one|three]: one SIGINT, then the shared stderr stops taking output within the grace."""
import fcntl, os, pathlib, select, sys, tempfile, time
sys.path[:0] = [os.getcwd(), os.getcwd() + "/tests"]
from tests.capture_cells import Cell
from tests.unit.test_a_build_run_through_a_wrapper_script_is_captured import _nested
how, depth = sys.argv[1], sys.argv[2]
env = {"CELL_SECONDS": "50", "CELL_STOP_S": "4", "BGA_INTERRUPT_GRACE_SECONDS": "3"}
TRACE = """
from tools import capture_owner as _co, bst_run_wrapped as _w
import time as _t, os as _o
def _log(what): open(_o.environ["CELL_MARK"] + ".trace", "a").write(f"{_t.monotonic():.2f} {_o.getpid()} {what}" + chr(10))
_on = _co.Owner._on
def _onx(self, s, f):
    b = self.presses
    try: _on(self, s, f)
    finally: _log(f"signal {int(s)} counted={self.presses - b} since-lapse={_t.monotonic() - self.lapsed_at:.2f}" if self.lapsed_at > 0 else f"signal {int(s)} counted={self.presses - b}")
_co.Owner._on = _onx
_ss = _w._Stop.signal
def _sx(self, s): _log(f"stage {int(s)}"); _ss(self, s)
_w._Stop.signal = _sx
_en = _w._Stop.ended
def _ex(self, *a, **k):
    r = _en(self, *a, **k); _log(f"wait over, ended={r}"); return r
_w._Stop.ended = _ex
"""
if os.environ.get("STALL"): TRACE += "from tools import stdio_sink as _si; _si.STALL_S = float('%s')" % os.environ["STALL"]
with Cell(tempfile.mkdtemp(prefix="stall"), mode="slow", patch=TRACE, wrapper="#!/bin/sh\nbst build core.bst\n", **env) as cell:
    if depth != "one":
        _nested(cell, 1 if depth == "two" else 2, True, "timeout 600")
        o = cell.project / "wrapper.sh"; o.write_text(o.read_text().rstrip("\n") + " &\nwait\n")
    if how == "ctrl-s": rd = cell.on_terminal()
    else:
        rd, wr = os.pipe(); cell.start(stderr=wr); 
    said = b""
    def read(until):
        global said
        while time.monotonic() < until:
            if select.select([rd], [], [], .05)[0]:
                try: got = os.read(rd, 65536)
                except OSError: return
                if not got: return
                said += got
    while not os.path.exists(cell.mark):
        assert cell.proc.poll() is None, said
        read(time.monotonic() + .1)
    cell.kill(2); t0 = time.monotonic()
    read(t0 + 1.5)
    if how == "ctrl-s": os.write(rd, b"\x13")
    if how == "pipe":
        os.set_blocking(wr, False)
        try:
            while True: os.write(wr, b"x" * 4096)
        except BlockingIOError: pass
        os.set_blocking(wr, True)
    if how == "none": read(t0 + 5)
    time.sleep(max(0, t0 + 9 - time.monotonic()))
    if how == "ctrl-s": os.write(rd, b"\x11")
    if how != "ctrl-s": os.close(wr)
    read(time.monotonic() + 3)
    print(how, depth, "rc", cell.wait(), "bst ended:", repr(cell.ended()), "after %.1fs" % (time.monotonic() - t0))
    rows=[l.split(" ",2) for l in open(str(cell.mark)+".trace")]
    for r in sorted(rows): print("   %6.2f pid %s %s" % (float(r[0])-t0, r[1], r[2].strip()))
