"""UX-360: folding paid the distance, and nothing measured the volume.

Round 52's complaint was distance: twenty screens, the element table
6.8 screens down, the run identity 19.6. `UX-347` answered it with
chapters that fold, and the answer worked. Round 55 measured what the
answer cost:

```text
                    round 52      round 55 landed / opened
golden height      11,286 px       3,548 / 13,844
macro  height      18,148 px       5,588 / 24,689
golden words          3,448         5,034
macro  words          5,026         8,174
```

**The page a reader lands on is a third of what it was. The page in
total is a third bigger.** Distance was paid for with a fold, and the
volume behind the fold went unmeasured and grew — because nothing
measured it. `UX-347` bought a distance budget; "it is behind a
chapter" was a complete answer to any question about page weight.

The growth is not waste and this file does not claim it is. Round 53
and 54 built the shape channel, narrowed the table tools, moved the
schema's sentences behind a door and lifted two namespaces; round 56
landed the join's withheld fields, the provenance's rule and two new
shapes. Each was right. Together they are half again as much page, and
the round that adds the next thing needs a number to check itself
against.

**Two budgets, and they are a pair.** Landed distance is what `UX-347`
bought; total volume is what it cost. This file asserts both in one
guard so that a change trading one for the other has to say so — which
is the whole point, because the trade is exactly what happened and
nobody noticed for four rounds.

The bounds are set with headroom against the measurement below rather
than at it: a budget that reddens on the commit that lands it teaches
the next person to raise it rather than to think.
"""

import base64
import collections
import functools
import gzip
import json
import os
import pathlib
import re
import shutil
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import pages
from browser import NO_BROWSER, Browser, find_chrome

from bga import run_store

chrome = find_chrome()
needs_browser = pytest.mark.skipif(chrome is None, reason=NO_BROWSER)

# The five pages are built and opened in fixtures: 98 s of CI alone, over the suite's 300 s beside `new-tests`' six burners.
pytestmark = pytest.mark.timeout(900)

#: Measured on the finished page at 1440x900, round 59, exported with
#: `pages.export_uri` (`UX-359`), chapters opened and `details` left as
#: they are found:
#:
#: ```text
#:              elements   landed   opened    words  controls  nodes
#: golden              4    3,501   14,560    5,280       410   2,409
#: macro_micro        11    5,541   28,257    9,883       660   6,548
#: scale           1,202    4,397   54,968   35,031     1,925  22,977
#: ```
#:
#: `UX-367`: **the third row is the point.** Round 56 set one pair of
#: bounds against two 11-element fixtures, and nothing measured the
#: page at a size anyone builds at. Every opened bound was exceeded by
#: 1.6-2.8x where no guard looked.
#:
#: Two things the third row says that the first two could not.
#:
#: **The fold holds.** Landed height at 1,202 elements is *4,397 px* -
#: lower than `macro_micro`'s 5,541, and a fifth of the opened page.
#: `UX-347`'s answer scales, which is not something the 11-element
#: measurement could have shown. One landed bound serves every class.
#:
#: **The volume does not, and it is one section.** Of 33,864 words,
#: `wall_clock_share_us` is **27,657** - 82% - with 1,204 of the 1,922
#: controls and 30,859 of the 54,968 px. It is a flat
#: `{uid|BUILD|BUILD|0: microseconds}` map rendered one row per
#: element, uncapped, three sections from an element table capped at 25
#: (`UX-366`). Every other section together is 6,200 words.
#:
#: So the large class's bounds are set where the page *is*, and the
#: item that moves it is `UX-366`; this file's `not_slack` clause is
#: what will force them down when it does.
#:
#: Moving a bound is a filed reason, in the item that moves it, the way
#: `test_the_report_you_can_attach.py` records every size restatement.
#:
#: **The round-58 filing's scale figures were measured wrong**, and the
#: table above supersedes them. It reported 70,577 px against
#: `macro_micro`'s 28,213 - but 70,577 was measured with every
#: `<details>` forced open and 28,213 with them closed, so the row
#: compared two instruments. Same instrument, both ways:
#:
#: ```text
#:               chapters open   + every details open
#: macro_micro          28,257                 45,829
#: scale                54,968                 70,551
#: ```
#:
#: The overrun is real either way and smaller than filed: 1.6x, not
#: 2.1x. `_LOOK` opens chapters only, because that is what a reader
#: gets from "Expand all"; a `details` is a second, deliberate click.
#: `UX-681`: 7,000 -> 7,100. `macro_micro` landed at 7,018 once fan-in
#: shipped, and the 18 px is the element table's new "Dependencies
#: read" column pushing one header row's wrap - not a new block. A
#: hundred px of headroom rather than nineteen, so the next column does
#: not spend a round on this line; the *reason* the budget exists is a
#: page a reader can take in, and one table column is not that.
#: `UX-680`: 7,100 -> 7,300. `macro_micro` landed at 7,251 with the
#: `remote-execution-whatif` finding open in the first chapter, 7,182
#: once its text was cut from 128 to 81 words; a finding is a block the
#: reader lands on, which is what the budget prices. 118 of headroom.
#: The UI batch: 7,300 -> 7,600. 6,859 at its base; `UX-1022`'s 24px
#: targets and `UX-1018`'s chapter scale +268, the reader-string track's
#: block doors +165, 7,471 merged. Spacing, not new blocks. 129 of headroom.
#: `UX-4484`: 7,600 -> 5,300. Findings land as rows: `macro_micro` 2,973, `xl_both` 5,098.
#: `UX-4490`, `UX-4491`: 5,300 -> 3,600. The findings open on five and a table on ten rows: `macro_micro` 2,174, `xl_both` 3,395.
#: `UX-4494`, `UX-4497`: 3,600 -> 2,800. One list of fixes and steps, and a still-open finding on one line: `xl_both` 2,579 in CI's font.
LANDED_HEIGHT_PX = 2_800

