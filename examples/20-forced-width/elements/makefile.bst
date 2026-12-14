# The Makefile spells the width: `MAKEFLAGS += -j%{width}`; argv says nothing.
kind: autotools
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/job
config:
  configure-commands:
  - printf 'MAKEFLAGS += -j%{width}\ninclude Makefile.in\n' > Makefile
  build-commands:
  - make ITERS=%{iters} all
  install-commands:
  - 'true'
