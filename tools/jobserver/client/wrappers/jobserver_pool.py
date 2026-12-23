#!/bin/sh
""":" UX-846/UX-3061: runs the command of the ninja pool script on our pool.
# The script would make a pool of its own inside ours.
# Read by sh; `python3 jobserver_pool.py` reaches the same lines through the last one, as its name must be the script's.
set -eu
# UX-918: `${var%/*}`, not `dirname` - a staged sandbox has no coreutils.
_bga_self=$(readlink -f -- "$0" 2>/dev/null || printf %s "$0")
_bga_dir=${_bga_self%/*}
if [ "$_bga_dir" = "$_bga_self" ]; then _bga_dir=.; fi
# UX-1631: sourced where no positional parameters are set - bash's `.` is quadratic in them.
_bga_source() { . "$1"; }
_bga_source "$(CDPATH= cd -- "$_bga_dir" && pwd)/_common.sh"
bga_run_wrapped pool "$@"
exit 127
"""

import os
import sys

os.execv("/bin/sh", ["/bin/sh", os.path.abspath(__file__), *sys.argv[1:]])
