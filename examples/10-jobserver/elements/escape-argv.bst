# UX-1542: a build command that spells its own width. Under the injected
# auth make prints "-j8 forced in submake: resetting jobserver mode" and
# runs a private pool of 8; the capture names it a pool escape, width 8.
kind: autotools
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/gen/autotools
config:
  configure-commands:
  - sh generate.sh esc_argv 8 200
  build-commands:
  - sh -c -e "make -j8"
