
import argparse
import fcntl
import itertools
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

from badr_fewshot import EXAMPLES, format_examples

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset_v2" / "badr_v2.jsonl"
RESULTS = HERE / "results"
ORDER_SEED = 41
MGSM_SEED = 2026
MAX_COMPLETION_TOKENS = 8192   # high on purpose: truncation would look like "savings"
SHORT_WAIT_LIMIT = 120         # sleep through per-minute limits; stop on daily limits

# prompts
BASE = "Think step by step."
COMPONENTS = {
    "B": "Use less than {budget} tokens.",
    "D": "Write only brief essential draft notes, not full sentences.",
    "S": "Stop as soon as you are confident in the answer.",
}
DIRECT = "Answer directly, without showing your working."
LANGUAGE = {"bn": "Answer in Bangla.", "en": "Answer in English."}
# X = reason in English, answer in Bangla (Bangla questions only)
REASON_EN = "Do your reasoning in English. Write the final answer line in Bangla."
FORMAT = "End with one line that starts with 'Final answer:' and gives every requested quantity with its unit."
ESTIMATE = ("Analyze this question and estimate the minimum number of tokens needed to answer it "
            "correctly. Reply only in this exact format: [[number]]")
FALLBACK_BUDGET = 100

CELLS = ["cot"] + ["+".join(c) for r in (1, 2, 3) for c in itertools.combinations("BDS", r)]
CONDITIONS = ["direct"] + CELLS     # 9 answer conditions; "B+D+S" is BADR
X_CONDITIONS = ["cot+X", "B+D+S+X"]


def conditions_for(lang):
    return CONDITIONS + (X_CONDITIONS if lang == "bn" else [])


def build_prompt(condition, question, lang, budget=None, shots=0):
    if condition == "estimate":
        return f"{ESTIMATE}\n\n{question}"
    comps = condition.split("+")
    english_reasoning = "X" in comps
    if condition == "direct":
        parts, style = [DIRECT], "direct"
    else:
        parts = [BASE] + [COMPONENTS[c].format(budget=budget) for c in "BDS" if c in comps]
        style = "draft" if "D" in comps else "cot"
    header = " ".join(parts + [REASON_EN if english_reasoning else LANGUAGE[lang], FORMAT])
    if not shots:
        return f"{header}\n\n{question}"
    examples = format_examples(style, lang, english_reasoning, shots)
    return f"{header}\n\n{examples}\n\nQuestion: {question}"


def needs_budget(condition):
    return condition != "estimate" and "B" in condition.split("+")


def parse_budget(text):
    m = re.search(r"\[\[\s*([\d০-৯,]+)\s*\]\]", text or "")
    if not m:
        return None
    digits = m.group(1).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")).replace(",", "")
    return int(digits) if digits else None


#  data
def mgsm_sample(items, n):
    """Fixed random sample of MGSM. Nested: the first 100 are also in a sample of 150."""
    ids = sorted(i["id"] for i in items if i["source"] == "mgsm")
    random.Random(MGSM_SEED).shuffle(ids)
    keep = set(ids[:n])
    return [i for i in items if i["source"] != "mgsm" or i["id"] in keep]


def load_items(statuses, sources, limit, require_checked_en, mgsm_n=None, langs=("bn", "en")):
    items = []
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        it = json.loads(line)
        if it["status"] in statuses and it["source"] in sources:
            items.append(it)
    if mgsm_n is not None:
        items = mgsm_sample(items, mgsm_n)
    if limit:
        # take the first N of each source, so a pilot covers both
        by_src = {s: [i for i in items if i["source"] == s][:limit] for s in sources}
        items = [i for s in sources for i in by_src[s]]
    out = []
    for it in items:
        item_langs = ["bn"] if "bn" in langs else []
        en_ok = it["question"].get("en") and (
            it.get("en_status") in ("checked", "human_translated") or not require_checked_en)
        if en_ok and "en" in langs:
            item_langs.append("en")
        if item_langs:
            out.append((it, item_langs))
    return out


