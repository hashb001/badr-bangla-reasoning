# Running the BADR v2 experiment

Models: **Claude Haiku 5.5** (closed, paid, ~$5 minimum credit) and **Groq `openai/gpt-oss-120b`** (open, free tier).

## Setup (once)
```bash
pip install anthropic groq
export ANTHROPIC_API_KEY=your_claude_key
export GROQ_API_KEY=your_groq_key
```

## 0. Rebuild the questions after any edit to keys or translations
```bash
python3 dataset_v2/build_dataset.py
```

## 1. Pilot (4 questions per source, ~176 calls per model)
```bash
python3 badr_run.py --model claude-haiku-5-5 --effort low --limit 4 --allow-draft-en --save-reasoning
python3 badr_run.py --model openai/gpt-oss-120b --effort low --limit 4 --allow-draft-en --save-reasoning
python3 badr_grade.py results/*.jsonl
```
Use `--out results/pilot_<model>.jsonl` on both pilot commands if you want to keep the pilot separate from the main run.

## 2. Main run (smaller set: 73 NCTB + 100 MGSM, Bangla and English)
Run NCTB first, then MGSM. Both steps write to the same results file per model.
Keep every option identical each time you resume.

Claude (finishes in about a day):
```bash
python3 badr_run.py --model claude-haiku-5-5 --effort low --sources nctb --save-reasoning
python3 badr_run.py --model claude-haiku-5-5 --effort low --mgsm-n 100 --save-reasoning
```

Groq free tier (stops at the daily limit; rerun the same command the next day):
```bash
python3 badr_run.py --model openai/gpt-oss-120b --effort low --sources nctb --save-reasoning
python3 badr_run.py --model openai/gpt-oss-120b --effort low --mgsm-n 100 --save-reasoning
```

Leave out `--allow-draft-en` in the main run: only checked English translations are used.

## 3. Grade
```bash
python3 badr_grade.py results/*.jsonl
```

## Notes
- Claude does not accept `--temperature`; repeat runs (`--samples 3`) still vary naturally.
- Claude returns only a summary of its thinking (`reasoning_kind = summary`); Groq returns the full text.
- If Claude's response has no separate thinking count, the runner estimates visible tokens with Claude's
  token-counting endpoint (`reasoning_tokens_source = estimated` in `graded.csv`). Check this in the pilot.
- A Gemini option still exists (`--model gemini-3.6-flash`) if you need it later.
