# BADR v2 evaluation set

Rebuild with `python3 build_dataset.py` (standard library only).

## Files
- `badr_v2.jsonl`: every item, with a structured multi-part answer key.
- `nctb_en.json`: English translations of the NCTB items. This is the file to edit; the outputs are rebuilt from it.
- `review_sheet.csv`: one row per NCTB item for both authors to check (opens in Excel or LibreOffice).
- `raw_mgsm/`: MGSM test split from Hugging Face (`juletxara/mgsm`), Bengali and English, 250 items each. `mgsm_parallel.jsonl` pairs them by row; all 250 answers match across the two languages.

## Item fields
`id`, `source` (nctb | mgsm), `question.bn`, `question.en`, `answer_parts[]` (`name`, `value`, `unit`, `type`, `rel_tol`), `n_parts`, `template`, `flags`, `status`.

## Status of the 150 NCTB items
| status | count | meaning |
|---|---|---|
| keep | 73 | clean; the main set |
| reserve | 65 | clean, but over the cap of 3 items per problem template; use only if you need more |
| review | 10 | needs a decision (see flags) |
| exclude | 2 | #1 refers to a data table that is missing; #106 repeats #30 with the same numbers |

Review flags:
- `asks_for_graph` (#5)
- `ambiguous_wording` (#12: two possible answers)
- `assumes_bank_inside_plot` (#3)
- `symbolic` (#18, #145)
- `verdict_answer` (#141)
- `inverse_of_*`: the same numbers asked in reverse; keep one of each pair: #19/#65, #36/#94

Every key was recomputed and the arithmetic matches the old key. The old "অংশ N" extraction text is gone.

## Still to do
1. Both authors fill in `reviewer1_ok`, `reviewer2_ok` and `steps` (number of solution steps) in `review_sheet.csv`.
2. Check the draft English translations in `nctb_en.json`. All 73 kept items have one, and each is marked `machine_draft`. Correct the text there, set `status` to `checked`, add your initials to `checked_by`, then rebuild. Only `checked` items should be used in the English runs.
3. Check the BanglaMATH license, then sample about 200 items spread evenly across grades and topics.
4. Note in the paper: MGSM's Bengali text uses Western digits and US dollars. NCTB items use Bangla digits and taka.