#   providers
def groq_generator(model, effort, temperature, max_tokens, save_reasoning=False):
    from groq import Groq, RateLimitError
    key = os.getenv("GROQ_API_KEY") or getpass("Groq API key (hidden): ").strip()
    if not key:
        raise SystemExit("A Groq API key is required (set GROQ_API_KEY).")
    client = Groq(api_key=key)
    extra = {}
    if effort != "default":
        extra["reasoning_effort"] = effort
    # GPT-OSS takes include_reasoning; Qwen-style models take reasoning_format.
    # Returning the reasoning text does not change what is generated or billed.
    if "gpt-oss" in model:
        extra["include_reasoning"] = save_reasoning
    elif effort != "none":
        extra["reasoning_format"] = "parsed" if save_reasoning else "hidden"

    def generate(prompt, seed):
        while True:
            start = time.monotonic()
            try:
                r = client.chat.completions.create(
                    model=model, messages=[{"role": "user", "content": prompt}],
                    temperature=temperature, seed=seed,
                    max_completion_tokens=max_tokens, **extra)
                break
            except RateLimitError as exc:
                wait = float(exc.response.headers.get("retry-after") or 0)
                if 0 < wait <= SHORT_WAIT_LIMIT:
                    print(f"  rate limited, waiting {wait:.0f}s", flush=True)
                    time.sleep(wait + 1)
                    continue
                hint = f" Retry after {wait:.0f} seconds." if wait else ""
                raise SystemExit("Groq rate limit reached." + hint + " Rerun the same command to resume.") from None
        c = r.choices[0]
        out = dict(version=r.model, answer=c.message.content, finish=c.finish_reason,
                   usage=r.usage.model_dump(mode="json") if r.usage else None,
                   system_fingerprint=r.system_fingerprint,
                   latency_s=round(time.monotonic() - start, 3))
        if save_reasoning:
            out["reasoning"] = getattr(c.message, "reasoning", None)
            out["reasoning_kind"] = "full"
        return out
    return generate


def gemini_retry_wait(message):
    """Seconds to wait after a Gemini 429, or None if it is a daily quota (stop and resume tomorrow)."""
    if "PerDay" in message:
        return None
    m = re.search(r"retryDelay\W+(\d+(?:\.\d+)?)s", message)
    return float(m.group(1)) if m else 30.0


def gemini_generator(model, effort, temperature, max_tokens, save_reasoning=False):
    from google import genai
    from google.genai import errors, types
    key = os.getenv("GEMINI_API_KEY") or getpass("Gemini API key (hidden): ").strip()
    if not key:
        raise SystemExit("A Gemini API key is required (set GEMINI_API_KEY).")
    client = genai.Client(api_key=key)
    # Gemini 3 models take thinking_level (e.g. low, high); 'default' leaves the model's own setting.
    # include_thoughts returns a summary of the thinking; Gemini does not return the full text.
    thinking_args = {} if effort == "default" else {"thinking_level": effort}
    if save_reasoning:
        thinking_args["include_thoughts"] = True
    thinking = types.ThinkingConfig(**thinking_args) if thinking_args else None
    config = types.GenerateContentConfig(temperature=temperature, max_output_tokens=max_tokens,
                                         thinking_config=thinking)

    def generate(prompt, seed):
        retries = 0
        while True:
            start = time.monotonic()
            try:
                r = client.models.generate_content(
                    model=model, contents=prompt, config=config.model_copy(update={"seed": seed}))
                break
            except errors.APIError as exc:
                retries += 1
                if exc.code == 429:
                    wait = gemini_retry_wait(str(exc))
                    if wait is not None and wait <= SHORT_WAIT_LIMIT and retries <= 10:
                        print(f"  rate limited, waiting {wait:.0f}s", flush=True)
                        time.sleep(wait + 1)
                        continue
                    raise SystemExit("Gemini daily limit reached. Rerun the same command tomorrow to resume.") from None
                if exc.code in (500, 503) and retries <= 5:
                    print(f"  Gemini server error {exc.code}, retrying", flush=True)
                    time.sleep(10 * retries)
                    continue
                raise
        u = r.usage_metadata
        thoughts = (u.thoughts_token_count or 0) if u else 0
        visible = (u.candidates_token_count or 0) if u else 0   # excludes thinking
        cand = r.candidates[0] if r.candidates else None
        reason = getattr(getattr(cand, "finish_reason", None), "name", None) or "unknown"
        finish = {"STOP": "stop", "MAX_TOKENS": "length"}.get(reason, reason.lower())
        parts = (cand.content.parts or []) if cand and cand.content else []
        answer = "".join(p.text for p in parts if p.text and not p.thought)
        out = dict(version=r.model_version, answer=answer, finish=finish, system_fingerprint=None,
                   usage={"prompt_tokens": (u.prompt_token_count or 0) if u else 0,
                          "completion_tokens": visible + thoughts,
                          "completion_tokens_details": {"reasoning_tokens": thoughts},
                          "raw": u.model_dump(mode="json") if u else None},
                   latency_s=round(time.monotonic() - start, 3))
        if save_reasoning:
            out["reasoning"] = "\n".join(p.text for p in parts if p.text and p.thought) or None
            out["reasoning_kind"] = "summary"
        return out
    return generate


