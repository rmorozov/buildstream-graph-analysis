# UX-1846: `--eval` carries the width, in neither argv's -j nor the Makefile.
kind: autotools
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/job
config:
  configure-commands:
  - 'true'
  build-commands:
  - make -f Makefile.in --eval=MAKEFLAGS+=-j%{width} ITERS=%{iters} all
  install-commands:
  - 'true'