#: UX-1023 (styleguide §6e.10): the compact size class (< 60rem),
#: measured at 390x844 with `pages.export_uri`. `LANDED_HEIGHT_PX` above
#: is the regular class's own bound and was never asked at this width.
#: Measured: `golden` 8,308 px, `macro_micro` 11,193 px - headroom kept
#: under 200 px each, the convention above.
#: Round 154's merged tree (`UX-1145`'s stacked pairs with `UX-1146`/`UX-1147`'s
#: cuts): 8,433 and 10,704 measured, 3 runs, spread 0 - under the bounds unraised.
#: `UX-4484`: 8,500 -> 4,650 and 11,400 -> 5,500, on 4,444 and 5,305 measured.
#: `UX-4490` to `UX-4492`: 4,650 -> 3,600 and 5,500 -> 3,900, on 3,544 and 3,699 measured, the first in CI.
COMPACT_LANDED_HEIGHT_PX = {"golden": 3_600, "macro_micro": 3_900}

#: `UX-367`: the opened bounds, per size class, largest class last.
#: Each row is `(elements at most, opened px, words, controls, nodes)`,
#: and a run is measured against the first row it fits. A page that is
#: 55,000 px at 1,202 elements may be acceptable; what was not
#: acceptable is that nobody had decided.
#:
#: `UX-366` added the fifth column, because closing it found the other
#: four blind to what it changed. Lifting the element table's cap put
#: **1,177 more rows in the DOM**, hidden - and the page measured:
#:
#: ```text
#:                  height    words  controls    DOM nodes
#: before           54,968   33,864     1,922       12,305
#: after            54,968   35,031     1,925       22,977
#: ```
#:
#: Height does not move because a hidden row occupies none, controls
#: barely move, and **`words` is nearly blind to a table**: the cells
#: carry no whitespace between them, so `textContent` renders a whole
#: six-column row as `layer00/mod023.bst9.0 s645falsecmakefalse` - one
#: "word". A budget that cannot see the page's biggest population
#: doubling is not measuring volume. `nodes` is the one that can.
#:
#: It earned itself one item later. `UX-370` projected Plane 2's
#: `by_binary`, `binary_cost` and `configure_phase` into the report and
#: `macro_micro` went 4,586 -> 6,548 DOM elements; the nodes clause is
#: what fired, and the small class's bound moved 5,500 -> 7,900 with
#: that as its reason. Height, words and controls all stayed inside
#: their bounds, so nothing else would have noticed.
#: `UX-419` restated the large class's **opened height**, and
#: `test_the_budgets_are_not_slack` is what asked for it - exactly the
#: way that clause's docstring predicted a bound would come to be
#: restated. A `dl` had no bound at all, so every map drew every pair;
#: bounding them halved the opened page. Measured either side of the
#: change, one instrument, all three runs:
#:
#: ```text
#:                        landed   opened    words   controls    nodes
#: golden        before    3,800   15,618    5,565        427    2,498
#:               after     3,800   15,618    5,565        427    2,498
#: macro_micro   before    5,965   31,804   11,127        750    5,686
#:               after     5,965   31,804   11,127        750    5,686
#: scale         before    4,763   55,998   36,536      1,940   24,291
#:               after     4,763   26,242   36,542      1,941   24,294
#: ```
#:
#: Only `scale` moves, because only there does a map hold more than
#: forty pairs - and there only height moves far, for the same reason
#: `UX-366`'s table found only `nodes` did: a bounded pair is `hidden`,
#: so it stops occupying pixels while its text and its nodes stay in
#: the document. The +6 words, +1 control and +3 nodes are the one
#: bound's badge and its "Show all N pairs" button.
#:
#: So the large class's opened height is now **below** the small
#: class's, which reads wrong and is not. Every population on the scale
#: page is bounded; the small fixtures' populations are mostly under
#: their bounds and draw in full, so the 11-element page is the denser
#: of the two once the 1,202-element one stops drawing 1,202 of
#: anything. The other four large-class bounds are still met from below
#: and are left where they are.
#: `UX-479` and `UX-475` moved the small class's **words** and nothing
#: else, and the pair is worth reading together because they are two
#: kinds of addition:
#:
#: ```text
#:                golden words   macro_micro words
#: before round          6,882              11,616
#: after UX-479          7,121              11,979   (+239, +363)
#: after UX-475          7,144              12,002   (+23,  +23)
#: ```
#:
#: The two are different kinds of addition, and the sizes say so.
#: `UX-479` is a **finding that did not exist** - what a change to an
#: element rebuilds, for the reader whose question that is - and a
#: finding is not one sentence: it is the sentence, its provenance
#: record with a cited path per element, its row in the reader's block
#: and its copy text. Hence 363 words on the eleven-element page for
#: one claim, which is the number to remember the next time a finding
#: is proposed. `UX-475` is a sentence that got **longer by one
#: number**: the graph-shape claim now says how many zero-slack
#: elements are off the critical path, which is what tells a mesh from
#: a chain. Twenty-three words, and it replaced a claim rather than
#: adding one.
#:
#: Both were trimmed as far as they read well before this bound moved -
#: the first draft of the chain sentence and its provenance rule
#: measured 12,031, and 29 words came out of it. Two more would have
#: fitted under 12,000, which is exactly the negotiating this file's
#: own note on `PAGE_BUDGET_B`-style bounds warns about, so the number
#: moves instead.
#:
#: 12,600 leaves 598 words. `test_the_budgets_are_not_slack` is
#: satisfied at 2 x 12,002 = 24,004 > 12,600, so this is still a bound
#: something can reach - and at 363 words a finding, it is not room for
#: two more.
#: `UX-526`: the large class is now asserted at **both** ends - 1,202 at
#: its bottom, the seeded 4,002-element run at its top - and its four
#: opened bounds are restated from the top, where they were breached.
#: Measured either side of that item's own change, one instrument:
#:
#: ```text
#:                        opened    words   controls    nodes   <tr> in DOM
#: scale  1,202  before   26,576   37,312      1,949   24,345         1,545
#:               after    26,576    8,247        787    5,925           273
#: xl     4,002  before   27,222  107,352      4,774   73,075         4,800
#:               after    27,222    8,263        812    8,953           306
#: ```
#:
#: Height does not move, for `UX-419`'s reason: a bounded row costs no
#: pixels. Everything else does, because the rows and the pairs the bound
#: does not show now leave the document instead of staying in it hidden.
#: The class boundary moves 4,000 -> 4,100 so the run that measures it is
#: inside it; `budget_for` refuses anything past that rather than
#: inheriting, which is the clause `UX-367` wrote for this exact shape.
#:
#: `UX-527` moved the large class's **nodes** bound one item later,
#: 10,000 -> 5,500, and `test_the_budgets_are_not_slack` is what asked
#: for it - the second time that clause has restated a bound rather than
#: a change being trusted to. The Perfetto picker drew one `<option>`
#: per element; a search box draws the eight that match:
#:
#: ```text
#:                nodes   of which perfetto-questions
#: scale  before   5,925                        1,319
#:        after    4,732                          126
#: xl     before   8,953                        4,119
#:        after    4,960                          126
#: ```
#:
#: Words move by +12 (a longer sentence beside the control) and controls
#: not at all: a `<select>` and an `<input>` are one control each, and an
#: `<option>` was never counted as one. `nodes` is the measure that sees
#: it, for `UX-366`'s reason.
BUDGETS = (
    # `UX-681`: 34,000 -> 35,000. Measured at 34,678 with fan-in: the
    # `fan_in` element columns, the `fan_in_distribution` strip in the
    # graph chapter beside the blast one it mirrors, and two findings.
    # 678 px for a section that answers the element owner's first
    # question is what this budget is *for* - it bounds growth, it does
    # not forbid it - and the class above it is untouched at 32,000,
    # which is the check that the page still gets denser with scale.
    # `UX-717`: words 12,600 -> 12,700 and 9,000 -> 9,100. The
    # eighteenth question - `were-the-cores-busy`, its `why` and its
    # two sorting-table rows - is words and nothing else: measured
    # 12,644 (+44) and 9,013 (+13), with every other column of both
    # classes unmoved. Same shape as `UX-681` above: the budget bounds
    # growth rather than forbidding it, and 56/87 of headroom is the
    # same order it left. Caught by `make test` and not by the track's
    # own `make test-touching`, which does not select this file from a
    # change to `questions.js`.
    # `UX-740`: neither budget moves, and the reason is the item's own
    # discrimination. `duration_resolution` is published only when the
    # grid erased a span, so the two committed fixtures are unmoved and
    # the two generated runs pay for it - measured either side by
    # returning `[]` from `spans_below_resolution`:
    #
    #     golden      7,745 -> 7,745   (+0)
    #     macro_micro 12,644 -> 12,644 (+0)
    #     scale       8,870 -> 8,935   (+65)
    #     xl          9,013 -> 9,078   (+65)
    #
    # Words 9,100 -> 9,200; the 50-element class is unmoved. Three
    # readings, because the first fix traded one guard for another:
    #
    #                without   trimmed   descriptions over 30 chars
    #     golden       7,745     7,745     7,745
    #     macro_micro 12,644    12,644    12,644
    #     scale        8,870     8,935     8,963
    #     xl           9,013     9,078     9,106
    #
    # The middle column held this budget at 9,078 and reddened
    # `test_every_description_is_a_sentence_worth_showing`, which reads
    # a 30-character floor on every nested description - four of the
    # five were under it. So the section cannot be both described to
    # the repository's own floor and fit inside 9,100, and the budget
    # is the one that gives: it bounds growth rather than forbidding
    # it (`UX-681`, `UX-717`). 94 of headroom, the same order as the 87
    # `UX-717` left.
    # `UX-674`: 35,000 -> 35,900. The styleguide's new type scale collapses
    # every small/quiet control onto one `--font-small` (13px) - the
    # `button.describe` door alone is 126 of `macro_micro`'s controls,
    # and every one of them moved up from an 11.2px UA-adjacent `.7rem`.
    # `words`, `controls` and `nodes` are unmoved (no content changed);
    # measured 35,813, 87 of headroom, the same order `UX-717` left.
    # The 4,100 class is untouched at 32,000 - the fixed overhead does
    # not scale with element count, so a run there stays under it.
    # `UX-683`: words 9,200 -> 9,300 on the 4,100 class only. The
    # `xl` fixture declares no foundation tier, so `foundation-
    # candidates` fires (elements at or above the top p5 fan-out, not
    # already declared) where the two `*-foundation` findings do not -
    # measured 9,200 -> 9,269, +69. The 50-element class is unmoved:
    # `macro_micro`/`golden` are small enough that neither the
    # candidate threshold nor the fixture's own kinds trip it.
    # `UX-680`: px 35,900 -> 36,300 and words 12,700 -> 12,800 on the
    # 50 class, words 9,300 -> 9,400 on the 4,100 class.
    # `remote-execution-whatif` fires on every run with a sweep - one
    # title and two or three detail lines - measured 36,263 px at 128
    # words of finding text, 36,193 px and 12,731 words at 81 after the
    # text was cut; `xl` 9,376 -> 9,349 words the same way. The budget
    # bounds growth rather than forbidding it (`UX-681`); 107, 69 and
    # 51 of headroom, the order `UX-717` left.
    # `UX-827`: px 36,300 -> 36,900 on the 50 class. The distribution
    # twin draws every mark the JSON carries - fifteen rows (deciles,
    # p99, mean) where it drew nine - measured 35,900 -> 36,822 px on
    # `macro_micro` at the twin's commit, 36,815 at the round's head;
    # words, controls and nodes unmoved. 85 of headroom.
    # `UX-830`: px 36,900 -> 38,200 on the 50 class; px 32,000 ->
    # 36,500, words 9,400 -> 9,600, nodes 5,500 -> 6,000 on the 4,100
    # class. `bottleneck.serial_chains` is a new ranked table on every
    # run; caught by `make test`, not the track's own `make
    # test-touching`, the same miss `UX-717`'s note names - this file
    # was not selected until a later commit touched `styleguide.md`
    # for an unrelated reason. Measured with and without (returning
    # `[]` from `_find_serial_chains`), `_LOOK`'s `opened` state:
    #
    #             px (with)  px (without)   nodes (with)  nodes (without)
    #     macro_micro 37,719      36,842(*)         5,767            5,548
    #     scale       32,869      30,420            5,453            5,052
    #     xl          35,646(*)   31,376             5,782            5,346
    #
    # (*) `macro_micro`'s "without" and `xl`'s "with" are read off a
    # direct fixture path rather than through `pages.pages()`'s
    # snapshot copy - the other three pairs matched the guard's own
    # numbers exactly, so the small offset this can carry is inside
    # the headroom below. Controls and `golden`/`macro_micro` words
    # are unmoved (each within its budget already). 481, 854/162/218
    # of headroom, the order the notes above leave. Re-measured on
    # the round's merged tree (`UX-827`'s twin, `UX-829`'s preset and
    # `UX-831`'s columns beside it): macro_micro 37,743 px, 12,769
    # words, 5,770 nodes; xl 35,669 px, 9,456 words, 5,785 nodes;
    # scale 32,893 px, 9,321 words, 5,456 nodes - 457/31/2,130 and
    # 831/144/215 of headroom.
    # The UI batch: words 12,800 -> 13,200. macro_micro reads 13,046;
    # `UX-1034`'s reader words, `UX-1021`'s block doors and `UX-1031`'s
    # `bga:grows` descriptions are words and nothing else. 154 of headroom.
    # Round 154's merged tree: macro_micro 37,847 px, 13,113 words (3 runs,
    # spread 0) - `UX-1152`'s card links fit once `UX-1146`/`UX-1147` cut.
    # `UX-1185` (D1): px 38,200 -> 38,400 - a table of 80 rows or fewer opens whole, and
    # macro_micro's 71-row `binary_cost` unrolls: 38,226 px measured. 174 of headroom.
    # UX-1200b, Ruslan 05:49 (ranked cards list Blocks/Depends on): px 38,400 -> 39,188, controls
    # 800 -> 868 - macro_micro's measured +788 px, +68 controls; headroom unchanged.
    # `UX-1254`: controls 868 -> 872 - the sizing card's rail link, fold, JSON door and three source
    # links (+6) on macro_micro's 866; the owner's call, pending, like UX-1200b's.
    # `UX-1249`: words 13,200 -> 13,500 - every finding draws its step (+176 words on macro_micro,
    # 13,162 -> 13,338 measured); px fell 39,522 -> 37,847 with the Info fold.
    # Round 165's merge (owner-call default): words 13,500 -> 13,700, controls 872 -> 874 - UX-1267/1270 +210 words,
    # UX-1269/1273 +99, UX-1272/1274/1276 +102, UX-1261/1275 and UX-1274 +1 control each; macro_micro 13,697 words, 874.
    # Round 175 (owner card, ~2% over the reading): words 13,700 -> 14,200; review rework, same rule: controls 874 -> 908 (macro_micro 890).
    # `UX-1578`: words 14,200 -> 14,400 - the `upstream-exposure` finding's card (macro_micro 14,201 measured).
    # `UX-4491`: px 39,188 -> 15,000, ten rows a table: `macro_micro` 14,091.
    # `UX-4620`, `UX-4622`, `UX-4623`: px 15,000 -> 8,000, cards in the table and shut parts: `macro_micro` 7,224.
    # `UX-4650`..`UX-4663`: about 10% over the reading: `macro_micro` 4,802 px, 9,927 words, 561 controls, 4,769 nodes.
    (50, 5_300, 10_900, 620, 5_250),
    # `UX-1050`: px 36,500 -> 43,500, words 9,600 -> 13,200, nodes
    # 6,000 -> 7,500 on the 4,100 class: `xl_both` (Plane 2 and a store)
    # reads 42,982 px, 12,872 words, 7,209 nodes; Plane 2's cost is flat
    # (12,633 words at 74 elements). Controls and landed do not move
    # (UX-1053). 518/328/291 of headroom.
    # Round 158: px 43,500 -> 44,629, D1's unrolls on xl_both (+1,129 px measured, Ruslan 19:04).
    # Controls 900 -> 1,020: 1,006 measured +10, rounded up; one Markdown box, then raise (Ruslan 19:26).
    # UX-1200b, Ruslan 05:49: px 44,629 -> 46,822, controls 1,020 -> 1,192 - xl_both's measured
    # +2,193 px, +172 controls; nodes stay 7,500 (the merged round reads 7,284).
    # `UX-1267` (owner-call default): words 13,200 -> 13,600, nodes 7,500 -> 7,800 - ranked cards' map-row fold, xl_both 13,081 -> 13,540 words, 7,279 -> 7,799 nodes (with UX-1270).
    # Round 165's merge (owner-call default): words 13,600 -> 14,100, nodes 7,800 -> 8,070 - xl_both 14,099 words, 8,066
    # nodes; each track alone under (UX-1267/1270 13,540/7,799, UX-1272/1274/1276 13,367/7,486). With UX-1271's step
    # copy controls: nodes 8,070 -> 8,080, controls 1,192 -> 1,195 (xl_both 8,079, 1,195). The walk's sweep
    # knee and configured-builders dots: nodes 8,080 -> 8,085 (xl_both 8,082).
    # Round 175 (owner card, ~2% over the reading): nodes 8,085 -> 8,450; review rework, same rule: words 14,100 -> 14,550, controls 1,195 -> 1,220 (xl_both 14,265, 1,197).
    # `UX-2841` (owner-call default, ~1% over the reading): words 14,550 -> 14,850 - the slot-saving card and its provenance claim on a capacity-bound run (xl_both 14,692).
    # Round 268 (owner-call default, ~1% over the reading): words 14,850 -> 15,050 - the disagreement link, the cores' share and
    # the chain's second fold (xl_both 14,899); controls 1,220 -> 1,235, that link and the chain's folds (1,222).
    # `UX-4482`, `UX-4484`: nodes 8,450 -> 8,750. `xl_both` reads 8,592: the picture, its table and a row round each finding.
    # `UX-4491`: px 46,822 -> 18,000 for the same: `xl_both` 16,872.
    # `UX-4495`: px 18,000 -> 10,000, a row a block: `xl_both` 8,882. Words 15,050 -> 15,200 (~1% over the reading): the rows' answers, 15,052.
    # `UX-4620`..`UX-4623`: words 15,200 -> 15,500 (~1% over the reading): what stands out of a row and the shut chapters' answers, `xl_both` 15,353.
    # `UX-4650`..`UX-4663`: about 10% over the reading: `xl_both` 4,511 px, 10,153 words, 588 controls, 4,981 nodes.
    (4_100, 5_000, 11_000, 650, 5_500),
)


