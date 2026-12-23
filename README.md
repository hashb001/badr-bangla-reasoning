# BADR v2: the real cost of token-efficient reasoning in Bangla

Directed Research (498R), Department of Electrical and Computer Engineering, North South University.

## What this studies
Prompt-based token-saving methods (Chain of Draft, TALE-EP token budgets, early-stop instructions)
report their savings from visible output, on English, on models that reason out loud. Current
reasoning models also think in hidden tokens that are billed but not shown, and Bangla needs several
times more tokens than English for the same content. This project:

1. measures **total billed tokens** (prompt + hidden thinking + visible answer, plus any budget-estimation call);
2. tests every on/off combination of **Budget (B), Draft notes (D) and Stop-when-confident (S)**;
   B+D+S is BADR;
3. runs the same questions in **Bangla and English**;
4. tests a Bangla-specific fix: **reason in English, answer in Bangla** (`cot+X`, `B+D+S+X`).

## Repository layout
| Path | What it does |
|---|---|
| `dataset_v2/build_dataset.py` | Builds the question set; holds the hand-checked, multi-part NCTB answer keys |
| `dataset_v2/nctb_questions.json` | The 150 NCTB class-8 questions with their original answer text |
| `dataset_v2/nctb_en.json` | English translations of the NCTB questions (`machine_draft` until checked) |
| `dataset_v2/raw_mgsm/` | MGSM test split, Bengali and English (250 items each) |
| `dataset_v2/badr_v2.jsonl` | Built question file read by the runner (do not edit) |
| `dataset_v2/review_sheet.csv` | Sheet for the authors to check every NCTB item |
| `badr_fewshot.py` | Three worked examples in each style (direct, CoT, draft), Bangla and English |
| `badr_run.py` | Runs every condition on Claude, Groq or Gemini; records hidden and visible tokens; resumes after stops |
| `badr_grade.py` | Scores final answers (all parts must match) and reports accuracy, token cost and answer language |
| `RUNNING.md` | The commands, in order |

Flow: `build_dataset.py` → `badr_v2.jsonl` → `badr_run.py` (+ `badr_fewshot.py`) → `results/*.jsonl` → `badr_grade.py`.

## Quick start
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...   # Claude
export GROQ_API_KEY=...        # Groq
python3 badr_run.py --limit 4 --allow-draft-en    # shows the plan; makes no API calls
```
Then follow [RUNNING.md](RUNNING.md). API keys are read from environment variables only; never put a key in a file in this repository.

## Data and licences
- **MGSM** (Shi et al., 2022), from Hugging Face `juletxara/mgsm`, licensed **CC BY-SA 4.0**.
- **NCTB questions**: problems based on the Bangladesh NCTB class-8 mathematics curriculum, collected and keyed by the authors.

## Status
Experiment code and dataset ready; pilot and main runs pending. Results (`results/`) are kept out of the
repository until they are final.
