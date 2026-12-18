#!/usr/bin/env bash
# The wrappers run readlink, date, grep and nproc beyond the busybox shell's applets; a sandbox built
# from the shell alone has none, so it would record no pid namespace. Staged here from the runner
# with their libraries, beside `../stage_runtimes.sh`'s shell; never committed.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HERE/files/runtime"
mkdir -p "$DEST/usr/bin"

for tool in readlink date grep nproc; do
  real="$(readlink -f "$(command -v "$tool")")"
  cp "$real" "$DEST/usr/bin/$tool"
  while read -r lib; do
    cp -L --parents "$lib" "$DEST"
  done < <(ldd "$real" | awk '$3 ~ /^\// {print $3} $1 ~ /^\// {print $1}')
done
echo "Staged readlink date grep nproc into $DEST"
