# Active Backlog — User Scenarios & Workflow

Unlike `docs/backlog/progress-tracker.md` (spec-compliance backlog against `docs/spec/specification.md`, now closed), this backlog is about **how well `bga` actually serves its real user scenarios** - filed by walking through the tool's main use cases against its current CLI/docs and finding real friction, not spec gaps.

Same verification discipline as the closed backlog (see `docs/contributing/fixing-guide.md`): one task, one commit, a real pasted command + output before marking 🟢. Don't trust a claim of "done" (here or anywhere) without independently re-verifying it.

## Status Legend

| Status | Meaning |
|---|---|
| 🔴 Not Started | No work begun |
| 🟡 In Progress | Work underway, or claimed-done-but-unverified |
| 🟢 Done | Acceptance test run for real, output pasted into the task file |
| ⚪ Blocked / Deferred | Needs a product decision, or waiting on something else |

## Index

Closed rows live in [closed.md](closed.md)'s chunks, verbatim. The counts
sentence and the per-topic table are derived, never committed
(`UX-996`) - run `python3 tools/dev_close_task.py --counts` for both.

## Open scenarios

One line per scenario: the index job. The narrative lives in the
task file, which is the only place it ever lived twice.

| ID | Scenario | Topic | Priority | Serves | Status |
|---|---|---|---|---|---|
| UX-1014 | [the "safe cap plus auto" default is measured on more shapes and hosts before it is anyone's default](UX-1014-the-builders-and-auto-default-is-measured-on-more-shapes-and-hosts.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-1259 | [UX-861's host-core cap keeps a builder-bound run at 4 builders while the CPU could feed 18](UX-1259-the-host-core-cap-holds-a-builder-bound-run-whose-cpu-idles.md) | analysis | Medium | R1, R5 | 🔴 Not Started |
| UX-1280 | [the x86 16-core cells of the builders-and-auto default are the owner's run, and it is written down](UX-1280-the-x86-16-core-cells-are-the-owners-run.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-1281 | [the memgiant Graviton leg outlives its runner on the third repeat, and its readings die with it](UX-1281-the-memgiant-leg-loses-its-runner-on-a-later-repeat.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-1361 | [the weekly real-project capture cannot go dark without someone hearing](UX-1361-the-weekly-real-project-capture-cannot-go-dark.md) | capture | High | R4 | 🟡 In Progress |
| UX-1383 | [a dependabot pip pull request arrives with its lock](UX-1383-a-dependabot-pip-pr-arrives-with-its-lock.md) | guards | Medium | every dependabot pip bump | 🟡 In Progress |
| UX-1405 | [the builders replay says when its durations were measured contended](UX-1405-the-builders-replay-says-its-durations-were-contended.md) | analysis | High | R5, R1 | 🟡 In Progress |
| UX-1437 | [the fold derives each command's facts up to four times per record](UX-1437-the-fold-derives-each-commands-facts-up-to-four-times.md) | capture | High | R5 | 🟡 In Progress |
| UX-1438 | [the tail cannot say where the Plane 2 report's time goes](UX-1438-the-tail-cannot-say-where-the-plane2-reports-time-goes.md) | capture | Medium | R5 | 🟡 In Progress |
| UX-1495 | [four sentences the jobserver rounds and review 41 did not restate: the wrapper's trap, the package's imports, the run figures, the architecture log's date](UX-1495-four-sentences-the-jobserver-rounds-did-not-restate.md) | docs | Medium | an operator writing a wrapper from the contract, and a session reading `CLAUDE.md` | 🔴 Not Started |
| UX-1520 | [no saving or overhead is measured on the hardened jobserver](UX-1520-no-saving-is-measured-on-the-hardened-jobserver.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-1548 | [the 16-core three-arm subpool measurement (ceiling, widen, adaptive) is pending](UX-1548-the-16-core-three-arm-subpool-measurement-ceiling-widen-adaptive-is-pending.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1594 | [`tools-native_trace.md` and `architecture.md` say the tracer is the jobserver package's only caller and list the pool alone, and `UX-1519` put the client and the shim's policy in it](UX-1594-the-jobserver-area-chapter-says-the-tracer-is-its-only-caller-and-lists-the-package-before-its-split.md) | docs | Low | a session reading the area page before touching `tools/jobserver/` | 🔴 Not Started |
| UX-1595 | [the wrapper contract names one entry point, and the shipped `make` wrapper, its relay and `bga-token as` are in it nowhere](UX-1595-the-wrapper-contract-has-no-entry-for-the-make-wrapper-its-relay-or-the-as-mode.md) | docs | Low | an operator writing a `--wrapper-dir` in `replace` mode | 🔴 Not Started |
| UX-1610 | [a short-written record is spliced onto the next process's record and read as one](UX-1610-a-short-written-record-is-spliced-onto-the-next-and-read-as-one.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1611 | [the opens reader keeps a cut final OPENS block](UX-1611-the-opens-reader-keeps-a-cut-final-opens-block.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1612 | [an OPENS record is not written for a long element name](UX-1612-an-opens-record-is-not-written-for-a-long-element-name.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1653 | [DTLTO is read against the static pin and no jobserver on a real ThinLTO element](UX-1653-dtlto-is-read-against-the-pin-on-a-real-thinlto-element.md) | capture | Medium | R5, R1 | 🟡 In Progress |
| UX-1680 | [analyze attaches the Plane 2 report beside a published capture instead of only naming it](UX-1680-analyze-attaches-the-plane-2-report-beside-a-published-capture.md) | analysis | Medium | R1, R2 | 🔴 Not Started |
| UX-1682 | [a non-finite hook timestamp aborts the native report](UX-1682-a-non-finite-hook-timestamp-aborts-the-native-report.md) | capture | Medium | — | 🔴 Not Started |
| UX-1683 | [a spine cmdline cut at 4095 bytes carries no argv=cut marker](UX-1683-a-spine-cmdline-cut-at-4095-bytes-carries-no-argv-cut-marker.md) | capture | Medium | — | 🔴 Not Started |
| UX-1685 | [the viewer has no marker for compare's host_speed and different_work verdicts](UX-1685-the-viewer-has-no-marker-for-compares-host-speed-and-different-work-verdicts.md) | viewer | Low | — | 🔴 Not Started |
| UX-1686 | [the capacity-hint test builds its pool by hand, so it can drift from the cli's](UX-1686-the-capacity-hint-test-builds-its-pool-by-hand.md) | guards | Low | — | 🔴 Not Started |
| UX-1687 | [a killed in-driver clang stays open, and a reused pid's -cc1 child drops it from the count](UX-1687-a-killed-in-driver-clang-stays-open-and-a-reused-pid-drops-it.md) | capture | Low | — | 🔴 Not Started |
| UX-1710 | [a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width the wrapper does not read](UX-1710-a-command-line-gnumakeflags-or-a-shell-assigned-makeflags-carries-a-width-the-wrapper-does-not-read.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1711 | [a MAKEFLAGS assignment make expands hides a width the wrapper cannot read](UX-1711-a-makeflags-assignment-make-expands-hides-a-width-the-wrapper-cannot-read.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1712 | [bash 5.2 reads past an invalid UTF-8 string in a wrapper's pattern match](UX-1712-bash-5-2-reads-past-an-invalid-utf-8-string-in-a-wrappers-pattern-match.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1713 | [dash reads a response file of tens of thousands of words in quadratic time](UX-1713-dash-reads-a-response-file-of-tens-of-thousands-of-words-in-quadratic-time.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1714 | [bga_json is quadratic in the count of tabs, newlines and five other controls](UX-1714-bga-json-is-quadratic-in-the-count-of-tabs-newlines-and-five-other-controls.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1724 | [`jobserver-protocol.md`'s `closed` row names the `Broker` as its writer and `sandbox_exit` as its only cause, and `UX-1657` writes `dead_holder` from the controller's audit too; its `release` row names the wrapper client alone](UX-1724-the-protocol-ledger-table-names-the-broker-as-the-only-writer-of-closed-and-sandbox-exit-as-its-only-cause.md) | docs | Low | a reader of the ledger deciding who closes a holder, and with which cause | 🔴 Not Started |
| UX-1725 | [`jobserver-protocol.md`'s `claimed` row says unclaimed tokens become a gone holder's `leaked` after one more decisions read with none live, and `UX-1656` expires nothing once the decisions file started over](UX-1725-the-protocol-says-an-unclaimed-drain-expires-after-one-decisions-read-and-ux-1656-stops-it-after-a-start-over.md) | docs | Low | a reader of a build whose decisions file was truncated, wondering why a drain never refunds | 🔴 Not Started |
| UX-1726 | [`cli.md`'s `jobserver_pool.conservation` entry says a `null` verdict always names its `unknown` reason and lists three; the protocol's table has eight, and `UX-1642`'s and `UX-1643`'s are not among them](UX-1726-the-conservation-bullet-in-cli-md-names-three-unknown-reasons-and-the-protocol-table-has-eight.md) | docs | Low | an operator reading a `balanced: null` in the report against the guide | 🔴 Not Started |
| UX-1727 | [`jobserver-protocol.md` says the broker's `final` row reads `vault == pool` with nothing lent, owed or minted, and `UX-1586` adds that `vault + outstanding` past the pool is never balanced](UX-1727-the-protocol-says-the-brokers-final-row-reads-the-vault-equal-to-the-pool-and-ux-1586-adds-outstanding-past-the-pool.md) | docs | Low | a reader checking a broker's `balanced: true` against the page's check | 🔴 Not Started |
| UX-1728 | [`jobserver-protocol.md` says an escape is a make whose argv carries `-jN`, its last `-j` read as the wrapper reads it, and `UX-1632` reads a command-line `MAKEFLAGS=` or `+=` width too](UX-1728-the-protocol-escape-sentence-reads-a-makes-last-j-from-its-argv-and-ux-1632-reads-a-command-line-makeflags-assignment-too.md) | docs | Low | a reader of a `pool-escape` row for a make whose width came in as `MAKEFLAGS=-j8` on its command line | 🔴 Not Started |
| UX-1741 | [a fork from a signal handler inside the hook records nothing in the child](UX-1741-a-fork-from-a-signal-handler-inside-the-hook-records-nothing-in-the-child.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1742 | [the pid-only hook writes END for a pid-1 child in a new pid namespace](UX-1742-the-pid-only-hook-writes-end-for-a-pid-1-child-in-a-new-pid-namespace.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1743 | [without kcmp, a fork child whose parent thread waits in vfork reads as shared](UX-1743-without-kcmp-a-fork-child-whose-parent-thread-waits-in-vfork-reads-as-shared.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1744 | [kcmp blocked and a foreign /proc reads a vfork child as not shared](UX-1744-kcmp-blocked-and-a-foreign-proc-reads-a-vfork-child-as-not-shared.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1745 | [without kcmp, every fork child scans every parent thread](UX-1745-without-kcmp-every-recorded-fork-child-scans-every-parent-thread.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1749 | [concurrent opens in one memory lose paths from the window](UX-1749-concurrent-opens-in-one-memory-lose-paths-from-the-window.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1753 | [`cli.md`'s findings table says its set is test-enforced, and the guard sees 8 of the 43 ids the code emits; `upstream-exposure` is one of three missing](UX-1753-the-findings-table-says-it-is-test-enforced-and-the-guard-sees-8-of-43-ids.md) | guards | Medium | — | 🔴 Not Started |
| UX-1754 | [`cli.md`'s verdict says a 1% change in the total is the significance threshold, and `UX-1579` reads a cross-host total against the median element ratio, so a +0.0% total reads REGRESSED](UX-1754-the-verdict-sentence-keeps-a-one-percent-threshold-and-a-cross-host-total-reads-against-the-median-ratio.md) | docs | Medium | — | 🔴 Not Started |
| UX-1755 | [`json-contracts.md` defines `starved` by the free-core rate, and `UX-1571` takes the reference where no sibling element ran and publishes `starved.reference`](UX-1755-json-contracts-defines-starved-by-the-free-core-rate-and-ux-1571-takes-a-sibling-free-reference.md) | docs | Medium | — | 🔴 Not Started |
| UX-1756 | [`directions-history.md`'s round-197 row closes two rows where `round-197.md` closes three, and `UX-1667`, `UX-1689`, `UX-1746` are in no round document](UX-1756-the-round-197-history-row-omits-ux-1747-and-three-closes-have-no-round-document.md) | docs | Low | — | 🔴 Not Started |
| UX-1760 | [the claims register does not see a two-part version, and two behaviour claims in `tools/` use one](UX-1760-the-claims-register-does-not-see-a-two-part-version.md) | guards | Low | the next bump, and the round that trusts the register's per-line completeness | 🔴 Not Started |
| UX-1770 | [a kept capture is re-derived by a job that can read its artifact](UX-1770-a-kept-capture-is-re-derived-by-a-job-that-can-read-its-artifact.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1786 | [a CLONE_VM child killed inside the hook stops its creator's recording](UX-1786-a-clone-vm-child-killed-inside-the-hook-stops-its-creators-recording.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1789 | [without kcmp or the page, a take cannot tell whose memory it shares](UX-1789-without-kcmp-or-the-page-a-take-cannot-tell-whose-memory-it-shares.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1790 | [`jobserver-protocol.md` says every `make -jN` beside a trusted auth is relayed, and three of round 203's `make` rules are in no guide](UX-1790-the-relay-row-says-every-make-with-a-j-is-relayed-and-the-wrappers-new-make-rules-are-in-no-guide.md) | docs | Medium | — | 🔴 Not Started |
| UX-1791 | [`round-203.md` counts seven ledger rows and four breaker passes, and the ledger and its own tables hold nine and six](UX-1791-round-203-counts-seven-ledger-rows-and-four-breaker-passes-where-the-ledger-has-nine-and-six.md) | docs | Low | — | 🔴 Not Started |
| UX-1792 | [`bga correlate --format json` refuses in a `{"refused": ...}` object, and no guide names it](UX-1792-bga-correlate-format-json-refuses-in-an-object-no-guide-names.md) | docs | Low | — | 🔴 Not Started |
| UX-1793 | [`capture-workflow.md` says `capture-context.txt` names the re-derive command, and only a run whose raw trace exceeds 40 MB writes it](UX-1793-capture-workflow-says-capture-context-names-the-rederive-command-and-only-a-run-over-40-mb-writes-it.md) | docs | Low | — | 🔴 Not Started |
| UX-1794 | [`capture-workflow.md` pastes a rebuild set of 25 elements, nine levels and six kinds, drawn before `UX-1688`'s cache-key closure, with no date](UX-1794-capture-workflow-pastes-a-rebuild-set-of-25-that-predates-the-cache-key-closure.md) | docs | Low | — | 🔴 Not Started |
| UX-1795 | [`codex-reviews.md` lists four of the merge hook's printing commands and three of its seven executors, by hand](UX-1795-codex-reviews-lists-four-of-the-merge-hooks-printing-commands-and-three-of-its-seven-executors.md) | guards | Low | — | 🔴 Not Started |
| UX-1796 | [a flush cut by exit_group leaves a truncated block](UX-1796-a-flush-cut-by-exit-group-leaves-a-truncated-block.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1800 | [no element carries how often its key changes, so blast is priced as if every element changed equally often](UX-1800-no-element-carries-how-often-its-key-changes.md) | analysis | High | R3, R8 | 🔴 Not Started |
| UX-1801 | [the rebuild-cost ranking multiplies reach by duration but not by how often the change lands](UX-1801-the-rebuild-cost-ranking-has-no-rate.md) | analysis | High | R3, R8 | 🔴 Not Started |
| UX-1802 | [declared_vs_used counts a dependency's opened files but not what kind of file, so an interface-only consumer is invisible](UX-1802-declared-vs-used-counts-files-but-not-their-class.md) | capture | Medium | R3, R2 | 🔴 Not Started |
| UX-1803 | [the what-if can drop an edge but cannot split an element into interface and implementation](UX-1803-there-is-no-what-if-for-splitting-an-element.md) | analysis | Medium | R3 | 🔴 Not Started |
| UX-1804 | [no reading says how often a repository's interface files change, nor which change at every release](UX-1804-interface-churn-in-a-source-repository-is-not-measured.md) | analysis | Medium | R3 | 🔴 Not Started |
| UX-1805 | [no reading says which source subtrees an element's build opened, so a subtree-keyed source cannot be sized](UX-1805-no-reading-says-which-source-subtrees-a-build-opened.md) | capture | Medium | R3, R2 | 🔴 Not Started |
| UX-1806 | [no lint names a shared include across layers, a cutter inside a waist, or an interface's runtime edge back to its implementation](UX-1806-no-lint-names-where-a-key-quietly-re-couples.md) | analysis | Medium | R3, R2 | 🔴 Not Started |
| UX-1807 | [no reading counts rebuilds whose artifact came out identical under a new key, so early cutoff has no price](UX-1807-identical-artifacts-under-different-keys-are-not-counted.md) | analysis | Medium | R3, R5 | 🔴 Not Started |
| UX-1809 | [an element's reads under its test runner are not told apart from its build's, so test-only dependencies stay in the key](UX-1809-test-reads-and-build-reads-are-not-told-apart.md) | analysis | Medium | R2, R3 | 🔴 Not Started |
| UX-1810 | [a component built twice, with tests on and off, is not paired, so its doubled cost is never shown](UX-1810-a-component-built-twice-is-not-paired.md) | analysis | Low | R3, R8 | 🔴 Not Started |
| UX-1811 | [the per-invocation pipeline tax is read per capture but not fitted against the graph's closure size](UX-1811-the-per-invocation-tax-is-not-fitted-against-graph-size.md) | analysis | Low | R5, R3 | 🔴 Not Started |
| UX-1812 | [recc beside the jobserver has no reading, so the claim that freed cores are lent elsewhere is unmeasured](UX-1812-recc-and-the-jobserver-are-not-read-together.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-1815 | [no scorer ranks the graph moves (split, decouple, prune, cutoff, weak edge, recc, detached tests) by gain over cost](UX-1815-no-scorer-ranks-graph-moves-by-gain-over-cost.md) | analysis | Low | R3, R8 | 🔴 Not Started |
| UX-1816 | [a non-strict review lane is not read against the strict merge lane on one commit, so neither its saving nor what it misses is known](UX-1816-the-review-lane-is-not-read-against-the-merge-lane.md) | capture | Medium | R4, R3 | 🔴 Not Started |
| UX-1820 | [a sandbox that cuts the ledger and its acquires count before any tail reads them leaves no witness](UX-1820-a-sandbox-that-cuts-the-ledger-and-its-count-before-any-tail-read-leaves-no-witness.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1823 | [a mint while an element's tokens are owed undrained is absorbed](UX-1823-a-mint-while-tokens-are-owed-undrained-is-absorbed.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1824 | [a three-signal storm cuts the teardown's entry swap with a second thread alive](UX-1824-a-three-signal-storm-cuts-the-teardowns-entry-swap-with-a-second-thread-alive.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1825 | [a SIGHUP during the capture's teardown kills the run before its status files](UX-1825-a-sighup-during-the-captures-teardown-kills-the-run.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1827 | [a failed small copy in the capture's copy-out skips every copy after it](UX-1827-a-failed-small-copy-skips-the-copies-after-it.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1829 | [a held signal re-raised at a refund's exit drops its ledger row](UX-1829-a-held-signal-at-a-refunds-exit-drops-its-ledger-row.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1830 | [dev_env_check.py reds in every agent worktree because bga resolves to the main checkout](UX-1830-dev-env-check-reds-in-every-worktree.md) | guards | Low | — | 🔴 Not Started |
| UX-1831 | [one failed ledger read books a real give-back as surplus](UX-1831-one-failed-ledger-read-books-a-real-give-back-as-surplus.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1833 | [UX-1665's erased count returns to 0 once one acquire regrows the count](UX-1833-the-erased-count-returns-to-zero-once-one-acquire-regrows-it.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1836 | [a raw-log reader that fails to start skips the copies after it](UX-1836-a-raw-log-reader-that-fails-to-start-skips-the-later-copies.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1837 | [an abandoned teardown guard re-sends a stale signal from a collection on any thread](UX-1837-an-abandoned-teardown-guard-resends-a-stale-signal-from-gc.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1840 | [a wrapper's strip of leading blanks before a MAKEFLAGS name is quadratic in dash](UX-1840-a-wrappers-strip-of-leading-blanks-before-a-makeflags-name-is-quadratic-in-dash.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1841 | [a MAKEFLAGS append after a value make keeps whole is read as if make regenerated it](UX-1841-a-makeflags-append-after-a-value-make-keeps-whole-is-read-as-if-make-regenerated-it.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1842 | [bga_json in bash drops a \001 or \177 under a caller's IFS or a later locale](UX-1842-bga-json-in-bash-drops-a-001-or-177-under-a-callers-ifs-or-a-later-locale.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1843 | [make 4.3 re-applies its inherited width past a kept MAKEFLAGS append, outside the relay](UX-1843-make-4-3-re-applies-its-inherited-width-past-a-kept-makeflags-append-outside-the-relay.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1844 | [an emptied MAKEFLAGS override hides the pool's auth from sub-makes](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md) | capture | High | R4 | 🔴 Not Started |
| UX-1845 | [an inactive GNUMAKEFLAGS conditional holding a reference reads as unread](UX-1845-an-inactive-gnumakeflags-conditional-holding-a-reference-reads-as-unread.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1846 | [an eval option carries a MAKEFLAGS width the scan never reads](UX-1846-an-eval-option-carries-a-makeflags-width-the-scan-never-reads.md) | capture | High | R4 | 🔴 Not Started |
| UX-1847 | [an unread MAKEFLAGS value beside an option's width is read over the relay](UX-1847-an-unread-makeflags-value-beside-an-options-width-is-read-over-the-relay.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1848 | [a MAKEFLAGS value make expands to a width escapes the pool](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md) | capture | High | R4 | 🔴 Not Started |
| UX-1849 | [a -j1 beside a MAKEFLAGS append is no pin](UX-1849-a-j1-beside-a-makeflags-append-is-no-pin.md) | capture | High | R4 | 🔴 Not Started |
| UX-1851 | [the make wrapper fails closed on a width it cannot prove](UX-1851-the-make-wrapper-fails-closed-on-a-width-it-cannot-prove.md) | capture | High | R4 | 🔴 Not Started |
| UX-1852 | [a dropped MAKEFLAGS width adds make's first-word dash before expansion](UX-1852-a-dropped-makeflags-width-adds-makes-first-word-dash-before-expansion.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1858 | [the gate's win, read as cores busy and peak](UX-1858-the-gates-win-read-as-cores-busy-and-peak.md) | capture | High | R4, R5 | 🟡 In Progress |
| UX-1880 | [a SIGINT after admission's stop drain read returned loses the tokens it read](UX-1880-a-sigint-after-admissions-stop-drain-read-returned-loses-the-tokens-it-read.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1881 | [a SIGINT after the broker's stop drain read returned loses the proxy's tokens](UX-1881-a-sigint-after-the-brokers-stop-drain-read-returned-loses-the-proxys-tokens.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1882 | [the harness's after-write interrupt and its open-site requests fault have no guard that reds when removed](UX-1882-the-harness-s-after-write-interrupt-and-its-open-site-requests-fault-have-no-guard-that-reds-when-removed.md) | guards | Low | R5 | 🔴 Not Started |
| UX-1883 | [the harness lands a before-write interrupt inside `_send_home`, where production defers the signal past the booking](UX-1883-the-harness-lands-a-before-write-interrupt-inside-send-home-where-production-defers-the-signal-past-the-booking.md) | guards | Low | R5 | 🔴 Not Started |
| UX-1884 | [the harness regrows requests.jsonl with fillers only, never a real request row past the reader's offset](UX-1884-the-harness-regrows-requests-jsonl-with-fillers-only-never-a-real-request-row-past-the-readers-offset.md) | guards | Low | R5 | 🔴 Not Started |
| UX-1900 | [`bga correlate --format json` refuses a run with no Plane 2 report as `{"refused", "reason"}`, an object with no `schema` stamp that no guide or contract names](UX-1900-correlate-refuses-in-json-with-an-object-no-guide-or-contract-names.md) | contracts | Medium | — | 🔴 Not Started |
| UX-1901 | [`capture-workflow.md` and the capture workflow's header paste a 25-element rebuild set counted with `wc -l`, measured under the build-edge rule `UX-1688` replaced](UX-1901-the-capture-workflow-pastes-a-25-element-rebuild-set-measured-under-the-build-edge-rule.md) | docs | Low | — | 🔴 Not Started |
| UX-1902 | [`UX-1863` is closed in `round-204.md`'s prose and not its `closed` line or the history row, and `UX-1885`, closed by the steward on #395, is in no round document](UX-1902-ux-1863-is-closed-in-round-204s-prose-only-and-ux-1885-is-in-no-round-document.md) | docs | Low | — | 🔴 Not Started |
| UX-1903 | [`jobserver-protocol.md`'s `claimed` row gives unclaimed tokens two ends (a claim, an expiry), and `UX-1663` adds a third: a later drain that reads them back within the proxy's room books them as `drain_back`](UX-1903-the-protocol-names-two-exits-for-unclaimed-tokens-and-ux-1663-adds-a-third-the-drains-read-back.md) | docs | Low | — | 🔴 Not Started |
| UX-1913 | [a command-line MAKEFLAGS width is named on 4.3 and 4.4.1 and reads false on 4.2.1](UX-1913-a-command-line-makeflags-width-is-named-on-4-3-and-4-4-1-and-reads-false-on-4-2-1.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1914 | [an unread MAKEFLAGS append leaves the earlier width in the classifier's fold](UX-1914-an-unread-makeflags-append-leaves-the-earlier-width-in-the-classifiers-fold.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1915 | [a GNUMAKEFLAGS width is named on 4.2.1, and a `-j+8` on 4.3, where make keeps the pool](UX-1915-a-gnumakeflags-width-is-named-on-4-2-1-and-a-plus-signed-width-on-4-3-where-make-keeps-the-pool.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1916 | [a make escape in a command-line MAKEFLAGS value is read as a reference](UX-1916-a-make-escape-in-a-command-line-makeflags-value-is-read-as-a-reference.md) | capture | High | R4 | 🔴 Not Started |
| UX-1917 | [a reference in a -j value position hides a width make resolves from the same argv](UX-1917-a-reference-in-a-j-value-position-hides-a-width-make-resolves-from-the-same-argv.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1918 | [an assignment the classifier cannot read leaves the width it replaced](UX-1918-an-assignment-the-classifier-cannot-read-leaves-the-width-it-replaced.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1920 | [with no /proc, a vfork child beside a leader gone by pthread_exit rewrites its owner's window](UX-1920-with-no-proc-a-vfork-child-beside-a-leader-gone-by-pthread-exit-rewrites-its-owners-window.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-1921 | [in the pid-only build with kcmp refused, a raw clone fork child's opens are written by no one](UX-1921-in-the-pid-only-build-with-kcmp-refused-a-raw-clone-fork-childs-opens-are-written-by-no-one.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1922 | [an atfork child handler's open settles a fork child into its parent's copy before the wrapper marks it](UX-1922-an-atfork-child-handlers-open-settles-a-fork-child-into-its-parents-copy-before-the-wrapper-marks-it.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1923 | [in the pid-only build a daemon child records under its parent once the parent is gone](UX-1923-in-the-pid-only-build-a-daemon-child-records-under-its-parent-once-the-parent-is-gone.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1924 | [an owner whose /proc went unreadable rewrites its whole window at every leave](UX-1924-an-owner-whose-proc-went-unreadable-rewrites-its-whole-window-at-every-leave.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1925 | [a pid 1 CLONE_VM child that hides /proc writes its owner's paths a second time](UX-1925-a-pid-1-clone-vm-child-that-hides-proc-writes-its-owners-paths-a-second-time.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1931 | [the capture's signals and stdio have no single owner, so a hangup or a dead terminal loses the run](UX-1931-the-captures-signals-and-stdio-have-no-single-owner.md) | capture | Medium | R4, R1 | 🔴 Not Started |
| UX-1932 | [a relay that refuses a `/proc/self/fd/N` auth still runs make on that pool, with no ceiling](UX-1932-a-relay-that-refuses-its-procfd-auth-runs-make-uncapped.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1933 | [a relay whose ledger write hits ENOSPC drops the build to width 1 and says nothing](UX-1933-a-relays-ledger-refusal-drops-make-to-width-one-silently.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1934 | [the frozen escape classifier reads a seven-digit make width as no escape, and no twin fixture notices](UX-1934-the-frozen-escape-classifier-reads-a-wide-make-as-no-escape.md) | capture | Low | R4 | 🔴 Not Started |
| UX-1935 | [a status dump on a nearly full disk can fail where the old write fit, and a later dump still leaves the last run's file](UX-1935-a-status-dump-on-a-full-disk-still-leaves-the-last-runs-file.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1939 | [`decompose` §5 and `fixing-guide.md:32` still launch an implementer on `opus` at 150 lines of code, the rule `UX-1906` replaced](UX-1939-the-decompose-skill-and-the-fixing-guide-still-send-a-track-to-opus-over-150-lines-and-ux-1906-replaced-that.md) | docs | Low | — | 🔴 Not Started |
| UX-1940 | [`cli.md:1365` says `--jobserver-capacity` defaults to `os.cpu_count()`, and `UX-1662` made the default the CPUs the job may use](UX-1940-cli-md-says-the-dynamic-pools-capacity-defaults-to-os-cpu-count-and-ux-1662-made-it-the-usable-cpus.md) | docs | Low | — | 🔴 Not Started |
| UX-1941 | [`UX-1662` is closed in no round document, and round 207's history row says the priced ledger starts at round 209 where the rule and its guard say 208](UX-1941-ux-1662-is-closed-in-no-round-document-and-round-207s-history-row-says-round-209-where-the-rule-says-208.md) | docs | Low | — | 🔴 Not Started |
| UX-1943 | [a status path linked to /dev/stdout makes the status dump raise where the old write went into the pipe](UX-1943-a-status-path-linked-to-dev-stdout-makes-the-dump-raise.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1950 | [a signal after bga-token's own END on a failed exec writes exit=127 where the kernel says signal](UX-1950-a-signal-after-bga-token-s-own-end-on-a-failed-exec-writes-exit-127-where-the-kernel-says-signal.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1951 | [a wrapper's zero-second --help probe now counts as a work process](UX-1951-a-wrapper-s-zero-second-help-probe-now-counts-as-a-work-process.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1952 | [a wrapped lld that leaves by _exit keeps no exit status](UX-1952-a-wrapped-lld-that-leaves-by-exit-keeps-no-exit-status.md) | capture | Low | R1, R2 | 🔴 Not Started |
| UX-1953 | [the namespace and time-namespace guards skip on a runner that refuses unshare, with nothing said](UX-1953-the-namespace-and-time-namespace-guards-skip-on-a-runner-that-refuses-unshare-with-nothing-said.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1955 | [run's own END calls getppid, so a filter that kills getppid SIGSYSes the token](UX-1955-run-s-own-end-calls-getppid-so-a-filter-that-kills-getppid-sigsys-s-the-token.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1956 | [under a close KILL filter bga-token dies before its reap END, where main wrote one](UX-1956-under-a-close-kill-filter-bga-token-dies-before-its-reap-end-where-main-wrote-one.md) | capture | Low | R1 | 🔴 Not Started |
| UX-1971 | [the pairer fuses a START with no END into its pid's next START, so a reused pid joins two processes](UX-1971-a-reused-pid-fuses-two-processes-in-the-pairer.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-1972 | [a tag value that names a recc metric moves its counters](UX-1972-a-recc-tag-value-naming-a-metric-moves-its-counters.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-1973 | [a `build-root` override collapses every recc file onto one phantom element](UX-1973-a-build-root-override-collapses-the-recc-file-owner.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-1974 | [a failed recc sidecar write publishes the previous capture's counters](UX-1974-a-failed-sidecar-write-inherits-the-last-captures-counts.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1975 | [a hostile recc statsd file in the bind costs half a minute of copy-out per file](UX-1975-hostile-statsd-lines-cost-minutes-at-copy-out.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1976 | [a foreign row in the recc sidecar loses the whole Plane 2 report](UX-1976-a-foreign-sidecar-row-kills-the-whole-report.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1980 | [a failed recc sidecar write leaves a torn `.tmp` in the run dir](UX-1980-a-failed-sidecar-write-leaves-a-torn-tmp.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1981 | [recc counters accept a negative value and non-ASCII digits](UX-1981-recc-counters-accept-negative-and-non-ascii-digits.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1982 | [an odd-named recc child is kept only when its recc was folded first](UX-1982-an-odd-named-recc-child-depends-on-fold-order.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1987 | [a symlink at one sandbox's recc nonce path moves its counters into another element's row](UX-1987-a-symlink-at-a-recc-nonce-path-moves-counters-across-elements.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1988 | [a bind that fills after the redirect probe publishes partial recc counts as counts](UX-1988-a-bind-that-fills-after-the-probe-publishes-partial-recc-counts.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1993 | [one 16 MiB statsd file of glued counter lines costs about 30 s of teardown](UX-1993-a-16-mib-statsd-file-of-glued-lines-costs-half-a-minute.md) | capture | Low | R5 | 🔴 Not Started |
| UX-1998 | [the capacity note says max-jobs and cores are missing beside a run-context that records both](UX-1998-the-capacity-note-says-max-jobs-and-cores-are-missing-beside-a-run-context-that-records-both.md) | analysis | Low | R6 | 🔴 Not Started |
| UX-1999 | [a Plane 2 report that shares no element with the run is joined without a word](UX-1999-a-plane-2-report-that-shares-no-element-with-the-run-is-joined-without-a-word.md) | analysis | Medium | R3, R6 | 🔴 Not Started |
| UX-2000 | [the page offers a Perfetto hand-off with no timeline behind it](UX-2000-the-page-offers-a-perfetto-hand-off-with-no-timeline-behind-it.md) | viewer | Low | R6 | 🔴 Not Started |
| UX-2001 | [`bga jobserver doctor` calls a pipe pair a FIFO, and the jobserver guide does not name it](UX-2001-jobserver-doctor-calls-a-pipe-pair-a-fifo-and-the-jobserver-guide-does-not-name-it.md) | docs | Low | R4 | 🔴 Not Started |
| UX-2003 | [the anonymized export refused once on a residue `lib-a` in `plane2.json`](UX-2003-the-anonymized-export-refuses-once-on-a-residue-lib-a-in-plane2-json.md) | guards | Medium | R8 | 🔴 Not Started |
| UX-2007 | [recc beside the jobserver starves the pool on a cold cache, 44% slower than recc alone](UX-2007-recc-beside-the-jobserver-starves-the-pool-on-a-cold-cache.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-2009 | [on an oversubscribed graph, auto shares the pool fairly and the giant on the critical path runs 36% longer](UX-2009-on-an-oversubscribed-graph-auto-shares-the-pool-fairly-and-starves-the-giant.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2042 | [the wrapper's value reader, bga_make_mf and bga_keep, is deleted once the gate's readings are in](UX-2042-the-wrappers-value-reader-bga-make-mf-and-bga-keep-is-deleted-once-the-gates-readings-are-in.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2043 | [the leak audit pays a dead relay's rows while its make's `+` sub-makes still run on copies](UX-2043-the-leak-audit-pays-a-dead-relays-rows-while-its-makes-sub-makes-still-run-on-copies.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2044 | [the hook stamps the parent's pool identity into each child's environment, so the classifier binds a relay by pipe identity](UX-2044-the-hook-stamps-the-parents-pool-identity-into-each-childs-environment-so-the-classifier-binds-a-relay-by-pipe.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2045 | [jsgate.so links -ldl and needs GLIBC_2.34, so a musl or older-glibc sandbox may not load the gate](UX-2045-jsgateso-links-ldl-and-needs-glibc-234-so-a-musl-or-older-glibc-sandbox-may-not-load-the-gate.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2046 | [PoolController withdraws only unread tokens, so under a saturating make the pool holds at its seed](UX-2046-poolcontroller-withdraws-only-unread-tokens-so-under-a-saturating-make-the-pool-holds-at-its-seed.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2047 | [an auth whose fd is closed on entry lets a sub-make run ungated, and say() cannot see a parent's pool the gate never saw](UX-2047-an-auth-whose-fd-is-closed-on-entry-lets-a-sub-make-run-ungated-and-say-cannot-see-a-parents-pool-the-gate-nev.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2048 | [make 4.2.1 parses the auth after reading its makefiles, so `$(shell)` children inherit fd 900](UX-2048-make-421-parses-the-auth-after-reading-its-makefiles-so-shell-children-inherit-fd-900.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2049 | [the attach relay's tail lines vanish after quiet_stdio and should go to the ledger](UX-2049-the-attach-relays-tail-lines-vanish-after-quiet-stdio-and-should-go-to-the-ledger.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2050 | [the sandbox-sum rule peaks at 5 where 4 is true, and two sandboxes of one element share a key](UX-2050-the-sandbox-sum-rule-peaks-at-5-where-4-is-true-and-two-sandboxes-of-one-element-share-a-key.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2051 | [the probe hand-off leaves residue: a path race, an unreachable unsetenv, an unguarded re-raise, a silent nofile-12 loss](UX-2051-the-probe-hand-off-leaves-residue-a-path-race-an-unreachable-unsetenv-an-unguarded-re-raise-a-silent-nofile-12.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2052 | [five guard gaps from round 213: a pid guard with no cell, a silent 701 fallback, a stall cell, a timing-sensitive chain walk, a wording-only check](UX-2052-five-guard-gaps-from-round-213-a-pid-guard-with-no-cell-a-silent-701-fallback-a-stall-cell-a-timing-sensitive.md) | guards | Low | R4 | 🔴 Not Started |
| UX-2055 | [a make 4.2.1's `$(shell)` child holds the gate's pair, as it holds make's own pipe](UX-2055-a-make-4-2-1s-shell-child-holds-the-gates-pair-as-it-holds-makes-own-pipe.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2056 | [`make MAKEFLAGS=-j2` on a 4.2.1's argv makes its sub-make a -j2 master whose plain lines hold 900](UX-2056-make-makeflags-j2-on-a-4-2-1s-argv-makes-its-sub-make-a-j2-master-whose-plain-lines-hold-900.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2057 | [on 4.2 and 4.3 the relay's `fifo:/proc/self/fd/700` source reaches plain lines unnamed after the rewrite](UX-2057-on-4-2-and-4-3-the-relays-fifo-proc-self-fd-700-source-reaches-plain-lines-unnamed-after-the-rewrite.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2058 | [`bga-token relay N --` hands its child make the top make's own pipe, unnamed](UX-2058-bga-token-relay-n-hands-its-child-make-the-top-makes-own-pipe-unnamed.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2060 | [a killed make leaves its fifo in the shared /tmp, and a later make with its pid stops](UX-2060-a-killed-make-leaves-its-fifo-in-the-shared-tmp-and-a-later-make-with-its-pid-stops.md) | guards | Medium | R4 | 🔴 Not Started |
| UX-2061 | [a sandbox under a ceiling keeps every slot change until it is emitted](UX-2061-a-sandbox-under-a-ceiling-keeps-every-slot-change-until-it-is-emitted.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2063 | [a gated make with stdout or stderr closed, under output sync, lets its children mint](UX-2063-a-gated-make-with-stdout-or-stderr-closed-under-output-sync-lets-its-children-mint.md) | capture | High | R4 | 🔴 Not Started |
| UX-2064 | [a gated sub-make warns that its -j resets the jobserver where plain make is silent](UX-2064-a-gated-sub-make-warns-that-its-j-resets-the-jobserver-where-plain-make-is-silent.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2080 | [a tagged twin's vault hold is closed unpaid by its element's exit](UX-2080-a-tagged-twins-vault-hold-is-closed-unpaid-by-its-elements-exit.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2081 | [a late tagged row is refunded twice](UX-2081-a-late-tagged-row-is-refunded-twice.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2082 | [the harness's zombie oracle is keyed by pid](UX-2082-the-harnesss-zombie-oracle-is-keyed-by-pid.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2083 | [an honest release into an exited element's proxy reads as a mint](UX-2083-an-honest-release-into-an-exited-elements-proxy-reads-as-a-mint.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2084 | [a refused `closed` row splits the readers](UX-2084-a-refused-closed-row-splits-the-readers.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2085 | [an unstamped holder's reused pid reads alive at the final read](UX-2085-an-unstamped-holders-reused-pid-reads-alive-at-the-final-read.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2086 | [an interrupt between the audit's refund and its booking refunds twice](UX-2086-an-interrupt-between-the-audits-refund-and-its-booking-refunds-twice.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2140 | [the pool withdraws only its own share of CPU pressure](UX-2140-the-pool-withdraws-only-its-own-share-of-cpu-pressure.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-2142 | [the pool's own share goes to the least-slack element first](UX-2142-the-pools-own-share-goes-to-the-least-slack-element-first.md) | capture | Low | R4, R5 | 🔴 Not Started |
| UX-2143 | [what the memory gate does for a joined element whose peak is unsettled](UX-2143-what-the-memory-gate-does-for-an-unsettled-joined-element.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2180 | [a ledger tick carries the capacity it was read against](UX-2180-a-ledger-tick-carries-the-capacity-it-was-read-against.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2190 | [the shim's other per-element keys carry the junctioned name](UX-2190-the-shims-other-per-element-keys-carry-the-junctioned-name.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2191 | [the capture's held invocations reach the report under a guard](UX-2191-the-captures-held-invocations-reach-the-report-under-a-guard.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2192 | [a capture with no build roots says it credits by short name](UX-2192-a-capture-with-no-build-roots-says-it-credits-by-short-name.md) | capture | Low | R4, R5 | 🔴 Not Started |
| UX-2193 | [blast and whatif exit 0 on an element they refuse](UX-2193-blast-and-whatif-exit-0-on-an-element-they-refuse.md) | analysis | Low | R4 | 🔴 Not Started |
| UX-2195 | [a seeded relay fault picks an occurrence the faulted walk never reaches](UX-2195-a-seeded-relay-fault-picks-an-occurrence-the-faulted-walk-never-reaches.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2211 | [admission draws the element's implicit slot from the one vault](UX-2211-admission-draws-the-element-s-implicit-slot-from-the-one-vault.md) | capture | High | R5 | 🔴 Not Started |
| UX-2214 | [a patched sandbox carries the pool into the build without the bwrap shim](UX-2214-a-patched-sandbox-carries-the-pool-without-the-bwrap-shim.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2218 | [casd's nested-execution pool sits outside the jobserver](UX-2218-casds-nested-execution-pool-sits-outside-the-jobserver.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2219 | [the patch becomes a BuildStream branch and an answer on upstream #1968](UX-2219-the-patch-becomes-a-buildstream-branch-and-an-upstream-proposal.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2226 | [a retried failed build loads a stale hook from its cached buildtree](UX-2226-a-retried-failed-build-loads-a-stale-hook-from-its-cached-buildtree.md) | capture | High | R4 | 🔴 Not Started |
| UX-2230 | [a jobserver capture's plane2.json is refused by the export policy](UX-2230-a-jobserver-capture-s-plane2-json-is-refused-by-the-export-policy.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2231 | [a refused patched snapshot leaves a run directory naming the version it disproved](UX-2231-a-refused-patched-snapshot-leaves-a-run-directory-naming-the-version-it-disproved.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2232 | [a SIGINT before bst's exec crashes the keeper without D](UX-2232-a-sigint-before-bsts-exec-crashes-the-keeper-without-d.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2233 | [a privileged launch binary clears the keeper's death signal](UX-2233-a-privileged-launch-binary-clears-the-keepers-death-signal.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2234 | [a signal the keeper does not forward kills it without D](UX-2234-a-signal-the-keeper-does-not-forward-kills-it-without-d.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2236 | [a late bst kill reads balanced false, one token short](UX-2236-a-late-bst-kill-reads-balanced-false-one-token-short.md) | capture | High | R5 | 🔴 Not Started |
| UX-2251 | [a broker takes the builder token at the sandbox, in the scheduler's order](UX-2251-a-broker-takes-the-builder-token-at-the-sandbox.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2278 | [recc remote execution runs on a second virtual pool the jobserver does not govern](UX-2278-recc-remote-execution-runs-on-a-second-virtual-pool-the-jobserver-does-not-govern.md) | capture | Low | R4, R5 | 🔴 Not Started |
| UX-2279 | [a modelled step declares its peak rss so memory-bound topologies reach the MemoryGate](UX-2279-a-modelled-step-declares-its-peak-rss-so-memory-bound-topologies-reach-the-memorygate.md) | capture | Low | R4, R5 | 🔴 Not Started |
| UX-2280 | [the graph-only replay is checked against a lab run of the same graph and durations](UX-2280-the-graph-only-replay-is-checked-against-a-lab-run-of-the-same-graph-and-durations.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2281 | [the topology generator takes its graph and durations from a real capture](UX-2281-the-topology-generator-takes-its-graph-and-durations-from-a-real-capture.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2282 | [blast radius is checked against what real bst rebuilds after one touched element](UX-2282-blast-radius-is-checked-against-what-real-bst-rebuilds-after-one-touched-element.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2283 | [the hook splits each process's wall into CPU, run-queue wait and blocked time](UX-2283-the-hook-splits-each-processs-wall-into-cpu-run-queue-wait-and-blocked-time.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-2284 | [a contention curve per tool class and host class is fitted from real captures at different widths](UX-2284-a-contention-curve-per-tool-class-and-host-class-is-fitted-from-real-captures-at-different-widths.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-2285 | [the payload charges seconds through a measured contention curve, inside its observed range only](UX-2285-the-payload-charges-seconds-through-a-measured-contention-curve-inside-its-observed-range-only.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2286 | [the scenario lab runs one small topology in CI on a host with real bst](UX-2286-the-scenario-lab-runs-one-small-topology-in-ci-on-a-host-with-real-bst.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2287 | [a raise at the restore loop's back-edge escapes signals held](UX-2287-a-raise-at-the-restore-loops-back-edge-escapes-signals-held.md) | guards | Medium | R4 | 🔴 Not Started |
| UX-2288 | [the architecture document names none of the patched pool, the keeper or the scenario lab](UX-2288-the-architecture-document-names-none-of-the-patched-pool-the-keeper-or-the-scenario-lab.md) | docs | Low | — | 🔴 Not Started |
| UX-2289 | [the lab's real-run cells are refused under a loaded four-core host](UX-2289-the-labs-real-run-cells-are-refused-under-a-loaded-four-core-host.md) | guards | Medium | — | 🔴 Not Started |
| UX-2371 | [`sh` and `buildbox-fuse` CPU is attributed to no element](UX-2371-sh-and-buildbox-fuse-cpu-is-attributed-to-no-element.md) | capture | Medium | R1, R4 | 🔴 Not Started |
| UX-2290 | [a relayed make before 4.4 with stdout and stderr closed, under output sync, segfaults](UX-2290-a-relayed-make-before-4-4-with-stdout-and-stderr-closed-under-output-sync-segfaults.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2291 | [a relayed make 4.4 with stdout and stderr closed under recursive output sync mints](UX-2291-a-relayed-make-4-4-with-stdout-and-stderr-closed-under-recursive-output-sync-mints.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2292 | [a dead auth word naming a filled stdio ahead of the live word puts the pool on that fd](UX-2292-a-dead-auth-word-naming-a-filled-stdio-ahead-of-the-live-word-puts-the-pool-on-that-fd.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2293 | [a recipe writing to a closed stdout under output sync ends make rc 0 once filled](UX-2293-a-recipe-writing-to-a-closed-stdout-under-output-sync-ends-make-rc-0-once-filled.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2350 | [a tick that outlives stop's join books a move after the final row](UX-2350-a-tick-that-outlives-stops-join-books-after-the-final-row.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2351 | [bst's children inherit BGA_BST_PATCH and BGA_BST_PATCH_LEDGER](UX-2351-bst-s-children-inherit-the-patch-s-env.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2352 | [a shim row lost to a full filesystem leaves no unrecorded mark](UX-2352-a-shim-row-lost-to-a-full-filesystem-leaves-no-unrecorded-mark.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2353 | [joined_load re-reads the whole decisions file every tick](UX-2353-joined-load-re-reads-the-whole-decisions-file-every-tick.md) | capture | Low | R5 | 🔴 Not Started |
| UX-2354 | [a jobserver arm pays a 1.6 s head before bst builds anything](UX-2354-a-jobserver-arm-pays-a-1-6-s-head-before-bst-builds.md) | capture | Medium | R4, R5 | 🔴 Not Started |
| UX-2355 | [an admission arm hung for 82 minutes on the grant fixture](UX-2355-an-admission-arm-hung-82-minutes-on-the-grant-fixture.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2356 | [the arms' ticket count reads a field the report dropped](UX-2356-the-arms-ticket-count-reads-a-field-the-report-dropped.md) | capture | Medium | R5 | 🔴 Not Started |
| UX-2294 | [more than eight dead auth words leave a closed stdio unfilled](UX-2294-more-than-eight-dead-auth-words-leave-a-closed-stdio-unfilled.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2295 | [a backslashed auth option hides a magic-link word from jsgate](UX-2295-a-backslashed-auth-option-hides-a-magic-link-word-from-jsgate.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2296 | [a live relative auth word that names a stdio after make's chdir is filled into](UX-2296-a-live-relative-auth-word-that-names-a-stdio-after-make-s-chdir-is-filled-into.md) | capture | Low | R4 | 🔴 Not Started |
| UX-2333 | [the lab's reference bounds are never applied, so every real run is judged on provisional ones](UX-2333-the-lab-s-reference-bounds-are-never-applied-so-every-real-run-is-judged-on-provisional-ones.md) | capture | High | R4, R5 | 🔴 Not Started |
| UX-2335 | [C3 cannot judge a pool whose clients are all plain make, because make writes no ledger rows](UX-2335-c3-cannot-judge-a-pool-whose-clients-are-all-plain-make-because-make-writes-no-ledger-rows.md) | capture | Low | R4, R5 | 🔴 Not Started |
| UX-2336 | [a second unwind signal after the lab restores its handlers kills it by the default action](UX-2336-a-second-unwind-signal-after-the-lab-restores-its-handlers-kills-it-by-the-default-action.md) | capture | Medium | R4 | 🔴 Not Started |
| UX-2410 | [a test file a pull request adds first meets load and the floor Python on main](UX-2410-a-test-file-a-pull-request-adds-first-meets-load-and-the-floor-python-on-main.md) | guards | High | — | 🔴 Not Started |
| UX-2411 | [main is unprotected, so a pull request merges ahead of its own checks](UX-2411-main-is-unprotected-so-a-pull-request-merges-ahead-of-its-own-checks.md) | guards | Medium | — | 🔴 Not Started |
| UX-2412 | [bst-tests runs the whole suite twice more on every pull request](UX-2412-bst-tests-runs-the-whole-suite-twice-more-on-every-pull-request.md) | guards | Medium | — | 🔴 Not Started |
| UX-2413 | [lanes collide on six registers each of them appends to](UX-2413-lanes-collide-on-six-registers-each-of-them-appends-to.md) | guards | High | — | 🔴 Not Started |
| UX-2414 | [a breaker Low costs a task file, and Lows close while Highs rise](UX-2414-a-breaker-low-costs-a-task-file-and-lows-close-while-highs-rise.md) | guards | Medium | — | 🔴 Not Started |
| UX-2415 | [the costliest lane has no price, and a session is priced before it ends](UX-2415-the-costliest-lane-has-no-price-and-a-session-is-priced-before-it-ends.md) | guards | Medium | — | 🔴 Not Started |

**The narrative round headings below are retired at round 94**
(`UX-763`): each one hand-types an id range and a date that a register
would derive, and typing rounds 95 on by hand is the fifth disagreeing
record `UX-763` found, not a sixth fix for it. `UX-744`'s register is
where a later round's id range and date belong; `UX-757` is where a
round's own document belongs. The existing headings stay, unedited,
as the record of what each round already claimed.

## UX-706..UX-711: the ninety-fourth round — the pipeline, and which model runs which shape (2026-09-05)

A process round. The user asked where a simpler model can take
batches of tasks that need no design, what the optimal pipeline is,
and how context spent balances against tasks closed. Measured (a
researcher on `sonnet`; the session on its own transcript): the
ledger had never priced an `implementer` or a `verifier`; the
`decompose` block appears in 0 task files; of 60 closed tasks 38 %
name a file, 5 % name a guard and a mutation, 15 % touch a contract
or process surface; the orchestrator's eleven context rebuilds were
73 % of its tokens since round 46. Landed: a task's **shape**, derived
from its text by `dev_close_task.py --shape` and held by `--check`
(`UX-706`); the `implementer` on `sonnet` for mechanical and bounded
shapes, writing the Outcome's measured parts; the `decompose` skill's
shape and batch sections; `CLAUDE.md`'s pipeline; the guide's §1.5.
The round is [`docs/audits/round-94.md`](../../audits/round-94.md).

**Filed.** The orchestrator's rebuilds counted (`UX-707`), the first
batch priced per shape (`UX-708`), a batch `--move` (`UX-709`), a
ledger row derived from the transcript (`UX-710`), a tool result
longer than a screen to a file (`UX-711`).

## UX-693..UX-705: the ninety-third round — the gate holds the numbers, the review holds the design (2026-09-05)

A design round. The user asked how to keep the code in shape as the
tree grows: no refactoring cadence, stale comments, rising complexity;
revise the analysis rules; more analysis on the GitHub gate without a
slower inner loop; CodeQL for navigation; metrics delegated to tools
with review kept for design; a cheap self-review skill. The
measurement (a researcher, on `sonnet`): the gate is `ruff` with the
`F` family alone, under a comment that calls the tree "~30-module"
and promises a later task — 104 modules, no task; 84 functions over
McCabe 10 and `format_text` at 548 lines; 270 `pyright` errors, no
type step; 2 bandit Highs, no lockfile, no Dependabot; 12,906 viewer
lines never linted; stale identifiers in comments 0 of 1,585, round
numbers in code 31. The argument is Direction 19; the round is
[`docs/audits/round-93.md`](../../audits/round-93.md).

**Six corrections, thirteen filings.** The cadence is not missing, the
measurement is: a finding baseline — every current finding by
identity, the gate red on any new one, the list only shrinking — and
a size ledger for what has no identity (`UX-694`), worked down on the
reporters' model a batch a commit (`UX-705`) while the size ledger's
top row is the refactor stream's queue, renderers first (`UX-695`), after
the rule set is widened by layer in one auto-fix commit with the
tools pinned (`UX-693`). Stale comments are counts, promises and
history, not names — the register's unguarded rows (`UX-696`). Three
shelves: auto-fixed, baselined (types, `UX-697`), and gate-only on
GitHub — code scanning, a lockfile and audit, Dependabot, secret
scanning (`UX-698`), the viewer linted as one module graph
(`UX-699`). CodeQL declined for navigation; an AST symbol index
instead (`UX-700`). The self-review is `REVIEW.md` on the diff, on
the reporters' model, routed by the impact set (`UX-701`). And two
the brief did not ask for: a performance ratchet at the gate
(`UX-702`) and a weekly mutation run on the touched modules
(`UX-703`).

## UX-685..UX-692: the ninety-second round — the suite verifies what was built, the walk what was promised (2026-09-05)

A design round. The user asked how to keep the tool in shape when
hand exploration finds a problem every time the suite does not: an
exploratory cadence on a cheaper model tied to the release, impact
analysis at the design stage, a hierarchical backlog, and a planned
restructuring of the specification and the architecture document.
The inventory (a researcher, on `sonnet`): 472 one-claim files and
three journey-shaped ones; the journey guard with an answer key
(`UX-402`) real and unchanged since round 64; no property-based test,
no flake ledger, no release gate on a walk, no area field on 682
tasks, no module→contract→guide index; the batch gate settled against
batching (`UX-500`); the spec's edge decisions taken. The argument is
Direction 18; the round is
[`docs/audits/round-92.md`](../../audits/round-92.md).

**Five corrections, eight filings.** Make the journey the unit and
every finding an answer-key row (`UX-685` — a seeded scenario, driven
on the reporters' model and judged on the session's). Tie the walk to
the release and make the release wait for it (`UX-686`). Derive the
impact set with one tool instead of five greps (`UX-687`) and give
every task an area with generated area pages, a view rather than a
move (`UX-688`). Do not restructure the spec — it is layered — and
move the architecture document's prose into the area pages one track
at a time (`UX-689`). And three the brief did not ask for: a shape
budget for the suite with a filed test analysis per feature
(`UX-690`), a flake ledger (`UX-691`), and a seeded sweep over
generated projects asserting the thirteen invariants for any shape
(`UX-692`).

## UX-675..UX-684: the ninety-first round — whose question utilization is (2026-09-05)

A design round. The user asked whether the tool can answer the CI
owner's "are the cores the binding resource without overcommitting
memory", the element owner's incoming dependencies and blast radius,
and the graph owner's shape evidence for cold and cached builds — and
asked to be challenged. The inventory (a researcher, on `sonnet`):
builders and `max-jobs` known; every over-time surface counting
processes, not cores; `idle_periods` computed and never published;
memory a series with no CPU field and a model with no place in the
sweep; fan-out deep, fan-in absent; the foundation exemption by kind,
so a toolchain is not exempt; change frequency absent; remote
execution deliberately unfiled since round 1. The argument is
Direction 17; the round is
[`docs/audits/round-91.md`](../../audits/round-91.md).

**Four corrections, then ten filings.** The objective is the
utilization *envelope* — cores busy against capacity and memory
headroom, as a series — and its violations as intervals, not a core
count (`UX-675` the cores series, `UX-676` the envelope and the
user's interval table with elements per builder, `max-jobs`, Plane 2
counts, neighbours and a scoped Perfetto query). Per-element
`max-jobs` tuning approximates what a jobserver every sandbox joins
would do dynamically, and the tool owns the injection path to try it
(`UX-677` the advisor under a no-overcommit constraint, `UX-678`
memory in the sweep, `UX-679` the jobserver spike). Remote execution
is two mechanisms the tool prices without building either
(`UX-680`). A blast threshold is replaced by expected rebuild cost
from the logs the project already keeps (`UX-681` fan-in and the
dominator, `UX-682` change frequency and co-change with split /
consolidate decided on it, `UX-683` the foundation tier declared,
`UX-684` the cached-build verdict beside the cold one).

## UX-663..UX-674: the ninetieth round — the process given a ledger, and the page looked at (2026-09-05)

Two halves, in the user's order. First the process: context and
models (`UX-663`, closed — the reporters run on `sonnet` and their
frontmatter says so), the walk and the design review as skills
(`UX-664`, closed), the page's census as a tool a walker reads instead
of driving (`UX-665`), and a run ledger with a friction line and a
runs band (`UX-666`) — `docs/audits/agent-runs.md` opens with twelve
reconstructed runs. Then the design review, the `design-review`
skill's first run, on a fresh capture with all three planes and
seven screenshots. The round is
[`docs/audits/round-90.md`](../../audits/round-90.md).

**What the pictures showed.** A rail of 82 entries with no disclosure,
16 visible without scrolling, a mark that never comes into view, and
a scrollbox inside it (`UX-667` — the rail as a source list, §3h). A
reader select 759 px from its own description, whose promotion draws
nothing (`UX-668` — a reader is a shape, not a hue: the select and
its question move to the header, promoted sections get a left rule,
no per-role hues under §4). The next steps rendered twice, once as a
table with raw keys in its From column (`UX-669` — a runbook is a
shape, §1e). The first rail click into a folded chapter landing 687
px above its section (`UX-670`). Two controls that change the view
and leave the URL behind (`UX-671`); a blocked pop-up whose refusal
never renders (`UX-672`); sixteen tables offering a Top 10 they cannot
fill (`UX-673`); eighteen font sizes, an h3 larger than its h2 and
130-character lines (`UX-674`). Of 184 control classes driven, 175
did what their label says.

## UX-563..UX-586: the eighty-second round — the documents, read against the tool (2026-09-03)

The brief: the tool has moved far from where its documents were
written — review every document against the implementation and make
the ground firm. Five researchers, one per document group, checked
each claim by running something. The round is
[`docs/audits/round-82.md`](../../audits/round-82.md); it is also
Review 13 in the architecture-review log.

**The pattern, in every group:** a sentence a guard reads is exact to
the digit; a sentence no guard reads has drifted at the rate the tool
moves. So the filings ask for derivation and dating, not rewriting.

**Specification** (`UX-563`..`UX-568`): the core holds to the
constant and Part 32 row-for-row; Part 8.2's `UNKNOWN` holder is
unreachable, Parts 23 and 27 exist nowhere else, Part 29 is wired to
`None` while the store holds its series, I6 has no guard and no
code, and the spec has no index of which Part a guard holds.
**Architecture** (`UX-569`..`UX-573`): a 2026-08 count, two files
that do not exist, a capture-workflow document behind its own yml,
ingestion facts on `bst` 2.7.0, "by construction" unamended, and a
context map that cannot see below `tools/` or inside `bga/viewer/`.
**Guides** (`UX-574`..`UX-579`): invalid arguments exit 2 (the
table says 1), a documented `| head` prints a traceback, the
question count three ways, the example store's own advised compare
refuses with exit 6, five verbatim blocks neither dated nor fresh,
and a docs guard that reads command words but never flags.
**Design** (`UX-580`..`UX-583`): the roles table denying
`store-aggregate/v1`, directions without a status so two tails went
silent, the styleguide's §7 ledger stale, the round history missing
rounds. **Process** (`UX-584`..`UX-586`): thirteen stale figures,
the card's guard column counted not read, the premise detector
reading 0 % against a round that reports seven. Landed with the
round: the `review` skill — the checklist as commands.

## UX-522..UX-536: the seventy-ninth round — the controls walked, the suite weighed (2026-09-02)

Four asks after rounds 75-76 closed the process slate (rounds 77-78 then measured and implemented three field reports): what more the
workflow can shed; every `bga view` control audited in a browser for
reachability, usability, logic and duplication, on a page with both
planes; the `resource_blast` table that grows a second table under
"All rows", and its class; and which surfaces grow without bound as
a project gains elements or a store gains runs. The round is
[`docs/audits/round-79.md`](../../audits/round-79.md).

**The workflow.** `UX-500`'s first count (Regime A, 15 suite runs,
~80 min of gate, two misses both census-class) and CI's own
reference (40 browser files = 51 % of the suite's seconds, each
exporting and booting the same page) give the next four cuts: the
selector carries the census set and runs from a pre-commit hook
(`UX-522`), one export and one Chromium per session (`UX-523`), a
coverage-measured touching map adopted from CI (`UX-524`), and a
track's tokens split by phase (`UX-525`).

**"All rows".** No second table exists: `tables.js:77-78` selects
every `<tr>` under the outer tbody at any depth and re-appends what
it kept, so nested fold rows migrate into the parent — 624 rows on a
60-row table, badge "624 of 60", folds opening empty. Sort, Top-N,
the badge, the copy count and the strip share the descent; five
tables on a fresh two-plane page are wrong at rest, and `UX-366`'s
guard is green because no fixture has the shape (`UX-532`).

**The controls, 782 in 193 classes,** every class driven: reachable
and logical throughout, Expand moves and never copies, 12.8 %
repeated text against a 21 % budget. Filed: the served page is the
capture-time analysis with six Plane 2 terms and a section missing
and no way to say so (`UX-533`); Focus answers 25,501 px above the
button (`UX-534`); `producer` published twice and the rail listing
two labels twice (`UX-535`); four controls that say less than they
do (`UX-536`).

**What grows.** Thirty-seven of forty-one leaf sections are flat
from 14 to 4,002 elements. The volume budget's "to 4,000" class is
asserted at 1,202 and breached 2.1-2.7× at 4,002 (`UX-526`); one
`<select>` carries an option per element (`UX-527`); the served store
section and run picker are O(N runs) beside sparklines windowed to
twelve (`UX-528`); the export's data half is 427 B per element under
a reporting-only ceiling, with every hidden row held twice (`UX-529`);
a real 740-processes-per-element capture meets the 8,000-track
ceiling and loses the timeline whole (`UX-530`); `bga analyze` is
n^1.6-1.9, 45 s at 4,002 (`UX-531`).

## UX-497..UX-506: the seventy-fourth round — the workflow, measured (2026-09-01)

The brief: deduce the agents' workflow from what the repository holds
and make it faster and lighter — the slow-down as tests grow,
decomposition into parallel tracks, test analysis as a practice, a
lifecycle sized for this project, context economy, and the sibling's
register. The round is [`docs/audits/round-74.md`](../../audits/round-74.md).

**Measured, not felt.** The suite is 5m30s at `-n auto` with the bst
tier (three documents said 3m15s or 4m45s); a session reads 60 KB of
process documents before its task file; Outcomes run a median 114
lines; tests and task files grew five times faster than code since
round 64; 19 of 162 commits were CI-reference or index housekeeping.

**Landed and closed in the round:** `UX-497` (a Register section in
`CLAUDE.md` and the guard that holds the tree to it — five mutations
red), `UX-498` (the `decompose` skill: surfaces, the input-class
partition, tracks, the batch gate), `UX-499` (the `orient` skill: ten
one-command lookups below the context map).

**Filed for the implementing session:** the batch gate measured
against the per-item suite so `UX-426`'s open question gets its
number (`UX-500`); the index counts derived rather than merged
(`UX-501`); the dev tools' story-comments moved to the task files
that already hold them (`UX-502`); a new test file recording itself
in the CI reference instead of costing a second commit (`UX-503`); an
implementer agent that may edit, in a worktree only (`UX-504`); the
rules card — the guide's twelve rules on one page (`UX-505`); the
Outcome skeleton slimmed to what a later round reads (`UX-506`).

## UX-398..UX-410: the sixty-fourth round — the walk that judged the answers (2026-08-29)

The round's brief: review the sibling's rounds 47-63, answer the
JS-dependency question `UX-397` carries, repeat the outsider walk —
this time judging whether optimization directions for the project
under test were really findable in *all* planes — and design the
test plan that catches most problems in few rounds. The full round,
with the verification scoreboard and every walk figure, is
[`docs/audits/round-64.md`](../../audits/round-64.md).

**The landing held under falsification.** Twelve sampled closures
(all eight of rounds 45-46's filings, four of the sibling's own) ran
green at HEAD and eleven of twelve went red when their mechanism was
reverted; the plane2/v3 bump correctly fired `UX-190`'s removal
rule. The one gap: the `UX-343` unit census walks only the analyze
document — a whatif hint can lose its unit silently (`UX-404`).

**The walk had an answer key.** `examples/06-macro-micro-optimization`
ships an `optimized/` twin, so the intended fixes were known before
the tool spoke: fan the declared-only chain out, drop the codegen
edge from five libs, delete `notparallel: True`. Verdict per plane:
Plane 2 names the entire key verbatim and `bga correlate` compresses
it into one paragraph with a 12.9 s projection; Plane 1 diagnoses
the class ("chain-bound", core.bst first, the `notparallel` line
named from declared variables); Plane 3 answers a real orthogonal
question (configure tax 19.7 %); Perfetto adds the one direction no
other surface gives (`waited-on-flow`: codegen slack 8,009 ms).
Directions were genuinely findable in all planes — but only after
re-running the capture from inside the project, because the
documented relative `--project` shape had silently forfeited every
Plane 2 byte (`UX-405`), and the page leaves the macro synthesis at
the terminal (`UX-407`) while four canned queries answer ~2× with
the spine on (`UX-406`).

**The library question got a measurement.** `UX-397`'s one argument
for Tabulator — sorting and filtering "in one dependency rather
than in twenty-one modules" — is factually wrong: all 31 tables
flow through one factory (`buildTable` in `structured.js`) that
already owns sorting, the 22 preset menus, Top-N and the folds.
`UX-398` records the recommendation (no library now) and replaces
the standing question with a priced rule; `UX-399` inventories what
the platform gives free — `content-visibility: auto` is virtual
scrolling for zero bytes, `IntersectionObserver` is `UX-393`'s
scrollspy.

**The test plan is the escape ledger, mechanized.** Every defect
class that mattered was caught by an audit round, not the suite —
so the plan turns the rounds' own instruments into standing guards:
the journey with its answer key (`UX-402`), populations at zero,
one and many (`UX-400`), a reachability census so no key goes
terminal-only in silence (`UX-401`), the unit census extended to
every emitter (`UX-404`), and the falsify ritual run once as a full
census (`UX-403`).

## UX-388..UX-397: the sixty-third round — the outsider walk, twice (2026-08-29)

The user's brief: capture all planes, read the report in a browser,
take the Perfetto handoff and run its SQL, and **repeat the
`snapshot` → `view` cycle** looking for view elements nobody has
noticed. Then eight design questions — can attribution and its hints
merge, do the search boxes help, can the handoff be pinned into the
rail, what would make the report navigable, does everything that could
be drawn get drawn, should one `bga view` reach more than one run, and
has the page reached the point of needing a table library.

The full walk, with every command and every figure, is
[`docs/audits/round-63.md`](../../audits/round-63.md).

**Running the cycle twice is what found the largest defect.** A cold
build and an incremental one over `examples/06-macro-micro-optimization`:

```text
                        run 1 (full)   run 2 (incremental)
page height                  9,316 px            3,347 px
sections                           71                  36
payload keys                       51                  30
```

Six named populations empty out and their sections vanish — heading,
sentence, rail entry and all — because `renderSection` returns `null`
for an empty array. The reader cannot tell "this run has no
optimization horizon" from "this version of `bga` does not compute
one", which is `UX-107`'s rule applied to coverage blocks and never to
populations (`UX-388`).

**The direct answer to "is all the captured data reachable".** It is
not: six of twenty-five Plane 2 blocks reach a browser, and the
fourteen that do not are the *did the instrument see everything*
questions — `static_census`, `spine_policy`, `max_concurrency`,
`process_count`, `wall_span_s`, `stream_coverage`. `UX-385` added a
fifteenth one round ago (`UX-389`).

**The report is seven screens with no way through it.**

```text
tables                        31        rail entries              77
  with a filter box            1        next/prev/top controls     1
  with a preset menu          22        controls reaching a
  >10 rows and no filter       4          different run            0
sections                      44        buttons                  423
  with a drawing              16
  numbers but no drawing      10
```

There is no blast-radius search — the page has two search-shaped
inputs in total (`UX-392`), the one next/prev control is a plain link
to `#next_steps` (`UX-393`), and no control reaches the second run the
store was holding while this was measured (`UX-394`).

**Attribution and its hints are the same eight keys** under two `<h2>`
headings, with the hints half rendering raw keys and their unit
suffix — "Execution on chain us" (`UX-390`). One section over,
`wall_clock_share_us` labels its rows with the composite task uid,
`codegen.bst|BUILD|BUILD|0`, which is `UX-374`'s defect in the section
it did not sweep (`UX-391`).

**The Perfetto handoff, checked in Perfetto.** Twelve of the fourteen
canned queries resolve against the emitted trace's real tables and arg
keys. The other two read what `--format chrome` does not carry:

```text
                    slices   flows   counters
trackevent             826     836        538
chrome                 663       0          0
```

`waited-on-flow` and `concurrency-curve` return zero rows against a
chrome trace and the reader concludes the build had no concurrency.
The page's embedded handoff is the trackevent protobuf, so the shipped
path is sound — this is the documented `--format chrome` invocation
taken by hand (`UX-395`).

**And the negative result the round was asked to look for.** Every one
of the 44 anchors renders real content: a first pass suggested five
blocks rendered nothing, and that was a crude string matcher rather
than the page — `43200000` reaches the reader as "43.2 s". There is no
unbound view element in the top-level payload.

`UX-397` carries the user's own suggestion (pin the handoff into the
already-sticky rail) and files the **Tabulator** question as a product
decision with the volume budget (`UX-360`, `UX-367`) as its arbiter:
31 hand-rolled tables across 21 viewer modules against a 400 KB
dependency on a 477 KB export.

## UX-375..UX-382: the sixtieth round — the capture, measured rather than assumed (2026-08-29)

The user's brief: eight questions about the capturing flow. Is Plane 2
memory-bounded all the way to the capture directory, across
combinations of element count and native components? Does the spine
cover a host tool this build produced itself? Is native `max-jobs`
captured per recipe, and what happens when nothing sets it? Should the
host's memory and swap be sampled so an OOM is diagnosable? Can a
reader see which elements sit at which graph level? Is the `.bga`
layout fixed anywhere? What else is captured and unreachable — or not
captured at all? And would normalising the data model make viewer
experiments cheaper?

Every answer below is measured on real captures taken in this session:
five generated BuildStream projects whose elements run a real `make -j4`
over gcc, from 57 to 24,360 traced processes, plus a purpose-built
fixture for the static-host-tool case.

**On disk the capture is bounded; in RAM it is `O(processes)`, as
`UX-297` said.**

```text
elements x native components            procs     raw log plane2.json    snapshot  peak RSS
1 x (4 so, 2 a, 2 exe, 1 static)           57          4k         10k         65k    36.8 M
1 x (100 so, 10 a, 10 exe, 1 static)      609         37k         10k        104k    37.7 M
4 x (100 so, 10 a, 10 exe, 1 static)    2,436        153k        198k        432k    40.6 M
10 x (100 so, 10 a, 10 exe, 1 static)    6,090        379k        248k        753k    46.2 M
40 x (100 so, 10 a, 10 exe, 1 static)   24,360       1565k        506k       2414k    74.9 M
```

64 B a process on the raw log, 97 B in the snapshot, 1,644 B resident —
which extrapolates to 4.1 GB at the 2.7 M processes `UX-297` names, and
is `UX-313`'s answered floor rather than a new finding. The column that
does *not* track processes is `plane2.json`, and one section is 77–92%
of it (`UX-375`).

**The spine's blind spot is a project shape, not an edge case.** A
fixture where `hosttool.bst` produces a `-static` executable and
`consumer.bst` runs it 200 times, captured twice:

```text
                              auto (the default)    --trace-spine=on
processes traced                              21                 221
consumer.bst                                   7                 207
codegen (the tool it ran)                 absent                 200
```

while the capture printed *"none with static binaries (the spine is not
needed)"*. The census reads local sources; a tool the build produces is
outside it, and the policy acts on the census as though it were
complete (`UX-376`). The cost of the other answer, five paired captures
of a 6,090-process fully dynamic build: 18.6s off against 19.2s on,
+3.2% at the mean with overlapping ranges and an identical process
count.

**Native `max-jobs` is recorded from the command line and nowhere
else.** Three routes, one project, one host:

```text
route                              scheduler.native_max_jobs   graph per-element max_jobs
default (nothing set)                              None                              4
$XDG_CONFIG_HOME/buildstream.conf: 2               None                              2
bst --max-jobs 2 build                                2                              4
```

The two routes people use record nothing, and `bga analyze` says so —
*"Capacity checks did not run for this run - missing: native_max_jobs"*
— while `graph.json` in the same snapshot has the resolved value. The
third route records the run and gets the graph wrong: a cold capture
shows five sandboxes running `make -j2` and the graph saying 4
(`UX-377`).

Then the four remaining questions:

- **Host memory.** Two numbers, taken once, before the build. No
  `MemAvailable`, no swap, no fault counters — while bga's own advice
  about swapping is the most repeated sentence it has. And a killed
  process is indistinguishable from a wrapper that `_exit()`ed: the
  spine writes `exit=signal:9`, `bga timeline` renders it, and
  `plane2/v2` has no key for it (`UX-378`). Separately, `hook.c` calls
  `getrusage` twice and writes three fields out of each — `ru_inblock`,
  `ru_oublock`, `ru_majflt`, `ru_nvcsw`, `ru_nivcsw` are in the same
  populated struct and are dropped, which is the entire I/O and
  contention dimension for free (`UX-379`).
- **Graph level.** Published (`elements.unweighted_depth`) and rendered
  (the element table's `Depth` column). Absent from the trace: the
  dictionary's complete key list gives a slice `element`,
  `element_kind`, `task_type` and `outcome`, and no structural fact at
  all, so every question about the build's *shape* is unanswerable in
  Perfetto while every question about its timing is answerable
  (`UX-380`).
- **The `.bga` layout.** Fourteen paths, load-bearing in a dozen
  places, one of them named in Part 32. The only file-layout table in
  the docs describes a different directory with different names for the
  same two files (`UX-381`).
- **The data model.** The element entity is published in two shapes,
  24 attributes, **one** of which is in both. Any question spanning
  them is joined in the viewer, which is why a new view is expensive to
  write; 16.6% of the payload is re-spelled element names, 51.9
  occurrences each (`UX-382`).

## UX-355..UX-361: the fifty-fifth round — the page, opened rather than landed on (2026-08-28)

The user's brief: walk `bga view` again as somebody who arrives from
the GitHub page and tries to analyse their own build's efficiency —
how much has changed since round 52, what drawings would help, is the
blast/Perfetto handoff integrated, do all the controls work, does
everything in the JSON reach the page, and what is worth borrowing
from Apple.

Measured first, on the page an export actually produces, from the
fixtures **in place** (see `UX-359` for why that matters):

```text
                 round 52      round 55 landed / opened
golden height   11,286 px       3,548 / 13,844
macro  height   18,148 px       5,588 / 24,689
golden sections       28            43
macro  sections       37            58
golden words       3,448         5,034
macro  words       5,026         8,174
golden inputs         81            18
macro  inputs        120            28
schema sentences   67% of words          39% / 35%
drawings      1 spark, 0 strips   1 spark + 5 / 15 strips
```

**Rounds 53 and 54 landed.** Distance is down 69%, the schema's
sentences are behind a door, the table tools scale, and the shape
channel is built. The tension the numbers show is that the *total*
page grew by 23% and 36% while the landed page shrank — folding paid
the distance and nothing measured what moved behind the fold
(`UX-360`).

Then the four checks the user asked for:

- **Controls.** Every class pressed on the page a user gets. Ten of
  twelve work. "Expand all" is a no-op — it walks *sections*, which
  are default-open, while `UX-347` moved the fold to the *chapter*;
  and `copy-rows`, the most numerous copy control, is the one of four
  that acknowledges nothing (`UX-355`).
- **The JSON.** 89% of `golden`'s leaves and 76% of `macro_micro`'s
  reach a rendered node. 142 of the 239 misses are `element_join`:
  `DRAWN_ELSEWHERE` promises it is "merged into the one element
  table", and the merge keeps 4 of 28 fields — including twenty-three
  written recommendation sentences that exist only inside the embedded
  payload (`UX-356`). A further 71 are `provenance`, which draws the
  claim and withholds the rule that produced it (`UX-357`).
- **Blast and Perfetto.** Blast is integrated and correct: in the
  "What if I change this?" chapter, 3.3 and 5.5 screens down, the
  command read from `next_steps` with the real target and run, no dead
  search form in the export. Perfetto is *unmeasurable*: no committed
  fixture has a `build.log`, so `bga timeline` refuses, `trace_bytes`
  is `None`, and the button has never rendered in any guard,
  screenshot or review (`UX-358`).
- **Drawings.** The vocabulary is two shapes. 19 of `golden`'s 43
  sections and 29 of `macro_micro`'s 58 carry six or more numbers and
  nothing drawn — `floors`, the tool's central claim, among them,
  because neither existing shape can draw a decomposition
  (`UX-361`).

And one finding about the instruments rather than the page: every
browser guard `copytree`s `macro_micro/run` into a temporary
directory, which leaves the sibling `plane2.json` behind. Every budget
in the repository is calibrated against a page 3,343 px shorter than
the one users get (`UX-359`). It also produced — and cost this round —
one retracted finding, which is recorded in that item.

The style guide gains §1b (every published field reaches a reader),
§2d (a drawing per question), §3e (volume is a budget, not only
distance), §4c (a control acts on the scope its label names) and §6a,
which is the Apple brainstorm written down: deference, symmetry,
feedback, one primary action, and a default state that is a complete
answer — with the measurement each would cost here, and the one rule
the page already borrowed well (a fold that names its own weight:
"Where did the time go? **Show 10 sections**").

Order: `UX-359` first — it is an instrument defect and every other
item's measurement runs through it. Then `UX-356`, the largest thing
a reader is being denied, and `UX-358`, which is the only way the
flagship capability becomes checkable. `UX-355` is small and
independent. `UX-357`, `UX-360`, `UX-361` are the tail, in that order.

## UX-345..UX-351: the fifty-second round — the page, measured rather than described (2026-08-28)

The user asked for a UX test of `bga snapshot` → `bga view` under
stated principles: **high visual clarity, the fewest clicks to
important information, actionability** — and to look at the layout
widely rather than defend it, with Apple's decisions as the reference
for what "considered" means.

Measured on a real boot at 1440x900, both committed fixtures, before
anything was filed:

```text
                   height   sections   words   buttons  inputs  selects  links
golden           11,286 px         28   3,448      195      81       20    116
macro_micro      18,148 px         37   5,026      274     120       32    204
```

**The architecture is sound and the surface is not.** `UX-286`'s
chapters hold: the document reads decide → change → time → machine →
elements → believe → run, and the first screen is a verdict sentence,
three ranked elements with what each is worth, and a runnable command.
That is the story the user asked for, and it is already there.

Below it, four measurements say the same thing four ways:

- **Two thirds of the words are the schema's own sentences** — 3,388 of
  5,026 — printed beside every value on every run, *and* offered again
  behind a `?` door on the same line (`UX-346`).
- **Clicks are ~0 and distance is twenty screens.** §3b's click budget
  is met by never folding, so the cost moved to scroll, which nothing
  measures: the element table is 6.8 screens down, confidence 18.3, the
  run identity 19.6 (`UX-347`).
- **26 of 38 tables are twelve rows or shorter and carry a filter box
  per column anyway**, which is most of the page's 120 inputs; fourteen
  rendered columns have one distinct value over more than three rows
  (`UX-349`).
- **The shape channel §2 specifies is not built**: one sparkline, zero
  density strips, three drawings in twenty screens, and the element
  table §2 names by name has no strip (`UX-350`).

**The two things the tool is for are the two least visible things on
the page** (`UX-348`). Perfetto — the handoff nothing else offers — is
four closed folds 5.9 screens down with no worked example. Blast, in an
exported report, is 103 px reading *"Not available in an exported
report ... Run `bga blast <target> <run>`"*, with the rail entry
**"Blast offline"** — while the first screen, four screens above,
already prints the same command with the real target and the real path
and a Copy button.

And the census found a live defect (`UX-345`): `signals.
critical_path_length` reads **43200000** under a sentence that says
"A count of elements, not a duration". The chain is ten elements long;
43,200,000 is microseconds, and it is byte-for-byte
`floors.t_infinity_observed`. `structural.metrics.critical_path_length`
holds the real count, 10. One name, two quantities, both declared
`count`, one wrong by 4.3 million — and `UX-341`'s guard could not see
it, because that guard checks the vocabulary and this is a declaration
that disagrees with its own value.

Order: `UX-345` first and alone — it is a wrong number a reader is
being shown. Then `UX-346`, which is the largest single lever on
clarity and changes the page's height, and `UX-347` after it, because
the distance bound has to be chosen against the page that exists once
the notes have moved rather than the one that exists now. `UX-348` is
independent and is the highest-value change per line. `UX-349`,
`UX-350`, `UX-351` are the tail, in that order.

`UX-344` (the payload's depth, and its two namespace levels) is
deliberately **not** in this ordering: it proposes removing grouping
levels, and this round's brief was to look for grouping that should be
*added*. It waits for what these seven settle.

## UX-333..UX-336: the forty-sixth round — three field errors and a slowing loop (2026-08-27)

Four user observations, each measured before filed. The 120-char
slice trim interns 3,000 realistic compiles to **two names** (the
flags prefix is the shared half; full-name-plus-dropped-duplicate
costs +8.4 % gz —
[`UX-333`](UX-0333-the-name-is-the-whole-command.md)). The CSP
console spam is one path — exhibit tick labels as style attributes
against `default-src 'self'` — and Chrome *enforces*: ticks pile at
`left: 0` on served pages while the export renders them right; the
fix ships with the console/violation guard the user asked for
([`UX-334`](UX-0334-a-console-the-page-keeps-clean.md)). The
`start_time` TypeError is provably not this codebase's (never in
any commit; an extension is the likely thrower) — but the class
reproduced: one null store row kills the whole page, so error
containment moves to the section boundary
([`UX-335`](UX-0335-reading-start-time-of-undefined.md)). And the
slowing implementation loop got its levers measured: xdist takes
the suite 375→148.7 s with zero races, the "fast" tier is 335 s of
not-fast, and the ritual's mechanical tail gets a scaffold
([`UX-336`](UX-0336-the-loop-that-got-slow.md)). Full narrative:
[`../../audits/round-46.md`](../../audits/round-46.md).

## UX-324..UX-332: the forty-fifth round — the guides, walked by a stranger (2026-08-27)

The round-44 landing verified (thirteen of fourteen mutation forms
discriminating; the one evasion — first-match-blind scrollbox
guards beaten by the CSS cascade — filed as
[`UX-332`](UX-0332-the-cascade-beats-the-first-match.md)). Then the
user's proposed method: an agent under a stranger protocol walked
the READMEs and guides through install → doctor → snapshot → view
across the three planes, forbidden to read source. Fifteen
frictions, four genuine bugs no feature round had seen: the no-bst
snapshot traceback with debris
([`UX-324`](UX-0324-a-capture-that-cannot-start-says-so-and-leaves-nothing.md)),
the `--aggregate` crash on every user install
([`UX-325`](UX-0325-aggregate-crashes-on-every-user-install.md)),
the self-crashing printed "Next:" command and the flag-claim that
was never passed
([`UX-326`](UX-0326-the-tools-own-sentences-are-contracts.md)),
four documented invocations that do not exist
([`UX-327`](UX-0327-four-documented-invocations-that-do-not-exist.md)),
the `--schema` story contradicting itself
([`UX-328`](UX-0328-schema-answers-for-everything-that-emits-one.md)),
analyze and view disagreeing about Plane 2 against an explicit
never-disagree promise
([`UX-329`](UX-0329-the-terminal-and-the-viewer-disagree-about-plane-2.md)),
no committed path for a bst-less newcomer
([`UX-330`](UX-0330-the-stranger-needs-a-seed.md)), and the
README's self-contradicting excerpt
([`UX-331`](UX-0331-the-readme-excerpt-and-the-sentence-that-contradicts-itself.md)).
Full narrative: [`../../audits/round-45.md`](../../audits/round-45.md).

## UX-316..UX-321: the forty-fourth round — the report, read at arm's length (2026-08-26)

The trace-enrichment landing verified seven for seven (seventeen
mutations, all discriminating; the real `trace_processor` fetched
and twelve clauses passed), with one survivor of the dead-question
class filed as
[`UX-321`](UX-0321-the-question-that-can-never-answer.md). Then the
user's thirteen readability observations from a real capture,
ground-truthed into four classes and four style-guide sections:
exhibits drawn at annotation size (one geometry served two jobs —
§2a splits the grades and gives every exhibit its table twin,
[`UX-316`](UX-0316-exhibits-drawn-at-annotation-size.md)); apparatus
out of place (the save-the-trace line in the header, descriptions
behind hover — §2b,
[`UX-317`](UX-0317-apparatus-in-its-place.md)); the unannounced
rabbit hole (uncounted folds, nested scrollboxes, the enlarge
request — §3a's depth budget and table focus,
[`UX-318`](UX-0318-the-rabbit-hole-announces-its-depth.md)); and
unpriced reading costs (the unfolded chain, unmeasured clicks —
§3b, [`UX-319`](UX-0319-the-chain-folds-and-the-clicks-are-counted.md)),
sealed by [`UX-320`](UX-0320-the-page-conforms-to-its-new-sections.md)'s
conformance pass. Full narrative:
[`../../audits/round-44.md`](../../audits/round-44.md).

## UX-308..UX-312: the forty-third round — the trace speaks the format, not yet the language (2026-08-26)

The user's question — are we really using Perfetto's power? —
answered by reading both sides of the seam. The trace is the right
container (UX-298) carrying almost nothing: a slice says its name
alone, Plane 2's truncated to 120 characters, while the records it
came from hold CPU time, peak RSS, exit status and exec chains, and
the run holds kinds, cache outcomes, dependency edges, path
membership and identity. Perfetto's vocabulary for every one of
them sits unused: debug annotations, flows, counter tracks (pinned
"reserved rather than used"), trace identity, descriptor ordering.
Direction 15's second iteration states the rule — the artifact is
not just Perfetto's format, it is Perfetto's vocabulary — and the
orchard is filed as
[`UX-308`](UX-0308-a-slice-that-says-what-bga-knows-about-it.md)..[`UX-312`](UX-0312-questions-for-the-trace-that-can-finally-answer-them.md),
every item riding the existing streaming pass under the existing
RSS ceilings. Full narrative:
[`../../audits/round-43.md`](../../audits/round-43.md).

## UX-302..UX-306: the forty-first round — the page gets a visual contract (2026-08-25)

A design round while Direction 15 executes. The user's brainstorm —
no raw JSON unless deliberate, sparklines widely, a distribution
beside every long table, a pattern→control mapping, emphasis and
color rules, dark first — became
[`styleguide.md`](../../design/styleguide.md) and Direction 16.
Measured before ruled: `UX-267` had already won the raw-JSON war
except the labeled fold; the palette validator found the dark
tokens above the mark-lightness band and an adjacent amber↔green
CVD failure in light. Challenged where invited: dark-only became
dark-first with a print stylesheet; the density strip's
self-building draws the no-arithmetic line at "geometry yes,
printed derived numbers no"; the sibling's table folds were kept —
the missing thing was the shape of the whole, not a new mechanism.
Filed as [`UX-302`](UX-0302-the-mapping-made-law.md)..[`UX-306`](UX-0306-the-guide-joins-the-tree.md).
Full narrative: [`../../audits/round-41.md`](../../audits/round-41.md).

## UX-296..UX-301: the fortieth round — a snapshot bigger than RAM (2026-08-25)

The field showstopper: a real dual-plane capture at ~2 GB
(`plane2.json` 1.5 GB), on which `bga view` freezes and dies of
memory. Round 40 reproduced it synthetically and measured every
load path: the monolith parses at 2.9× bytes-to-RAM and the view
pays it twice before the socket exists; the store walk re-parses
every snapshot for two scalars; the merge step reads the
decompressed raw log as one string at 6.3× — ~30 GB projected. Two
architecture facts: ~95 % of the monolith is a `"processes"` list
no production reader consumes, and `UX-168`'s streaming fix never
reached the converter the view calls. The user's proposal — adopt
Perfetto's protobuf trace format — became Direction 15 with seven
rules (capture computes/view serves; events are a stream; the
artifact is TrackEvent via a stdlib emitter; aggregates not
events; the handoff inverts to the deep link; RAM is a guarded
budget), decomposed as
[`UX-296`](UX-0296-the-view-that-parses-nothing.md)..[`UX-300`](UX-0300-what-a-two-gigabyte-snapshot-does-to-a-store.md).
The sampled verification of rounds 28-39 returned six for six with
one superseded acceptance filed as
[`UX-301`](UX-0301-the-ordering-authority-moved-and-left-its-old-uniform.md).
Full narrative: [`../../audits/round-40.md`](../../audits/round-40.md).

## UX-236..UX-241: the twenty-ninth round — the process, measured (2026-08-23)

Round 28 landed nine filings and the round's own cost became the
subject. Six items, all of them about how work is done here rather than
about what the tool says:

- **`UX-238`** is the lever. `pytest tests/` is `373s`; split by
  measured per-file total, **160 files cost 18.2s** and 7 cost 159s. An
  inner loop that runs everything spends six minutes to learn what
  twenty seconds would say. Google's small/medium/large/enormous, with
  the tiers assigned from the measurement.
- **`UX-239`** — the fixing guide's context map says
  `tests/test_e2e.py   only existing test file`; `tests/unit/` alone
  holds 218. It also names one entry ritual for six different kinds of
  work; the user's observation about *streams* is what it is missing.
- **`UX-236`** — `UX-233` fixed the architecture document and left the
  front door: three commands and a flag from round 28 appear in neither
  `README.md` nor `docs/README.md`.
- **`UX-237`** — documentation a change needs and does not get has
  nowhere to go. A bug becomes a tracker row; a doc gap becomes a
  comment, or nothing.
- **`UX-240`** — skills, scoped narrowly to the procedures that get
  re-derived every session and are mechanical: verify, falsify,
  measure. Not to judgment.
- **`UX-241`** — the architecture drifted a whole axis before anyone
  noticed. Feature audits have a cadence; documentation review does
  not, and that asymmetry is the finding.

Order: `UX-238` first — everything after it is cheaper — then `UX-239`,
then `UX-236` and `UX-237` together, then `UX-240` on top of both, and
`UX-241` last because it is the cycle that keeps the rest true.
All six are done; their rows are in [closed.md](closed.md)'s chunks.

`UX-245`..`UX-247` are what `UX-241`'s **first review** found, which is
the item working rather than a coincidence: the architecture's CLI
table is two shipped subcommands behind, the end-to-end guide never
reaches the command for its own last step, and the architecture's
Verification Log is stale about its own currency.
[`../../audits/architecture-review.md`](../../audits/architecture-review.md)
is the round type, the checklist and the log; the cadence is a guard,
not a memory.

`UX-242`..`UX-244` were filed *by* `UX-237`'s new rule, on its first
application: three round-28 mechanisms whose only documentation was a
docstring or a payload note. They are what the rule is for, and the
fact that they had to be filed by hand in the round that wrote the rule
is the measurement of how long they would otherwise have waited.

## UX-227..UX-234: the twenty-seventh audit round — the map is bigger than the page (2026-08-23)

Round 27 verified the eighteen-commit landing (the round-23 slate
plus the sibling's own rounds 24-26, UX-215..226), then did what a
feature audit cannot: asked *who* the tool answers to. The user's
positioning — bga as the fact-based entry point for a team with
partly contradictory interests — became the
[role model](../../design/roles.md): eight roles, and the finding
that twenty-six rounds served four of them thoroughly (the local
optimizer, the recipe author, the graph owner, the CI gatekeeper)
and left four nearly unserved (the capacity operator, the CI user,
the release manager, the engineering lead). The fourth external
review's verdict — the presentation Pareto is exhausted — was
accepted for the served roles and challenged as a map error: it
reached the end of one role's journey, not the end of the tool. Its
strongest idea (publish the claim→evidence→query chain) became
Direction 8 and [`UX-229`](UX-0229-publish-why-bga-believes-what-it-believes.md);
its workspace/IDE trajectory was declined with round 24's own
export-survivability argument; its two cheap items were adopted
([`UX-227`](UX-0227-why-is-this-ranked-first.md),
[`UX-228`](UX-0228-focus-is-an-investigation-not-a-dimmer.md)); its
what-if sketch was adopted minus the client-side simulator it
warned against ([`UX-230`](UX-0230-what-if-you-could-choose-the-fixes.md)).
The unserved half opened Direction 9 and its first contract
([`UX-234`](UX-0234-the-store-speaks-for-more-than-one-build.md)).
The round's third strand is the repository itself: traceability
([`UX-231`](UX-0231-every-direction-names-its-reader.md)), the
backlog split ([`UX-232`](UX-0232-a-backlog-you-can-navigate-at-234-items.md)),
and the architecture/spec drift guard
([`UX-233`](UX-0233-the-architecture-document-meets-the-viewer-axis.md)).
Verification of the eighteen-commit landing returned twenty for
twenty, with the two hollow guards and the underscore probe filed as
[`UX-235`](UX-0235-the-order-the-page-asserts-and-the-order-it-has.md).
Full narrative: [`../../audits/round-27.md`](../../audits/round-27.md).

## UX-112..UX-124: the twelfth audit round (2026-08-19)

Round 12 re-verified the sibling session's fifteen-item range (UX-60,
UX-80's acceptance, UX-93, UX-95, UX-96, UX-99..UX-104, UX-105..UX-108,
plus self-filed UX-109..UX-111) the same way rounds 10 and 11 worked:
every filed acceptance re-run against retained captures and fresh real
builds, a commit-by-commit claims review including a line-level code
review of `spine.c`, and a live inspection of the capture refs,
workflows and the new `bga baseline`/`bga cache-trend` machinery. Full
narrative and the **MVP verdict**:
[`../../audits/round-12.md`](../../audits/round-12.md).

The scoreboard: ten of fifteen VERIFIED outright (UX-93's churn
conditioning survived every live case including its own true-positive;
UX-108's decision-rule discipline is the round's model), three PARTIAL
on verification-discipline grounds (recorded in their files), two
reopened — `UX-100` (the merge candidate has never fired on real data)
and `UX-106` (a measured-failing acceptance clause shipped under 🟢,
with implementation-level causes found by code review: `UX-117`..
`UX-119`). The round's own hands-on found `UX-112` (the spine×opens
combination costs **+31-44%** while each alone is ~free — and the
combination is the workflow's default configuration) and the
baseline-set edges (`UX-114`). Forward-looking: Direction 5 files the
CI comment renderer (`UX-115`), the joint capacity answer (`UX-116`),
and census-targeted spine coverage (`UX-113`).

## UX-98..UX-104: linting, and the Direction 3 decomposition (2026-08-18)

Two sources, one batch. `UX-98` is a process fix with a live defect
behind it: the round-11 status table rendered broken in GitHub's viewer
(the escape discipline is now style-guide rule 8; the linter makes it
enforced). `UX-99`..`UX-104` decompose
[`design/directions.md`](../../design/directions.md) **Direction 3**
into implementable tasks — each carries its design in `Required Fix`,
its evidence already verified in a round, and an acceptance test
against data that exists (the round-11 log tree, the retained fdsdk
refs, the dual captures).

The dependency order that falls out: `UX-99 → UX-100` (measure the
toll, then advise on granularity), `UX-93 → UX-101/UX-103` (honest
churn labels before anything trends or ranks on them), `UX-96 →
UX-103` (the refs helper feeds the trend), `UX-83 → UX-104` (the
Plane 2 channel carries the memory envelope). `UX-101` is the round's
High: it answers a question (**which element costs the team the most
per week?**) that no single-run analysis can, from data already on
every machine.

## UX-93..UX-97: the eleventh audit round (2026-08-18)

Round 11 re-verified round 10's sixteen fixes the way the header of
this file demands — every filed acceptance test re-run for real, on the
retained round-10 captures where they existed and on fresh real builds
where they did not, plus a commit-by-commit claims review and a live
inspection of the new capture refs. Full narrative:
[`../../audits/round-11.md`](../../audits/round-11.md).

The score: **fourteen of sixteen hold up**, several impressively — the
marginal gate's scale-invariance is a pinned two-scale test, the cold
capture falsified one of its sibling's findings before this audit could,
and the restructuring synthesis out-reasons the walkthrough example's
own "optimized" answer. The failures are concentrated in *verification
discipline*, not code: `UX-80` is reopened (acceptance never run — its
tests cannot fail if the join breaks), `UX-85`'s record didn't exist
until this round wrote it, `UX-82`/`UX-83` shipped verified against
substitutes for the captures their acceptance named (both now verified
on the named captures, by this round, in their files). One genuine
defect survived contact with real builds (`UX-93` — churn without
cache continuity, the round's one High), two design debts were taken
knowingly and are now named (`UX-94`, `UX-96`), one is presentation
(`UX-95`), and five self-inflicted doc regressions from the fix round
itself are batched as `UX-97`.

## UX-77..UX-92: the tenth audit round (2026-08-18)

Filed from a fresh full-cycle audit: a claims-vs-reality pass over every
substantive README/cli.md claim, a real hands-on macro→micro
optimization cycle on `examples/06` (dual-plane captures of the
baseline, a macro-only-fixed variant, and `optimized/` — **27.9s →
25.0s → 16.9s** on a real 4-core sandbox host), a grow-the-project
gate experiment (two elements added well vs badly), and a review of the
`captures/fdsdk-latest` branch plus all 24 runs of the capture
workflow. Full narrative, protocol and verdict:
[`../audit-round-10.md`](../../audits/round-10.md); the design argument the
round feeds: [`../design-directions.md`](../../design/directions.md).

The round's shape in one sentence each:

- **The analysis held up; the packaging and the promises did not.**
  Every number re-verified was right (floors, attribution identity,
  gate exit codes, the fdsdk report reproduced byte-for-byte in 0.27s),
  while the first documented command a new user runs crashes with a raw
  traceback (`UX-77`), and three separate documents promise a refusal
  the code deliberately downgraded to a warning (`UX-78`).
- **The walkthrough works — because the user supplies the synthesis.**
  Both planted problems were *found* (the `notparallel` finding is
  exemplary), but the macro fix's conclusion is never drawn from its
  own measured evidence (`UX-82`), and Plane 1's capacity advice
  actively points away from the fix `correlate` names on the same
  capture (`UX-83`).
- **The CI story's remaining gaps are now precise.** The efficiency
  gate discriminates exactly as designed at 11 elements and provably
  dilutes at 90 (`UX-79`); the capture infrastructure destroys the
  history the gate's own documentation requires (`UX-81`, `UX-86`,
  `UX-90`); and a gate can silently stop gating (`UX-87`).
- **Two new capability directions** came out of asking what the tool
  could see within a few more cycles: BuildStream's own cached logs as
  a retrospective, longitudinal third plane (`UX-91`), and cache
  effectiveness — hits, churn, trends — as a first-class analysis
  (`UX-92`).

## UX-248..UX-252: the thirtieth round — releases as contract states (2026-08-24)

The user's observation, and it has two halves that are easy to
conflate. **`bga` reads its own past output as input** — `@last`, the
baseline set, `cache-trend`, `store-aggregate` — and nothing an
artifact records says which build of the tool wrote it. And the
"what changed since I installed this" document does not exist: the
material is 3,549 lines of audit rounds and 789 lines of closed rows,
all organised by when the work happened rather than by what a consumer
sees. [Direction 10](../../design/directions.md) argues both.

- **`UX-248`** is the prerequisite and the surprise: 9 contracts are
  stamped in the code, `schemas.names()` knows 7, and **`sources/v1`
  is in no registry and no guard at all** — while being written to
  `sources.json` in every run directory and read back. The same
  "a guard that names one file will not see the second" pattern
  `UX-233` was filed against, one level up.
- **`UX-249`** — the producer stamp. Recording only; no refusal, so
  the record lands before the policy that reads it.
- **`UX-250`** — the policy: refuse when a *contract the comparison
  depends on* moved, not when the package version differs. A refusal
  that fires on every upgrade gets switched off.
- **`UX-251`** — `CHANGELOG.md`, and a version **derived** from the
  contract delta with a guard on the derivation. It consumes
  `UX-241`'s review rather than adding a second doc-sweep trigger.
- **`UX-252`** — the notes' body is generated from the closed rows; the
  head is written. A hand-written body would be the third copy of one
  fact.

Order: `UX-248` first — nothing else can enumerate contracts without
it — then `UX-249`, then `UX-251`, then `UX-250` and `UX-252`, which
both read what the first three built.

All five are done, and `0.2.0` is the first recorded release: see
[`../../../CHANGELOG.md`](../../../CHANGELOG.md).

## UX-254..UX-257: the thirty-first round — the report you can actually read (2026-08-24)

Reported from a real run after `0.2.0` merged, and **reproduced on
`main` rather than taken on trust** — the report was current, not a
stale export. Measured in a real browser on a 1,202-element run:

```text
viewport      nav.toc   % of screen   first content at   % of screen
1280x800      573px     71.6%         y=701              87.6%
1440x900      573px     63.6%         y=701              77.8%
1920x1080     573px     53.0%         y=701              64.9%
```

- **`UX-254`** — `.toc` is `position: sticky` *in the reading column*,
  so it both pushes content down 573px and covers 573px of every screen
  after a scroll; its 54 flex-wrapped links inline ~24 element names,
  which is why it looks like content; and `insertBefore(…,
  body.firstChild)` puts it above the run identity.
- **`UX-255`** — the heading arrives at y=630, after the navigation,
  and carries less than the footer does.
- **`UX-256`** — the user's "checker if everything is collapsed by
  default". It is not, deliberately: 3 of 49 `<details>` open and all
  12 sections open, both with reasons already written. Nothing asserts
  either, so drift in either direction is silent.
- **`UX-257`** — the recheck for overlap was done by hand and **cannot
  currently be a guard**: the viewer harness is a DOM shim with no
  layout engine, which is what let `UX-235`'s reversed document survive.
  The instrument is the decision to argue.

Order: `UX-254` first, then `UX-255` inside the layout it creates, then
`UX-256`; `UX-257` last, because it is the argument about what can hold
the other three.

`UX-254`, `UX-255` and `UX-256` are done. **`UX-257` is deliberately
still open**: the layout it would guard now exists, the geometry is
measured in a browser and recorded in each Outcome, and what the
guards hold is the *mechanism* rather than the pixels. Choosing the
instrument — a browser in CI, or the CSS contract and a stated blind
spot — is an argument, not an implementation, and it should be made
rather than defaulted into.

## UX-258..UX-262: the thirty-second round — a ranking says what to do (2026-08-24)

Reported from a real project: the blast analysis ranks
`linux_base_image.bst`-shaped elements first, which is true and
useless. Reproduced and measured on a 1,202-element run, plus a
122-deep one for the layout half.
[Direction 11](../../design/directions.md) argues all of it.

```text
next_steps[0]  "toolchain.bst is the first thing to fix"
toolchain.bst  downstream 1201  kind "import"  is_structural_kind TRUE

blast radius distribution, 1202 elements:
  p10 0   p50 30   p80 293   p90 465   p95 575   p99 682   p100 1201
positions 2-12:  753 753 739 727 721 720 712 709 706 702 697
```

- **`UX-258`** — the ranking includes structural kinds. `findings.py`
  applies the right rule one function away (`_criticality_findings`
  excludes them, citing `UX-76`); the blast ranking never got it.
- **`UX-259`** — `753 downstream` has no scale. It is p99.9 here and
  unremarkable in a graph of forty thousand, and the number is what
  travels into a ticket. Eleven entries inside an 8% spread are
  presented as an ordered list of what to do first.
- **`UX-260`** — where else a percentile belongs, argued per quantity
  rather than applied everywhere. Duration, sandbox tax and process
  count yes; share-of-path and run-level singletons no.
- **`UX-261`** — what the first view should lead with instead: longest
  on the critical path, then the graph's density, then what is unusual
  for its kind.
- **`UX-262`** — a 122-deep critical path grows the `signals` section
  from 2.1 to **6.2 screens** on a *smaller* run, because the
  critical-path table defaults to `All rows`.

Order: `UX-258` then `UX-259` — the ranking has to be right before its
scale is worth publishing — then `UX-261` on top of both, `UX-260`
after, and `UX-262` independently.

`UX-258`, `UX-259` and `UX-262` landed in this round; `next_steps[0]`
now reads *"layer00/mod037.bst is the first thing to fix"* and the
deep run's `signals` section is 2.5 screens rather than 6.2.
**`UX-260` and `UX-261` are filed and not implemented** — they were
asked for as brainstorms and are delivered as arguments, and the
first view is worth rebuilding once, on top of a ranking that is
already right, rather than twice.

## UX-263..UX-264: the page's own policy refused its drawings (2026-08-24)

Reported while round 32 was in validation: *"lots of errors from latest
Chrome about applying inline style violates the following content
security policy default-src, pointing to views.js"*. Reproduced on the
golden run served by `bga view` itself, in Chrome 141:

```text
                       violations   wf-fill widths   path-box grow   horizon --w
before                         15   1 distinct       1 distinct      1 distinct
after                           0   4 distinct       3 distinct      5 distinct
```

- **`UX-263`** — a style *attribute* is inline style, so the server's
  own `default-src 'self'` refused all four of the viewer's width
  channels. Console noise was the symptom; four dead drawings were the
  defect. Fixed with CSSOM rather than by relaxing the policy.
- **`UX-264`** — the shim that could not see it is written inline
  twenty-five times, so `UX-263` was a seven-file fix for a one-line
  bug. Filed, not implemented: it is a refactor, and `UX-257` is the
  larger argument it feeds.

A third report followed: the Perfetto hand-off stopped working, with
the same *"no Access-Control-Allow-Origin header is present"* shape.

- **`UX-265`** — `UX-198`'s CORS grant answered the **read** and
  nothing answered the **pre-flight**, so `BaseHTTPRequestHandler`
  replied `501` and a browser read that as the header being missing.
  Reproduced in Chrome 141 against two servers differing only in
  `do_OPTIONS`; a simple `GET` works in both, which is why this sat
  unnoticed until something made the read pre-flight.

## UX-253..UX-264: the thirty-fourth round — instruments and scales (2026-08-24)

Five open items, taken together because two of them are the same
argument: what the guards *measure with*.

- **`UX-264`** — the DOM shim was written inline twenty-five times.
  One `tests/dom_shim.mjs` now; the acceptance mutation reaches three
  files where it used to need twenty-five edits. Consolidating found
  four places the copies disagreed with a browser, including one where
  **every guard had only ever exercised a fallback branch** because no
  shim implemented `after`.
- **`UX-257`** — the geometry instrument, decided and built. The
  premise that a real browser means Playwright turned out to be false:
  node 22's built-in `WebSocket` drives Chrome in forty lines. It found
  two measurement errors of my own on its first run, then zero overlaps
  at three viewports.
- **`UX-260`** — duration, sandbox tax and process count publish
  distributions; the `no` list keeps its arguments where the next round
  will look.
- **`UX-261`** — the first view leads with the longest element on the
  critical path, and states the graph's density in one line. My first
  density rule called a star-shaped graph "spread"; that case is now a
  guard.
- **`UX-253`** — an aggregate names the contract sets it mixes. The
  rule is `UX-250`'s, applied to a set, and argued against `UX-234`'s
  host-class precedent rather than copied from it.

## UX-266..UX-272: the thirty-fifth round — the report is read, not decoded (2026-08-24)

Nine observations from a real run, measured in Chrome 141 before any
were acted on. [Direction 12](../../design/directions.md) argues all of
it, including the three where the measurement disagrees with the
diagnosis.

- **`UX-266`** — **two of the three served pages ran nothing.**
  `default-src 'self'` refuses inline *script* as it refuses inline
  style, and `sql.html` and `perfetto.html` each had one. `sql.html`
  rendered zero children; `perfetto.html`'s button had no listener.
  `UX-263` fixed the style half and checked one page. **Fixed.**
- **`UX-267`** — one line renders every object *and every array* as
  `<details>object</details>` over raw JSON: 34 cells and 32,393
  characters on a 44-element run. Filed with a spike's measurements,
  including the trap: rendering them as tables makes the document
  **2.6x longer** unless the fold is kept and merely labelled.
- **`UX-268`** — six of those maps are the same element list, and the
  seventh is keyed by *task* and shares zero keys with them. Nobody
  asked for this; it is the largest win available.
- **`UX-269`** — field lengths, measured. A flat cap is wrong: a
  `copy_text` paragraph and a caveat sentence want opposite treatment.
- **`UX-270`** — the critical path gets its own section.
- **`UX-271`** — the rail should nest, **not** become a third column:
  a JSON tree makes the document's shape the organising principle, and
  a third column undoes `UX-254`'s reading width.
- **`UX-272`** — the header is 0.1-0.2 screens of a 14-screen
  document. Worth tidying, not where the space is.

## UX-267..UX-272: the thirty-sixth round — the report reads (2026-08-24)

The six filings from round 35, in order. Measured on a served run in
Chrome 141 at every step.

```text
                          before    after
opaque "object" cells         34        0
characters of <pre>       32,393        0
document                13.8 scr  13.6 scr
tables                         6       23
sections inside cells          3        0
```

- **`UX-267`** — one function was the whole fix: `renderTable` returns a
  `<section>`, which is right for a view and wrong for a cell. `buildTable`
  is the same builder without the wrapper, and the spike's 22 phantom
  contents entries disappear with it. The fold stays, labelled
  `Downstream count · 44 entries`.
- **`UX-268`** — six folds became one 44-row, 13-column element table;
  `wall_clock_share` says it is keyed by task.
- **`UX-269`** — a long *value* truncates with the whole thing kept; a
  long *explanation* does not.
- **`UX-270`** — the critical path is its own section, and was the last
  of the sections that had been rendering into `<dd>` elements.
- **`UX-271`** — the rail nests one level, bounded at 8 with the
  remainder counted. The third column stays declined, with its argument
  beside the code that replaced it.
- **`UX-272`** — the header is one row at 1440 and stacked at 390. The
  measurement corrected the request: it is 0.1-0.2 screens, worth doing
  because it is sticky. It also exposed `--head` being one value for
  both widths, which would land an anchor 46px under the heading at
  390px.

Three guards in this round did not discriminate on first write and were
fixed rather than counted; one of them was the eleventh instance of a
grep finding its own argument.

`UX-273` and `UX-274` are what the cadence guard's **second review**
found when 26 rows had closed since the first
([`../../audits/architecture-review.md`](../../audits/architecture-review.md)):
the width-not-depth rule this round built governs every nested value in
the report and is written down in exactly one task file, and the
context map's guard globs `bga/` and `tools/` only, so the half naming
`tests/` has drifted to 5 of 12 entries and every figure in it — 218
files against 240, ~3,100 tests against 3,327, 233 closed rows against
263 — is stale. Both harnesses this axis just built, `tests/dom_shim.mjs`
and `tests/cdp.mjs`, are among the seven entries it does not name.

## UX-242..UX-246 + UX-273/UX-274: the thirty-seventh round — the documentation debt, paid (2026-08-24)

Everything `UX-241`'s two reviews filed, plus round 28's three
`UX-237` instances. Seven items, no feature: this is the round the
process asked for and the two before it deferred.

Three of the seven found their own premise wrong, and each is recorded
rather than quietly worked around:

- **`UX-244`'s measurement was a false negative.** It was filed on
  `git grep -l "upper bound, not a forecast" docs/` returning nothing.
  The guide had carried the sentence since the commit that shipped
  `UX-230`, hard-wrapped between `not a` and `forecast`. `git grep` is
  line-oriented and this repository wraps prose at 72 columns, so any
  phrase worth checking can wrap and read as absent. Every guard written
  this round normalises whitespace before matching, and the hazard
  recurred **twice more** inside the round — once in a `sed` mutation
  that silently failed to apply, once in a second guide.
- **`UX-242`'s clause 2 asked the spec to name an `analyze/v1` key that
  does not exist.** `capacity_recommendation` is computed, rendered in
  full by the text report, and dropped by the JSON renderer, while its
  sibling `memory_envelope` is a published key of `correlate/v1`. The
  guide now says so plainly and the contract gap is
  [`UX-275`](UX-0275-the-capacity-recommendation-is-text-only.md).
- **`UX-246` corrected `UX-244`, an hour after it landed.** The
  architecture chapter written for `UX-244` said summing per-element
  savings errs "in the direction that overstates". On the committed
  `examples/06` run it *understates*: `codegen.bst` is worth 0.000s
  alone and the pair `core.bst` + `codegen.bst` is worth 19.050s against
  12.050s summed, because `codegen.bst` sits on the chain that becomes
  binding the moment `core.bst` is fixed. Both directions are now
  recorded, with a measurement each.

The two guards worth keeping past this round both **recompute** rather
than trust: the journey guide's pasted `whatif` figures and the
capacity/memory chapter's pasted constraint lines are checked against
what the tool produces from the committed runs today, so a pasted number
is a claim the suite can falsify (`UX-132`). `UX-274` closes the other
half of `UX-239`'s guard, so a new file directly under `tests/` that
nobody names now reddens.

Four mutations across the round did not discriminate and were fixed
rather than counted — one of them a guard that matched the sentence
*discussing* a figure instead of the pasted figure itself, which is the
self-matching failure in its subtlest form yet.

One guard reddened on the day its subject was *done* rather than when it
broke: `test_documentation_debt_has_a_door.py` asserted that each of
`UX-237`'s three mechanisms "has a backlog row", and read only
`README.md` — so moving the three rows to `closed.md`, which is what
closing them means since `UX-232` split the index at 234 rows, looked
identical to never having filed them. It reads both halves now, and
deleting a row from either still reddens it.

**The round's own CI caught what its guards did not.** Both new
recompute-the-figures guards were pointed at the `bga snapshot` store
under `examples/06-macro-micro-optimization/.bga/`, which is ignored by
design — `bga snapshot` writes a `.gitignore` of `*` into every store it
creates (`UX-126`, `UX-189`). The full suite passed locally three times;
CI failed on all four Python versions with `FileNotFoundError` before an
assertion ran. That is `UX-213`'s defect in the form its fix did not
cover: `UX-213` made the *environment* portable and said nothing about
the *data*, and its rule — "the real capture stays as extra coverage,
never the only place a mutation would be caught" — was written in a
comment four other test files keep. The run is now committed as a 72 KB
fixture and the rule is mechanical
([`UX-276`](UX-0276-a-guard-can-rest-on-a-path-no-clone-has.md)).

## UX-277..UX-284: reported from a real report, round 38's filings (2026-08-24)

Nine observations from reading the served report, measured against it
rather than argued. Everything below is from the 1,202-element synthetic
run (`bga gen-synthetic /tmp/scale --seed 1`) and the committed
`macro_micro` fixture, in Chrome 141.

**Three of the nine are one line.** `UX-267` built `renderStructured` —
inline / bounded table / fold, by width — and wired it into
`renderPairs`, which draws `<dd>` cells. It was never wired into
`buildTable`, which draws every `<td>` in the report. That leaf
(`bga/viewer/app.js:479`) still does `raw.join(", ")` for arrays and
`JSON.stringify` for objects:

```text
18,415 <td> cells on the 1,202-element run
  raw JSON cells                     6
  joined-array cells over 60 chars  11
  "[object Object]" cells            1
  widest cell                   14,300 characters  (signals / leaves_detail)
```

So `leaves_detail` is 14,300 characters of JSON in one cell
([`UX-277`](UX-0277-every-table-cell-stringifies-its-own-structure.md)),
`CELL_TEXT_CAP` never fires because it lives on the path this one
bypasses, and the bottleneck block's nine choke points are a string
rather than rows — which is why the `structural` section has **zero**
links out of it
([`UX-283`](UX-0283-the-bottleneck-view-names-elements-you-cannot-reach.md)).
The report's "no way to go to detailed info" is not missing data; it is
data rendered as dead text.

**The magnifier is worse than reported.** It was described as working
only for critical-path elements; measured, the mechanism is the detail
cap and the numbers are starker — 1,202 elements, **24** detail blocks,
27 Inspect anchors, **2 of them resolving to nothing**
([`UX-278`](UX-0278-the-magnifier-opens-nothing-for-most-elements.md)).
This is `UX-208`'s dead-anchor defect returning at a scale `UX-216`'s
fix did not cover, and the 11-element fixture cannot see it: there,
30 anchors resolve 30 times.

**Both satellite pages are dead ends**, not just `sql.html`:
`perfetto.html`'s only internal href is `#`
([`UX-281`](UX-0281-the-satellite-pages-are-dead-ends.md)).

**Forty-three copy controls, three vocabularies, no hover text on any of
them** — and the bare `Copy` means one thing in `decision` and another
in `findings`
([`UX-279`](UX-0279-forty-three-copy-controls-and-no-way-to-know-what-they-copy.md),
[`UX-280`](UX-0280-copy-as-markdown.md)).

**Every table control is `position: static`** and 28 of 43 sit below
their own table's top, on a document 18.8 screens tall
([`UX-284`](UX-0284-the-table-tools-are-below-the-table-and-scroll-away.md)).

The Perfetto fallback line is `UX-272`'s move applied to the hand-off
page ([`UX-282`](UX-0282-the-perfetto-fallback-is-below-the-button-that-fails.md)).

**And the page's furniture is in the wrong order.** The three blocks
that answer *which run is this* are split across the document — `summary`
and `run_instance` at 1.3–1.6 screens, `producer` at 10.9 on the
synthetic run and 14.0 on the fixture — while the blast control, an
interactive question rather than a report block, is the **last** thing
on the page at 18.5 and 19.9 screens, eighteen screens from the findings
it would be asked about
([`UX-285`](UX-0285-the-identity-blocks-are-split-and-the-blast-box-is-last.md)).


`UX-286` is what Direction 13 found when the proposal to make every
block one screen was measured instead of argued: 0 of 48 sections are
within a fifth of a screen of that size, 95% are under four-fifths, and
the median is 216 pixels. Padding them would add 31.3 screens. The
report does not have blocks that are too big — it has forty-eight that
are too small and nothing that groups them.


`UX-288`..`UX-290` are what Direction 14 found when "the critical path
is shown three times" was measured instead of agreed with. The page
draws **19 element tables over 13 distinct populations**, seven pairs at
100% overlap — but the duplication is in `analyze/v1`, which publishes
the same leaf membership three times and the same critical path twice,
each a subset of the one 1,202-row element table. The page is faithful;
it renders every copy it is given. So the contract is deduplicated first
(`UX-288`) and the page's nineteen tables become presets over one
(`UX-289`) — which makes `UX-283`, `UX-284`, `UX-286` and `UX-278`
smaller rather than larger. `UX-291` is what `UX-288`'s guard found
one level down while it was being written: a finding carries each of its
numbers in up to three places — `evidence`, `provenance.evidence[].value`
and `copy_text` — each for a stated reason, and with no rule saying they
must agree.

## UX-365..UX-373: the fifty-eighth round — the walk out to Perfetto (2026-08-28)

Walked as an outside user: clone the repository, `bga snapshot`, `bga
view`, press the button, try to answer a question in Perfetto. Twelve
questions, each measured rather than argued.

```text
                                          measured           verdict
1  is the handoff always reachable?      2 of 4 fixtures      by design
2  does it work at a considerable size?  70,577px / 33,835w   UX-367
3  are the findings drawn?               18 svg / 13 at scale note below
4  are the SQL queries usable?           core.bst hard-coded  UX-369
5  do findings map to Perfetto?          0 of 11              UX-368
6  do all the controls work?             1 dead, by design    yes
7  does the top finding name the pain?   2.72s labelled       UX-365
                                         "Biggest" vs 23.1s
8  is there an answer per role?          0 roles published    UX-372
9  can tables reach every item?          25 of 1,202          UX-366
10 should the two pages be one?          3 pages, 2 errands   UX-373
11 is text duplicated?                   21.6% of blocks      UX-371
12 can Plane 2 attribute time+calls?     published, unrendered UX-370
```

**Two answers were "yes, and that is the design".** The Perfetto button
renders on exactly the captures that have a timeline and is absent
elsewhere — `UX-194`'s dead-control rule, working. Every other control
on the page draws a box and responds: driving the element table's
population select gives 1, 14 and 135 rows for `Choke points`,
`Critical path` and `Leaves`.

**The instrument was wrong before the page was.** The first pass at
question 9 cached the `<table>` node, read 25 rows for every selection
including `Choke points (1)`, and pointed at "no control works". The
handler replaces the node; a cached reference reads a detached tree.
Re-querying turned a false alarm into the real finding, which is
narrower and worse: the controls work, and the one labelled **All rows**
yields 25 of 1,202.

**Question 7 is the one that changes what a reader does.** The page's
own first screen is right — "What should I do?", the chain-bound
sentence, `core.bst saves 12.1 s`. The *findings list* is not: its first
two entries are `info`, the first of them saying it is not a finding,
and the entry carrying the word "Biggest" is worth 2.72s against a
sibling worth 23.1s. Everything downstream — `--format json`, the CI
comment — reads the list, not the screen.

**Question 3 has no item and a note.** The page draws 18 SVG figures on
`macro_micro` and **13** on the 1,202-element run: the shape channel
does not grow with the data, and at scale the drawings thin out while
the text triples. That is a real asymmetry and it is not yet a defect
anyone can act on, because nothing says how many figures a page that
size should have. `UX-367` is the budget it would hang off.
