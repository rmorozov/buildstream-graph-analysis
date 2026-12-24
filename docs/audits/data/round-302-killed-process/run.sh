#!/bin/bash
# UX-3292's Acceptance Test on a real build: run.sh WORK [TREE]. It needs bst, bwrap, ld.lld and a staged toolchain
# (examples/stage_cpp_toolchain.sh). WORK is a new directory; TREE is the checkout whose bga reads, this one by default.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../../.." && pwd)
work=$1 tree=$(realpath "${2:-$here}")
mkdir "$work" && work=$(realpath "$work")
cp -a "$here/examples/07-declared-vs-used-dependencies" "$work/p"
cd "$work/p"
# a staged nix gcc does not search /usr/include
sed -i 's|<base.hpp>|"/usr/include/base.hpp"|' files/user/user.cpp

lld=files/lld/opt/lld
mkdir -p $lld
cp -L "$(command -v ld.lld)" /lib64/ld-linux-x86-64.so.2 $(ldd "$(command -v ld.lld)" | awk '$2 == "=>" {print $3}') $lld
printf 'kind: import\nsources:\n- kind: local\n  path: files/lld\n' > elements/lld.bst
link='/opt/lld/ld-linux-x86-64.so.2 --library-path /opt/lld /opt/lld/ld.lld --threads=4 -shared --whole-archive'

# element NAME LIKE COMMAND: LIKE's own dependencies and lld, with COMMAND before its install
element() {
    sed "s/^depends:/&\n- filename: lld.bst\n  type: build/" "elements/$2.bst" > "elements/$1.bst"
    printf "config:\n  install-commands:\n    (<):\n    - |\n      %s\n" "$3" >> "elements/$1.bst"
    echo "- $1.bst" >> elements/all.bst
}
element killed unrelated "sh -c 'read x </usr/include/base.hpp; kill -9 \$\$; :' || true"
element lld-user user "$link _builddir/libuser.a -o /tmp/u.so"
element lld-unrelated unrelated "$link _builddir/libunrelated.a -o /tmp/u.so"

cd "$tree"
for spine in off on; do
    export XDG_CACHE_HOME=$work/cache-$spine  # each arm builds everything
    python3 -m tools.bst_native_build_tracer run --trace-opens --trace-spine $spine --raw-log "$work/$spine.log" \
        "$work/p" "$work/$spine.json" -- bst --builders 4 build all.bst > "$work/$spine.out" 2>&1
    echo "== spine $spine"
    python3 - "$work/$spine.json" <<'PY'
import json, sys
read = json.load(open(sys.argv[1]))["declared_vs_used"]
for verdict in ("used", "unused_candidates", "skipped"):
    for row in read[verdict]:
        if row.get("dependency") == "base.bst":
            why = "interface_only" if row.get("interface_only") else row.get("reason", "")
            print(f"{row['element']:17} {verdict:17} {why}".rstrip())
PY
done
