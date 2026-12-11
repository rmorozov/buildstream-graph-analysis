# UX-1848: a MAKEFLAGS value make expands to a width (`$$(N)` is this spelling inside a Makefile recipe).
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
  - make -f Makefile.in 'MAKEFLAGS=-j$(N)' N=%{width} ITERS=%{iters} all
  install-commands:
  - 'true'
