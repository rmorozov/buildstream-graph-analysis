"""The job pool's verdict per element, counted, as this checkout reads each capture. Exit 1 if one reads as outside or has none.

Run in a bga checkout: python3 pool_verdicts.py CAPTURE/native-report.json ...
A capture is on its branch as capture.tar.gz: git show origin/captures/fdsdk/NAME:capture.tar.gz | tar xz
"""

import collections
import json
import sys

sys.path.insert(0, ".")
from bga.correlate import compute_jobserver_block

bad = 0
for path in sys.argv[1:]:
    with open(path) as file:
        report = json.load(file)
    ran = sorted({row["element"] for row in report["per_element_parallelism"]})
    block = compute_jobserver_block(report, ran, report["jobserver_tokens_by_element"])
    verdicts = collections.Counter(row["verdict"] or "no verdict" for row in block["per_element"].values())
    bad += verdicts["outside the pool"] + verdicts["no verdict"]
    joined = sum(row["decision"] == "joined" for row in report["jobserver_decisions"])
    told = "; ".join(f"{name} {n}" for name, n in sorted(verdicts.items()) if n)
    print(f"{path.split('/')[-2]}: {joined} rows joined; {told}")
sys.exit(bool(bad))