#: `UX-371`: repetition, as a share of the page's block characters.
#:
#: Counted over what a reader sees as a unit - every `p`, `li`,
#: `summary`, `td`, `h3`, `h4` longer than `BLOCK_FLOOR_CHARS` - with
#: every chapter and every `details` open. **Sentence-level counting
#: says zero**: the first pass of this measurement split
#: `main.textContent` on full stops and found no duplicates at all,
#: because the repeated blocks sit inside different surrounding text
#: and the splitter never produced identical strings. Any guard here
#: has to count what a reader sees as a unit, not what a regex finds
#: between full stops.
#:
#: Measured round 59, either side of this item's own reduction - one
#: instrument, both readings, because round 58's 21.6% figure came from
#: a different block population and could not be compared with either:
#:
#: ```text
#:                      blocks  distinct  repeated chars  of total  share
#: golden      before       81        61           1,876    11,048  17.0%
#:             after        77        61           1,434     9,730  14.7%
#: macro_micro before      180       138           4,769    26,919  17.7%
#:             after       176       138           4,401    25,681  17.1%
#: ```
#:
#: **Distinct is unchanged on both**, which is the half that says a
#: copy was removed rather than a claim.
#:
#: Repetition is paid for out of the same budget as volume, which is
#: why it is asserted in this file rather than beside a prose guard:
#: a fifth of the page said twice is a fifth of the page.
REPEATED_SHARE_MAX = 0.21