def claude_generator(model, effort, max_tokens, save_reasoning=False):
    """Claude (e.g. claude-haiku-5-5). Thinking is adaptive and always on; 'effort' sets how much.
    Claude rejects sampling settings (temperature) and has no seed, so neither is sent."""
    import anthropic
    if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
        os.environ["ANTHROPIC_API_KEY"] = getpass("Anthropic API key (hidden): ").strip()
    client = anthropic.Anthropic(max_retries=4)
    thinking = {"type": "adaptive", "display": "summarized" if save_reasoning else "omitted"}
    extra = {} if effort == "default" else {"output_config": {"effort": effort}}
    overhead = {}

    def count_visible(text):
        # Backup when the response has no separate thinking count: tokens in the visible
        # text, minus the fixed overhead the counting endpoint adds to any message.
        if not text:
            return 0
        if "base" not in overhead:
            overhead["base"] = client.messages.count_tokens(
                model=model, messages=[{"role": "user", "content": "x"}]).input_tokens - 1
        n = client.messages.count_tokens(model=model, messages=[{"role": "user", "content": text}]).input_tokens
        return max(n - overhead["base"], 0)

    def generate(prompt, seed):
        while True:
            start = time.monotonic()
            try:
                r = client.messages.create(model=model, max_tokens=max_tokens, thinking=thinking,
                                           messages=[{"role": "user", "content": prompt}], **extra)
                break
            except anthropic.RateLimitError as exc:
                wait = float(exc.response.headers.get("retry-after") or 0)
                if 0 < wait <= SHORT_WAIT_LIMIT:
                    print(f"  rate limited, waiting {wait:.0f}s", flush=True)
                    time.sleep(wait + 1)
                    continue
                raise SystemExit("Claude rate limit reached. Rerun the same command to resume.") from None
        answer = "".join(b.text for b in r.content if b.type == "text")
        u = r.usage
        details = getattr(u, "output_tokens_details", None)
        thoughts = getattr(details, "thinking_tokens", None) if details else None
        source = "reported"
        if thoughts is None:
            thoughts, source = max(u.output_tokens - count_visible(answer), 0), "estimated"
        finish = {"end_turn": "stop", "max_tokens": "length", "refusal": "refusal"}.get(r.stop_reason, r.stop_reason)
        out = dict(version=r.model, answer=answer, finish=finish, system_fingerprint=None,
                   usage={"prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens,
                          "completion_tokens_details": {"reasoning_tokens": thoughts},
                          "reasoning_tokens_source": source, "raw": u.model_dump(mode="json")},
                   latency_s=round(time.monotonic() - start, 3))
        if r.stop_reason == "refusal" and getattr(r, "stop_details", None):
            out["refusal_category"] = r.stop_details.category
        if save_reasoning:
            out["reasoning"] = "\n".join(b.thinking for b in r.content if b.type == "thinking" and b.thinking) or None
            out["reasoning_kind"] = "summary"
        return out
    return generate


