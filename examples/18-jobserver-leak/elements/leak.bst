# `kind: autotools` joins the jobserver through MAKEFLAGS (as 10-jobserver does), which
# is what puts the held-tool wrapper directory ahead of PATH; `run.sh` does the rest.
kind: autotools
depends:
- filename: runtime.bst
  type: build
sources:
- kind: local
  path: files/leak
config:
  configure-commands:
  - 'true'
  build-commands:
  - sh run.sh
  install-commands:
  - 'true'