#: Below this a repeated string is a **label** - a column header, a
#: unit, a control name - and it repeats because it labels repeated
#: things, which is what a table is. Above it, it is a sentence.
BLOCK_FLOOR_CHARS = 40

#: The distinct blocks each fixture publishes, so the share above
#: cannot be met by deleting claims. Losing a claim is not
#: deduplicating it, and the cheapest way to drive a repetition ratio
#: down is to say less.
DISTINCT_BLOCKS = {"golden": 61, "macro_micro": 138}


def budget_for(elements):
    """The row `elements` is measured against.

    Deliberately not clamped: a run past the last class has no decided
    budget, and inheriting the largest one silently would be the same
    failure this item is about one size up.
    """
    for row in BUDGETS:
        if elements <= row[0]:
            return row
    raise AssertionError(
        f"{elements:,} elements is past every size class in BUDGETS; "
        f"decide a bound for that size rather than inheriting one"
    )


_LOOK = (
    r"""
(() => {
  // `UX-399`: measure the page with the layout optimisation forced off.
  //
  // `content-visibility: auto` gives an open chapter's offscreen
  // sections a placeholder size until they have been rendered once, so
  // `scrollHeight` becomes an estimate that converges as the reader
  // scrolls. The volume budget is a question about **content** - how
  // much there is to read - not about how much of it the compositor
  // has painted, so it is asked of the fully laid-out document.
  //
  // Turning it off here would hide its removal, so the other half of
  // this pair lives in `test_the_browser_is_the_library.py`: the
  // shipped stylesheet really does carry the optimisation.
  """
    + pages.FULL_LAYOUT_JS
    + r"""
  const state = () => {
    const main = document.querySelector("main") || document.body;
    return {
      height: document.documentElement.scrollHeight,
      // Words and controls are a fact about the **document**, not
      // about the fold: the chapters hide their sections with CSS, so
      // `textContent` reads them either way. That is why the volume
      // budget is one number rather than a landed and an opened one -
      // the volume is there from the first byte, and folding moved
      // only how far a reader scrolls past it.
      words: (main.textContent || "").trim().split(/\s+/)
        .filter(Boolean).length,
      controls: document.querySelectorAll("button, input, select, a").length,
      // `UX-366`: the one measure that sees a table. Elements rather
      // than nodes, because a text node per cell would make this a
      // second word count.
      nodes: document.querySelectorAll("*").length,
      // `UX-371`: what a reader sees as a unit, and how much of it is
      // said more than once.
      blocks: [...main.querySelectorAll("p, li, summary, td, h3, h4")]
        .map((n) => (n.textContent || "").replace(/\s+/g, " ").trim())
        .filter((t) => t.length > 40),
      // `UX-4660`: a population is a line of the list of every figure, and drawn there.
      sections: main.querySelectorAll("section[data-section], #figures .tables > li").length,
      shown: [...main.querySelectorAll("section[data-section]")]
        .filter((s) => s.getBoundingClientRect().height > 0).length,
    };
  };
  const landed = state();
  for (const box of document.querySelectorAll("section.chapter")) {
    box.setAttribute("data-open", "true");
    // `UX-1015`: the fold is `hidden="until-found"` on the chapter's
    // own sections now, not only `data-open` on the box - `setOpen`
    // clears both together, and this measurement drove the box
    // attribute directly rather than importing it.
    for (const section of box.querySelectorAll(":scope > section[data-section]")) {
      section.removeAttribute("hidden");
    }
  }
  // `UX-371` counts repetition over everything a reader can reach, so
  // the folds come open too - after the height measurements above,
  // which are about what "Expand all" gives.
  const opened = state();
  for (const fold of document.querySelectorAll("details")) fold.open = true;
  return { landed, opened, everything: state() };
})()
"""
)


