#!/bin/bash
# Four ways to stop at an identical output, on a five-element project. Needs bubblewrap and a static busybox.
#   mechanisms.sh WORK VENV    WORK: an empty directory; VENV: one with BuildStream 2.8.2 in it
set -eu
work=$(realpath "$1") venv=$(realpath "$2")
here=$(dirname "$(realpath "$0")")
box=$(echo "$venv"/lib/python3*/site-packages/buildstream/subprojects/buildbox)
toy=$work/toy
mkdir -p "$toy"/files/base/bin "$toy"/files/tool/bin "$toy"/files/lib/include "$toy"/elements "$work"/bin "$work"/server
cp "$(command -v busybox)" "$toy/files/base/bin/busybox"
for name in sh cat sleep mkdir rm touch sed; do ln -sf busybox "$toy/files/base/bin/$name"; done
printf '#!/bin/sh\n# tool v1\ncat "$1" | sed s/a/A/\n' > "$toy/files/tool/bin/tool"
chmod +x "$toy/files/tool/bin/tool"
echo 'abi=1' > "$toy/files/lib/include/lib.h"
printf 'name: toy\nmin-version: 2.0\nelement-path: elements\n' > "$toy/project.conf"
for name in base tool lib; do
  printf 'kind: import\nsources:\n- kind: local\n  path: files/%s\n' $name > "$toy/elements/$name.bst"
  [ $name = base ] || printf 'depends:\n- base.bst\n' >> "$toy/elements/$name.bst"
done
element() {
  printf 'kind: manual\nbuild-depends: [%s]\ndepends: [base.bst]\nconfig:\n  install-commands:\n  - |\n' "$2"
  printf '    sleep 3\n    mkdir -p "%%{install-root}/out"\n    %s\n' "$3"
} > "$toy/elements/$1.bst"
element gen tool.bst 'echo aab > in; tool in > "%{install-root}/out/gen"'
element app 'gen.bst, lib.bst' 'cat /out/gen /include/lib.h > "%{install-root}/out/app"'
element top app.bst 'cat /out/app > "%{install-root}/out/top"'
printf 'kind: compose\nbuild-depends: [top.bst, gen.bst, lib.bst]\n' > "$toy/elements/image.bst"

sed "1s|.*|#!$venv/bin/python|" "$here/../../../design/graph-narrowing/early_cutoff_run.py" > "$work/bin/buildbox-run"
chmod +x "$work/bin/buildbox-run"
PATH=$box:$PATH "$box/buildbox-casd" --bind=127.0.0.1:50051 --buildbox-run="$box/buildbox-run" --jobs=4 "$work/server" 2> /dev/null &
trap 'kill %1' EXIT

bst() { # ARM ARGS...: one arm's own cache and configuration
  local arm=$1 path=$PATH flags=()
  shift
  case $arm in
    wrapper) path=$work/bin:$PATH ;;
    nonstrict | strict-edge) flags=(--no-strict) ;;
  esac
  (cd "$work/$arm" && PATH=$path XDG_CACHE_HOME=$work/cache-$arm XDG_CONFIG_HOME=$work/conf-$arm \
    "$venv/bin/bst" --no-interactive --no-colors "${flags[@]}" "$@") > "$work/$arm.log" 2>&1
}
step() {
  local began
  began=$(date +%s)
  bst "$1" build image.bst
  printf '%-12s %-18s %2s s   ' "$1" "$2" $(($(date +%s) - began))
  rm -rf "$work/out-$1"
  bst "$1" artifact checkout --directory "$work/out-$1" image.bst
  tr '\n' ' ' < "$work/out-$1/out/top"
  echo
}
arm() {
  cp -r "$toy" "$work/$1"
  mkdir -p "$work/conf-$1"
  if [ "$1" = remote ]; then
    printf 'remote-execution:\n' > "$work/conf-remote/buildstream.conf"
    for service in storage action-cache execution; do
      printf '  %s-service: {url: "http://127.0.0.1:50051"}\n' $service >> "$work/conf-remote/buildstream.conf"
    done
  elif [ "$1" = strict-edge ]; then
    sed -i 's/lib.bst\]/{filename: lib.bst, strict: true}]/' "$work/$1/elements/app.bst"
  fi
  step "$1" first
  sed -i 's/tool v1/tool v2/' "$work/$1/files/tool/bin/tool" && step "$1" tool-same-output
  echo 'abi=2' > "$work/$1/files/lib/include/lib.h" && step "$1" header-changed
  sed -i 's/a.A/a\/B/' "$work/$1/files/tool/bin/tool" && step "$1" tool-new-output
}
for name in strict nonstrict strict-edge remote wrapper; do arm $name > "$work/$name.txt" & arms+=($!); done
wait "${arms[@]}"
cat "$work"/{strict,nonstrict,strict-edge,remote,wrapper}.txt
