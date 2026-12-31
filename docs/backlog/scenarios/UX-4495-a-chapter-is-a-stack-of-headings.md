# UX-4495: a chapter is a stack of headings

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-4494 | **Found by:** the third review of the new two-plane page, 2026-12-30, chosen by the owner | **Serves:** R1, R3, R5 | **Topic:** viewer | **Area:** bga/viewer | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_chapter_is_questions_and_answers.py`
**Raises:** `tools/bga_view.py` - the budget's comment gains the line that says why it moved.

## Motivation

A chapter is a stack of small blocks, each with a head, a sentence and a fold, or a list of figures and no sentence. With every chapter open the page is 17,327 px, and 26,701 on a phone.

## Decomposition

surfaces: `SECTION_ANSWERS` in `bga/viewer/sections.js`, `foldAnswers` in `bga/viewer/chapters.js`, `bga/viewer/views.js`, `bga/viewer/questions.js`, `bga/viewer/style.css`, styleguide §3p
inputs: a block with an answer, with none, with nothing to report; a tie for the largest; a field that is absent; a link, focus, paper, Back; 390 px
track: mechanical

## Required Fix

In `bga/viewer/chapters.js` a block with an answer becomes one row: its question, what this run says, and its figures under it. `bga/viewer/sections.js` gives each block that opened on figures alone a sentence read off its published fields.

## Out of Scope

What a figure means, and the drawings that carry a chapter.

## Acceptance Test

`tests/unit/test_a_chapter_is_questions_and_answers.py`: every block with an answer is one shut row that shows it, a link opens it, and each sentence holds its field. Mutation: a tie said as one longest.

## Outcome (round 368, 2026-12-30) — 🟢 Done

The same build, every chapter open:

```text
px                       before    after
1440                     17,327    8,908
390                      26,701   13,935
paper, whole document   102,124   99,713
```

Blocks that opened on figures alone say a sentence read off their fields; four first versions said more than their field
held and were rewritten (a tie, a share of shared time, a sign, a missing date). The outside review met two more: the deferrable work counts
medium-risk leaves the recommendation leaves out, and `best_case_speedup` is of a critical path made free. That field's own description said
unlimited capacity alone, and was corrected in the schema and the contracts guide.

| mutation | reddened |
|---|---|
| blocks left as stacks | `test_a_block_with_an_answer_is_one_shut_row_that_says_it` |
| a shut chapter keeps the lines, or the margin, of its rows | the same |
| the row's own grid kept on paper | `test_paper_gives_the_question_the_whole_line` |
| a tie said as one longest | `test_a_tie_is_not_said_as_the_one_longest` |
| a duration said as shorter when it is longer | `test_a_field_that_is_absent_is_not_said` |
| the deferrable work said as the recommended leaves'; the ratio said as unlimited capacity's alone | `test_a_sentence_says_what_its_figure_counts` |
| the question given two thirds of its row at 390 | `test_a_heading_is_its_question_alone.py` |

457 test files that read the page ran on it. 20 held the page as it was; four of their reds were faults of the new one, fixed here:
tables under an indented row passed a phone's edge, the note under the fixes passed 72 characters, the names that join the critical path had
lost their bound, and a margin and two spacings were off the scale.

Limits: the page's own half of an export 187,000 to 193,000 bytes, 192,376 read. The 4,100-element class's words 15,050 to 15,200 (15,052)
and its opened height 18,000 down to 10,000 (8,882).

**Deviation from the Required Fix:** a block whose drawing carries its chapter stays open (`DRAWN`).