@pytest.fixture(scope="module")
def browser():
    with Browser(chrome) as opened:
        yield opened


#: `UX-367`: the population, which is no longer only the fixtures.
#: The seeded 1,202-element run is generated rather than committed
#: (`pages.scale_run`), so it costs a subprocess and not a megabyte in
#: the tree, and it is the only member that exercises the large class.
#: `UX-526` added the fourth: `scale` is the large class's bottom and
#: `xl` its top, and a class measured only at its bottom was the same
#: defect `UX-367` closed one size down.
#: `UX-1050`: `xl_both` is `xl`'s shape with a store and Plane 2's report
#: beside it (`pages.two_plane_run`), the mode the tool recommends; the
#: top of the class only (§3f), `scale_both` cost +167 s with it.
LABELS = sorted(pages.FIXTURES) + ["scale", "xl", "xl_both"]

#: The generated members, and what builds each.
_GENERATED = {
    "scale": pages.scale_run,
    "xl": pages.xl_run,
    "xl_both": functools.partial(pages.two_plane_run, shape=("--layers", "20", "--width", "200"), name="xl_both"),
}


def _report_in(page):
    """The analysis inlined in an exported page, packed or not."""
    text = pathlib.Path(page).read_text(encoding="utf-8")
    packed = re.search(r'id="bga-report-gz">([^<]*)</script>', text)
    if packed:
        return json.loads(gzip.decompress(base64.b64decode(packed.group(1))))
    body = re.search(r'id="bga-report">(.*?)</script>', text, re.S).group(1)
    return json.loads(body.replace("<\\/", "</"))


