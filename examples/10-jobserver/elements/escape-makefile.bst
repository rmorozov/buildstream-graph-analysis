# UX-1542: a Makefile that spells its own width. make 4.4 reads
# GNUmakefile first, prints "-j4 forced in makefile: resetting jobserver
# mode" and leaves the pool; argv says nothing, so the width is unknown.
kind: autotools
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/gen/autotools
config:
  configure-commands:
  - sh generate.sh esc_makefile 8 200
  - printf 'MAKEFLAGS += -j4\ninclude Makefile\n' > GNUmakefile
