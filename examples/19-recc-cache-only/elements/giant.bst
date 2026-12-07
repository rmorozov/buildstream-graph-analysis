# UX-1970: 11's giant (256 generated C units) built through recc in cache-only
# mode against the socket casd serves. Cold, every unit is an action-cache miss
# recc uploads; after `bst artifact delete` the same units are hits. The last
# command prints recc's statsd file so the counters land in the artifact log.
kind: cmake
depends:
- filename: toolchain.bst
  type: build
sources:
- kind: local
  path: files/gen/cmake
variables:
  generator: Unix Makefiles
config:
  configure-commands:
  - sh generate.sh giant 256 %{giant_lines}
  - |
    %{cmake}
(?):
- recc == 'on':
    depends:
      (>):
      - filename: recc.bst
        type: build
    sandbox:
      remote-apis-socket:
        path: /tmp/reapi.sock
        action-cache-enable-update: true
    environment:
      RECC_SERVER: unix:/tmp/reapi.sock
      RECC_CACHE_ONLY: '1'
      # recc reads this by presence: '0' still uploads, dropping the line is what turns it off.
      RECC_CACHE_UPLOAD_LOCAL_BUILD: '1'
      RECC_ENABLE_METRICS: '1'
      RECC_METRICS_FILE: '%{build-root}/recc.statsd'
      RECC_PROJECT_ROOT: '%{build-root}'
    variables:
      cmake-local: -DCMAKE_C_COMPILER_LAUNCHER=recc
    config:
      install-commands:
      # `--target install` re-ran every compile (514 recc runs for 257 units, the second pass all hits).
      - env DESTDIR="%{install-root}" cmake --install %{build-dir}
      - cat "$RECC_METRICS_FILE"