@pytest.fixture(scope="module")
def built():
    """`{label: (run, page)}`, each run built and analysed once.

    `UX-1050`: under a root whose path length does not depend on where
    pytest keeps its tree - the page prints the run's path, and a longer
    one wraps the landed page taller.
    """
    root = pathlib.Path(f"/tmp/bga-volume-{os.getpid():010d}")
    shutil.rmtree(root, ignore_errors=True)
    made = {}
    try:
        for label, fixture in pages.FIXTURES.items():
            into = root / label
            made[label] = (pages.snapshot_copy(fixture, into), pages.export_page(fixture, into, f"{label}.html"))
        for label, build in _GENERATED.items():
            into = root / label
            run = build(into)
            page = into / f"{label}.html"
            if run_store.project_root(str(run)):
                # A store's history is read in place; a copy drops it.
                pages.in_place_uri(run, into, page.name)
            else:
                pages.export_page(run, into, page.name)
            made[label] = (run, page)
        yield made
    finally:
        # Removed on a setup failure too, not only after the module.
        shutil.rmtree(root, ignore_errors=True)


@pytest.fixture(scope="module")
def booted(built):
    return {label: page.as_uri() for label, (_run, page) in built.items()}


@pytest.fixture(scope="module")
def sizes(built):
    """`{label: element count}`, read from the payload each page was
    exported from - so the class a page is measured against is a fact
    about the run rather than a constant beside the label."""
    return {label: len(_report_in(page)["elements"]["element_durations"]) for label, (_run, page) in built.items()}


@pytest.fixture(scope="module")
def looked(browser, booted):
    """`_LOOK`, once per page rather than once per clause.

    `UX-526`: four clauses over four pages is sixteen visits, and the
    4,002-element page is the expensive one. `_LOOK` returns the landed
    and the opened state from a single visit, so a second visit can only
    repeat it.
    """
    return {label: browser.measure(booted[label], _LOOK, 1440, 900) for label in LABELS}


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", LABELS)
class TestBothBudgetsAreBound:
    """One class, on purpose. `UX-347`'s distance budget lives in
    `test_the_chain_folds_and_clicks_are_counted.py` and is met; this
    holds it *beside* the volume it was paid for with, so a change that
    folds more to grow more reddens rather than passing two guards."""

    def test_the_landed_page_is_short(self, looked, label):
        landed = looked[label]["landed"]
        assert landed["height"] <= LANDED_HEIGHT_PX, (
            f"{label}: the page a reader lands on is {landed['height']} px, over the {LANDED_HEIGHT_PX} px budget"
        )

    def test_the_whole_page_is_bounded_too(self, looked, sizes, label):
        """The sibling `UX-347` did not have. A fold is not a licence:
        answering the distance budget says nothing about this one.

        `UX-367`: against the bounds for **this run's size class**. One
        pair of numbers for every run was the defect - it made the two
        11-element fixtures the only page anyone had decided about.
        """
        opened = looked[label]["opened"]
        klass, height, words, controls, nodes = budget_for(sizes[label])
        assert opened["nodes"] <= nodes, (
            f"{label}: {opened['nodes']} DOM elements, over the {nodes} "
            f"budget for runs up to {klass} elements - the measure that "
            f"sees a table growing, which height and words do not"
        )
        assert opened["height"] <= height, (
            f"{label}: the whole document is {opened['height']} px, over "
            f"the {height} px budget for runs up to {klass} elements - "
            f"folding it further is not an answer to this clause"
        )
        assert opened["words"] <= words, (
            f"{label}: {opened['words']} words, over the {words} budget for runs up to {klass} elements"
        )
        assert opened["controls"] <= controls, (
            f"{label}: {opened['controls']} controls, over the {controls} budget for runs up to {klass} elements"
        )

    def test_the_page_still_folds(self, looked, label):
        """Without this, the landed clause is satisfied by a page that
        renders nothing, and the pair stops being a trade at all."""
        out = looked[label]
        landed, opened = out["landed"], out["opened"]
        assert landed["shown"] < opened["shown"], (landed, opened)
        assert landed["height"] < opened["height"], (landed, opened)
        assert opened["sections"] >= 40, opened

    def test_the_budgets_are_not_slack(self, looked, sizes, label):
        """A bound nothing can reach is not a bound. The largest run in
        a class has to be within a factor of two of every budget, or the
        number was chosen to be safe rather than to be a limit.

        `UX-367` made this the clause with teeth: `UX-366` is about to
        cut `wall_clock_share_us` down, and when it does, the large
        class's bounds stop being met from below and have to be
        restated. That is the guard doing its job, not breaking.
        """
        largest = {}
        for other in LABELS:
            klass = budget_for(sizes[other])[0]
            if sizes[other] >= sizes.get(largest.get(klass), -1):
                largest[klass] = other
        klass, height, words, controls, nodes = budget_for(sizes[label])
        if largest[klass] != label:
            pytest.skip(f"{largest[klass]} is the largest run in this class")
        out = looked[label]
        opened = out["opened"]
        for measured, bound, name in (
            (out["landed"]["height"], LANDED_HEIGHT_PX, "landed height"),
            (opened["height"], height, "opened height"),
            (opened["words"], words, "words"),
            (opened["controls"], controls, "controls"),
            (opened["nodes"], nodes, "DOM elements"),
        ):
            assert measured * 2 > bound, (
                f"the {name} budget for runs up to {klass} elements is "
                f"{bound} and {label} measures {measured}; a bound with "
                f"that much slack is a number nobody will ever meet"
            )