def mock_generator(save_reasoning=False):
    """Offline stand-in so the pipeline can be tested without a key."""
    rng = random.Random(0)

    def generate(prompt, seed):
        if prompt.startswith(ESTIMATE):
            text = f"[[{rng.randint(5, 80)}]]"
        else:
            text = "notes...\nFinal answer: 42"
        n = len(text) // 3 + 1
        out = dict(version="mock", answer=text, finish="stop", system_fingerprint=None, latency_s=0.0,
                   usage={"prompt_tokens": len(prompt) // 3, "completion_tokens": n + 50,
                          "completion_tokens_details": {"reasoning_tokens": 50}})
        if save_reasoning:
            out["reasoning"] = "The user asks for a price. Compute the discount, then subtract."
            out["reasoning_kind"] = "full"
        return out
    return generate


#    run
def plan(items, samples):
    cases = []
    for it, langs in items:
        for lang in langs:
            for s in range(samples):
                cases += [(it["id"], lang, cond, s) for cond in conditions_for(lang)]
    random.Random(ORDER_SEED).shuffle(cases)   # interleave conditions over time
    return cases


def dry_run(items, cases, samples, shots):
    n_pairs = sum(len(l) for _, l in items)
    n_est = n_pairs * samples
    calls = len(cases) + n_est
    print(f"{len(items)} items, {n_pairs} item-language pairs, {samples} sample(s) each, {shots}-shot")
    print(f"conditions (both languages): {', '.join(CONDITIONS)}")
    print(f"extra conditions (Bangla only): {', '.join(X_CONDITIONS)}")
    print(f"{len(cases)} answer calls + {n_est} budget estimates = {calls} calls per model/effort")
    for tok in (650, 1000):
        print(f"  at ~{tok} tokens/call: {calls * tok / 1e6:.1f}M tokens "
              f"= {calls * tok / 200_000:.0f} days at a 200K tokens/day free limit")
    it, _ = items[0]
    q = it["question"]["bn"]
    print("\nExample prompts (first item, Bangla):")
    for cond in ("estimate", "direct", "cot", "B+D+S", "B+D+S+X"):
        print(f"\n--- {cond} ---\n{build_prompt(cond, q, 'bn', budget=40, shots=shots)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="Groq ID (e.g. openai/gpt-oss-120b), Claude ID (e.g. claude-haiku-5-5) "
                                    "or Gemini ID (e.g. gemini-3.6-flash)")
    ap.add_argument("--effort", default="low",
                    help="GPT-OSS reasoning_effort, Claude effort or Gemini thinking_level (low|medium|high); "
                         "'default' to omit")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--samples", type=int, default=1, help="repeats per prompt (use with temperature > 0)")
    ap.add_argument("--shots", type=int, default=len(EXAMPLES), choices=range(len(EXAMPLES) + 1),
                    help=f"worked examples before each question (default {len(EXAMPLES)}; 0 = zero-shot)")
    ap.add_argument("--max-tokens", type=int, default=MAX_COMPLETION_TOKENS,
                    help="hard output cap per call; lower it only to test a hard cap as a baseline")
    ap.add_argument("--limit", type=int, help="first N items per source (pilot)")
    ap.add_argument("--sources", default="nctb,mgsm", help="e.g. 'nctb' to run the NCTB set first")
    ap.add_argument("--langs", default="bn,en", help="'bn' for Bangla only")
    ap.add_argument("--mgsm-n", type=int, help="fixed random sample of N MGSM items (e.g. 100)")
    ap.add_argument("--include-reserve", action="store_true", help="also run NCTB 'reserve' items")
    ap.add_argument("--allow-draft-en", action="store_true", help="use unchecked English drafts (pilot only)")
    ap.add_argument("--save-reasoning", action="store_true",
                    help="also save the hidden reasoning text (full text on Groq, a summary on Gemini)")
    ap.add_argument("--mock", action="store_true", help="offline test with fake responses")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    statuses = {"keep"} | ({"reserve"} if args.include_reserve else set())
    items = load_items(statuses, args.sources.split(","), args.limit, not args.allow_draft_en,
                       args.mgsm_n, args.langs.split(","))
    if not items:
        raise SystemExit("No items match these options.")
    by_id = {it["id"]: it for it, _ in items}
    cases = plan(items, args.samples)

    if not args.model and not args.mock:
        dry_run(items, cases, args.samples, args.shots)
        return

    model = "mock" if args.mock else args.model
    if model.startswith("claude"):
        if args.temperature != 0.0:
            raise SystemExit("Claude does not accept a temperature setting; leave --temperature out.")
        args.temperature = None   # recorded as 'not sent'
    slug = re.sub(r"[^A-Za-z0-9.-]+", "_", model)
    cap = "" if args.max_tokens == MAX_COMPLETION_TOKENS else f"__cap{args.max_tokens}"
    out = args.out or RESULTS / f"{slug}__{args.effort}__{args.shots}shot{cap}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = dict(model=model, effort=args.effort, temperature=args.temperature,
                shots=args.shots, max_tokens=args.max_tokens, save_reasoning=args.save_reasoning)

    with out.open("a+", encoding="utf-8") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another run is already writing this output file.")
        f.seek(0)
        done, budgets = set(), {}
        for n, line in enumerate(f, 1):
            if not line.endswith("\n"):
                raise SystemExit(f"Line {n} of {out} is incomplete. Remove it and rerun.")
            row = json.loads(line)
            diff = {k: row.get(k, False if k == "save_reasoning" else None) for k, v in meta.items()
                    if row.get(k, False if k == "save_reasoning" else None) != v}
            if diff:
                saved = ", ".join(f"{k}={v}" for k, v in diff.items())
                raise SystemExit(f"{out} was started with different settings ({saved}). "
                                 "Use the same options as before, or choose another --out.")
            key = (row["item"], row["lang"], row["condition"], row["sample"])
            done.add(key)
            if row["condition"] == "estimate":
                budgets[key[:2] + (key[3],)] = row["budget"]

        todo = [c for c in cases if c not in done]
        print(f"{len(cases) - len(todo)}/{len(cases)} answer calls already saved; {len(todo)} left.", flush=True)
        if not todo:
            return
        opts = (args.effort, args.temperature, args.max_tokens, args.save_reasoning)
        if args.mock:
            generate = mock_generator(args.save_reasoning)
        elif model.startswith("claude"):
            generate = claude_generator(model, args.effort, args.max_tokens, args.save_reasoning)
        elif model.startswith("gemini"):
            generate = gemini_generator(model, *opts)
        else:
            generate = groq_generator(model, *opts)

        def call(item_id, lang, cond, s, budget=None):
            q = by_id[item_id]["question"][lang]
            prompt = build_prompt(cond, q, lang, budget, args.shots)
            res = generate(prompt, seed=s)
            row = dict(item=item_id, lang=lang, condition=cond, sample=s, budget=budget, prompt=prompt,
                       **meta, **res, time=datetime.now(timezone.utc).isoformat(timespec="seconds"))
            if cond == "estimate":
                parsed = parse_budget(res["answer"])
                row["budget"] = parsed or FALLBACK_BUDGET
                row["budget_parsed"] = parsed is not None
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            return row

        for i, (item_id, lang, cond, s) in enumerate(todo, 1):
            budget = None
            if needs_budget(cond):
                bkey = (item_id, lang, s)
                if bkey not in budgets:
                    budgets[bkey] = call(item_id, lang, "estimate", s)["budget"]
                budget = budgets[bkey]
            row = call(item_id, lang, cond, s, budget)
            u = row.get("usage") or {}
            print(f"[{i}/{len(todo)}] {item_id} {lang} {cond:<7} "
                  f"out={u.get('completion_tokens')} finish={row['finish']}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Stopped. Rerun the same command to resume.")
