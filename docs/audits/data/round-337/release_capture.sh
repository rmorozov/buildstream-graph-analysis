# release_capture.sh OUT : V a venv with BuildStream 2.8.2; needs bga, bwrap and a static busybox on PATH. Makes its own project in OUT/proj.
set -e; export HOME=$1/home PATH=$V/bin:$PATH; mkdir -p "$1/home" "$1/proj/elements" "$1/proj/files/bin"; cd "$1/proj"
cp "$(command -v busybox)" files/bin/; ln -sf busybox files/bin/sh; ln -sf busybox files/bin/sleep
printf 'name: r337\nmin-version: 2.0\nelement-path: elements\n' > project.conf
printf 'kind: import\nsources:\n- kind: local\n  path: files\n' > elements/base.bst
printf 'kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands: [sleep 3]\n' > elements/e1.bst
build() { date +%s%N > files/note; bga snapshot --no-progress -- bst --no-colors build e1.bst > ../build.log 2>&1; echo "snapshot exit $?"; sleep 1; }
BGA_BUILD_TYPE=night BGA_RELEASE=27.0.0 build; BGA_BUILD_TYPE=night BGA_RELEASE=27.1.0 build; build
for r in $(ls .bga/runs); do
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print({k: d.get(k, "no key") for k in ("release", "build_class")})' ".bga/runs/$r/run/run-context.json"
  echo "analyze: $(bga analyze "$r" | grep -E '^(Build class|Release):' | tr '\n' ' ')"
done
set -- $(ls .bga/runs); bga bundle --export "$2" --no-plane2 -o ../two.tgz > /dev/null; echo "bundle: $(bga analyze ../two.tgz | grep '^Release:')"
bga compare "$1" "$2" --format json | python3 -c 'import json,sys; print("compare:", json.load(sys.stdin)["build_class_comparison"])'