#: The rail's own emptiness check (UX-1023): a child of `nav.toc` that
#: takes vertical space must show text or a control - `offsetParent`
#: rather than `querySelector` alone, so a hidden button inside an
#: empty band does not count as one.
_RAIL_CHILDREN_ARE_NEVER_EMPTY = r"""
(() => {
  const rail = document.querySelector("nav.toc");
  const bad = [];
  for (const child of rail.children) {
    const rect = child.getBoundingClientRect();
    if (rect.height === 0) continue;
    const text = (child.innerText || "").trim();
    const control = [...child.querySelectorAll("button, a, input, select")]
      .some((c) => c.offsetParent !== null);
    if (!text && !control) {
      bad.push({tag: child.tagName, id: child.id, height: rect.height});
    }
  }
  return bad;
})()
"""


@needs_browser
@pytest.mark.medium
class TestTheCompactSizeClassIsBoundToo:
    """UX-1023 (styleguide §6e.10): the volume budget was measured at
    1440x900 only. The compact class (< 60rem) gets its own landed
    bound and its own emptiness check - `#actions-group` used to draw
    an 11px border/padding band under "Sections" with nothing behind
    it, on an export with no live handoff."""

    @pytest.mark.parametrize("label", sorted(pages.FIXTURES))
    def test_the_landed_page_is_short_at_compact(self, browser, booted, label):
        out = browser.measure(booted[label], _LOOK, 390, 844)
        bound = COMPACT_LANDED_HEIGHT_PX[label]
        assert out["landed"]["height"] <= bound, (
            f"{label} at 390x844: the page a reader lands on is "
            f"{out['landed']['height']} px, over the {bound} px budget"
        )

    @pytest.mark.parametrize("label", sorted(pages.FIXTURES))
    def test_no_rail_child_is_empty_chrome(self, browser, booted, label):
        bad = browser.measure(booted[label], _RAIL_CHILDREN_ARE_NEVER_EMPTY, 390, 844)
        assert bad == [], f"{label} at 390x844: {bad} in nav.toc renders neither text nor a control"


@pytest.fixture(scope="module")
def two_plane(built):
    """`{label: whether its run has Plane 2's report beside it}`, read
    off the tree `sibling_plane2` reads (`UX-1050`)."""
    return {label: run_store.sibling_plane2(str(run)) is not None for label, (run, _page) in built.items()}


class TestEverySizeClassIsActuallyMeasured:
    """`UX-367`'s own defect, as a clause.

    The item exists because the population was two 11-element fixtures
    while the bounds claimed to govern every page. Splitting the bounds
    by size does not fix that on its own: a class with no run in the
    population is a pair of numbers nothing can redden, which is the
    same hole one level up.

    Found by the mutation sweep rather than by writing it: deleting
    `"scale"` from `LABELS` left the whole file green.
    """

    def test_every_class_has_a_run_behind_it(self, sizes):
        covered = {budget_for(sizes[label])[0] for label in LABELS}
        missing = [row[0] for row in BUDGETS if row[0] not in covered]
        assert not missing, (
            f"no run in the population falls in the class(es) bounded at "
            f"{missing} elements - those bounds govern nothing. The "
            f"population is {sizes}"
        )

    def test_every_class_is_measured_with_both_planes(self, sizes, two_plane):
        """`UX-1050` (§3f): a class met only by Plane 1 alone was never
        measured in the mode the tool recommends."""
        covered = {budget_for(sizes[label])[0] for label in LABELS if two_plane[label]}
        missing = [row[0] for row in BUDGETS if row[0] not in covered]
        assert not missing, (
            f"no two-plane run falls in the class(es) bounded at {missing} "
            f"elements; Plane 2 beside each run: {two_plane}"
        )

    def test_a_run_past_every_class_is_refused_and_not_clamped(self):
        """The other half of the population claim, and the second one
        the sweep found unheld: `budget_for` clamping to the last row
        instead of refusing passed every clause, because no run in the
        population is big enough to reach the branch.

        Inheriting the largest class silently is this item's defect at
        the next size up - a bound stated for 4,000 elements quietly
        governing 40,000 is exactly "nobody decided".
        """
        largest = BUDGETS[-1][0]
        assert budget_for(largest) == BUDGETS[-1]
        with pytest.raises(AssertionError, match="past every size class"):
            budget_for(largest + 1)

    def test_the_largest_class_is_reached_by_a_real_run(self, sizes):
        """Narrower and harder to satisfy by accident: the *last* class
        is the one the item was filed about, and a run has to be in it
        rather than merely near it."""
        largest = BUDGETS[-1][0]
        biggest = max(sizes.values())
        assert budget_for(biggest)[0] == largest, (
            f"the biggest run measured has {biggest:,} elements and falls "
            f"in the class bounded at {budget_for(biggest)[0]:,} - nothing "
            f"reaches the {largest:,} class these bounds were written for"
        )
        assert biggest > 100, (
            f"{biggest:,} elements is not a scale probe; the item this "
            f"clause belongs to is about measuring where the page is used"
        )


