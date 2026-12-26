"""load_and_summarize with the jobserver's readers and the escapes, as a capture runs them. argv: tree log ledger"""

import hashlib
import json
import os
import sys
import time

sys.path.insert(0, sys.argv[1])
from tools import bst_native_build_tracer as t

raw, led = sys.argv[2], sys.argv[3]
t0 = time.monotonic()
c0 = os.times()
new = hasattr(t, "feed_escapes")
jr = t.JobserverReads((led, 4)) if new else t.JobserverReads()
r = t.load_and_summarize(
    raw,
    invocation_log_path=raw + ".invocations.jsonl",
    plane1_log_path=raw + ".build.log",
    element_logs_dir=raw + ".logs",
    jobserver_reads=jr,
)
t1 = time.monotonic()
t.report_escapes(r, 4, raw, led, None, *([jr.escapes] if new else []))
h = lambda x: hashlib.sha256(json.dumps(x).encode()).hexdigest()[:12]
c = os.times()
print(
    sys.argv[1],
    f"wall {time.monotonic() - t0:.1f} (escapes {time.monotonic() - t1:.1f}) cpu {c[0] + c[2] - c0[0] - c0[2]:.1f} report {hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:16]} escapes {h(r['jobserver_escapes'])} gate {h(r['jobserver_gate'])} reads {h(jr.finish()[2])}",
)