@needs_browser
@pytest.mark.medium
@pytest.mark.parametrize("label", sorted(pages.FIXTURES))
class TestRepetitionIsSpentFromTheSameBudget:
    """`UX-371`: a sentence that appears nine times is not a sentence,
    it is a footnote - and the page pays for every copy out of the
    volume budget above.

    Round 58 measured 4,742 repeated block characters on `macro_micro`
    and three of the worst offenders sat on the **first screen at
    once**: the decision chapter drew three top actions and each
    carried the same ranking rule under it. This item states the rule
    once below the list it ranked - the reader came for the actions -
    and leaves the per-row folds to say what differs.
    """

    @staticmethod
    def _counted(browser, booted, label):
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        blocks = out["everything"]["blocks"]
        counts = collections.Counter(blocks)
        total = sum(len(text) for text in blocks)
        repeated = sum(len(text) * (n - 1) for text, n in counts.items() if n > 1)
        return counts, total, repeated

    def test_repetition_is_under_the_budget(self, browser, booted, label):
        counts, total, repeated = self._counted(browser, booted, label)
        share = repeated / total if total else 0
        worst = counts.most_common(3)
        assert share <= REPEATED_SHARE_MAX, (
            f"{label}: {repeated} of {total} block characters are said "
            f"more than once ({share:.1%}), over the "
            f"{REPEATED_SHARE_MAX:.0%} budget. Worst: " + "; ".join(f"x{n} {text[:50]!r}" for text, n in worst)
        )

    def test_nothing_was_deleted_to_meet_it(self, browser, booted, label):
        """The discriminating half. The cheapest way to drive a
        repetition ratio down is to say less, so the count of
        *distinct* blocks is held where it was measured."""
        counts, _total, _repeated = self._counted(browser, booted, label)
        floor = DISTINCT_BLOCKS[label]
        assert len(counts) >= floor, (
            f"{label} publishes {len(counts)} distinct blocks, under the "
            f"{floor} measured when this budget was set - a claim was "
            f"lost rather than a copy"
        )

    def test_the_count_is_of_blocks_and_not_sentences(self, browser, booted, label):
        """The instrument, asserted. Splitting the page into sentences
        found **zero** duplicates when this was filed, because the
        repeated blocks sit inside different surrounding text. A guard
        written the easy way would pass forever."""
        out = browser.measure(booted[label], _LOOK, 1440, 900)
        blocks = out["everything"]["blocks"]
        assert blocks, f"{label}: the block walk found nothing"
        assert all(len(text) > BLOCK_FLOOR_CHARS for text in blocks), "a block under the label floor reached the count"
        # `UX-4495`: a block says its answer once, and `golden` repeats nothing now; the others still hold the instrument.
        assert len(set(blocks)) < len(blocks) or label == "golden", (
            f"{label} has no repeated block at all - either the page "
            f"changed profoundly or this walk has stopped finding them"
        )


@needs_browser
@pytest.mark.medium
class TestTheBudgetIsWrittenWhereItIsRead:
    """§3e states the rule and this file holds it. The two have to agree
    on the numbers, or the guide is describing a different page - which
    is what `UX-352` was filed for one document over."""

    def test_the_style_guide_states_every_budget(self):
        """`UX-367`: **every** number, over every size class. The old
        clause read four constants, so splitting the bounds by size
        would have left half of them stated nowhere while it passed."""
        text = (REPO / "docs/design/styleguide.md").read_text(encoding="utf-8")
        section = text.split("## 3e.", 1)[1].split("\n## ", 1)[0]
        numbers = [LANDED_HEIGHT_PX, *COMPACT_LANDED_HEIGHT_PX.values()]
        for row in BUDGETS:
            numbers.extend(row)
        for number in numbers:
            assert f"{number:,}" in section, f"§3e does not state the {number:,} bound this file asserts"

    def test_the_summary_rows_match_the_budgets_structurally(self):
        """`UX-840`: the membership clause above is satisfied by a
        number appearing *anywhere* in §3e, including inside a delta
        sentence like `UX-830`'s own "36,900 -> 38,200" - so a summary
        row that never caught up to the last delta was invisible to it.
        This parses each `budget, to N elts` row's five numbers -
        landed, opened, words, controls, nodes - and checks them against
        this file's own tuple for that class, not against prose beside
        it.

        The landed column is not part of `BUDGETS`: one bound,
        `LANDED_HEIGHT_PX`, is asserted for every class
        (`TestBothBudgetsAreBound.test_the_landed_page_is_short`), so a
        row's landed cell is checked against that constant rather than
        against a per-class figure.
        """
        text = (REPO / "docs/design/styleguide.md").read_text(encoding="utf-8")
        section = text.split("## 3e.", 1)[1].split("\n## ", 1)[0]
        row_re = re.compile(
            r"budget, to ([\d,]+) elts\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)"
            r"\s+([\d,]+)\s+([\d,]+)"
        )
        found = {}
        for match in row_re.finditer(section):
            klass = int(match.group(1).replace(",", ""))
            landed, opened, words, controls, nodes = (int(group.replace(",", "")) for group in match.groups()[1:])
            found[klass] = (landed, opened, words, controls, nodes)
        for row in BUDGETS:
            klass, opened, words, controls, nodes = row
            assert klass in found, f"§3e states no 'budget, to {klass:,} elts' summary row for a class this file bounds"
            landed, *rest = found[klass]
            assert tuple(rest) == (opened, words, controls, nodes), (
                f"§3e's 'to {klass:,} elts' row reads {found[klass][1:]}, not this file's {row[1:]}"
            )
            assert landed == LANDED_HEIGHT_PX, (
                f"§3e's 'to {klass:,} elts' row states a landed height "
                f"of {landed:,} px; every class shares the one landed "
                f"bound, {LANDED_HEIGHT_PX:,}"
            )

    def test_the_size_classes_are_stated_too(self):
        """A budget per class is only readable if the guide says which
        class a run falls in - the number the class is named by is as
        load-bearing as the bounds inside it."""
        text = (REPO / "docs/design/styleguide.md").read_text(encoding="utf-8")
        section = text.split("## 3e.", 1)[1].split("\n## ", 1)[0]
        assert len(BUDGETS) > 1, "one class is not a per-size budget"
        for row in BUDGETS:
            assert f"{row[0]:,}" in section, f"§3e does not name the size class for runs up to {row[0]:,} elements"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
