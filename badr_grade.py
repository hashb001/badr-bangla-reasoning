
import csv
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATASET = HERE / "dataset_v2" / "badr_v2.jsonl"

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
# "চূড়ান্ত" can be typed with a precomposed ড় (U+09DC) or ড + nukta (U+09A1 U+09BC).
FINAL = re.compile(r"(?:final\s*answer|চূ(?:ড়|ড়)ান্ত\s*উত্তর)\s*[:：]", re.I)
NUM = re.compile(r"-?\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?")


def normalize(text):
    t = text.translate(BN_DIGITS)
    t = t.replace("−", "-").replace("–", "-").replace("²", "^2").replace("×", "x")
    t = re.sub(r"\*\*|\$|\\[(),\[\]]|\\text\{[^}]*\}", " ", t)  # markdown bold, LaTeX wrappers
    t = re.sub(r"\\frac\{(\d+)\}\{(\d+)\}", r"\1/\2", t)
    # thousands separators, including the South Asian style 8,10,000
    t = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", t)
    return t


def final_segment(answer):
    hits = list(FINAL.finditer(answer or ""))
    return answer[hits[-1].end():] if hits else None


def numbers(text):
    out = []
    for m in NUM.finditer(text):
        s = m.group(0).replace(" ", "")
        if "/" in s:
            a, b = s.split("/")
            if float(b) != 0:
                out.append(float(a) / float(b))
            out.append(float(a))     # "5/8 অংশ" also contains 5 and 8, harmless
            out.append(float(b))
        else:
            out.append(float(s))
    return out


def close(x, target, rel_tol):
    return abs(x - target) <= max(1e-6, abs(target) * max(rel_tol, 1e-4))


def part_ok(part, seg_norm, nums):
    v, kind = part["value"], part["type"]
    if kind == "number":
        return any(close(x, v, part["rel_tol"]) for x in nums)
    if kind == "set":
        return all(any(close(x, m, 0) for x in nums) for m in v)
    if kind == "fraction":
        a, b = (float(x) for x in v.split("/"))
        return bool(re.search(rf"(?<!\d){int(a)}\s*/\s*{int(b)}(?!\d)", seg_norm)) or \
            any(close(x, a / b, 1e-3) for x in nums)
    if kind == "ratio":
        a, b = v.split(":")
        return bool(re.search(rf"(?<!\d){a}\s*:\s*{b}(?!\d)", seg_norm))
    if kind == "point":
        x, y = v.strip("()").split(",")
        return bool(re.search(rf"\(\s*{re.escape(x)}\s*,\s*{re.escape(y)}\s*\)", seg_norm))
    if kind == "expression":
        squash = lambda s: re.sub(r"[\s*]", "", s.lower())
        return squash(v) in squash(seg_norm)
    raise ValueError(kind)


def grade(answer, parts):
    seg = final_segment(answer)
    if seg is None:
        return dict(has_final=False, parts_ok=0, correct=False)
    seg_norm = normalize(seg)
    nums = numbers(seg_norm)
    ok = sum(part_ok(p, seg_norm, nums) for p in parts)
    return dict(has_final=True, parts_ok=ok, correct=ok == len(parts))


def bangla_share(answer):
    """Share of letters in Bengali script, to check the English-reasoning (X) conditions."""
    text = FINAL.sub(" ", answer or "")
    bangla = sum("ঀ" <= c <= "৿" and not "০" <= c <= "৯" for c in text)  # skip Bangla digits
    latin = sum(c.isascii() and c.isalpha() for c in text)
    return round(bangla / (bangla + latin), 3) if bangla + latin else 0.0


def run_key(r):
    return (r["model"], r["effort"], r.get("shots", 0), r.get("max_tokens"))


def usage_split(u):
    u = u or {}
    completion = u.get("completion_tokens") or 0
    reasoning = ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
    return u.get("prompt_tokens") or 0, completion, reasoning, completion - reasoning


def main(paths):
    if not paths:
        raise SystemExit(__doc__)
    keys = {}
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        it = json.loads(line)
        keys[it["id"]] = it
    rows = [json.loads(l) for p in paths for l in Path(p).read_text(encoding="utf-8").splitlines()]
    estimates = {run_key(r) + (r["item"], r["lang"], r["sample"]): r
                 for r in rows if r["condition"] == "estimate"}

    graded = []
    for r in rows:
        if r["condition"] == "estimate":
            continue
        item = keys[r["item"]]
        g = grade(r["answer"], item["answer_parts"])
        prompt, completion, reasoning, visible = usage_split(r.get("usage"))
        est_tokens = 0
        if r.get("budget") is not None:
            e = estimates.get(run_key(r) + (r["item"], r["lang"], r["sample"]))
            if e:
                ep, ec, _, _ = usage_split(e.get("usage"))
                est_tokens = ep + ec
        graded.append(dict(
            model=r["model"], effort=r["effort"], shots=r.get("shots", 0), max_tokens=r.get("max_tokens"),
            item=r["item"], source=item["source"], lang=r["lang"],
            condition=r["condition"], sample=r["sample"], budget=r.get("budget"),
            correct=int(g["correct"]), part_score=round(g["parts_ok"] / item["n_parts"], 3),
            has_final=int(g["has_final"]), truncated=int(r.get("finish") == "length"),
            refused=int(r.get("finish") == "refusal"),
            reasoning_tokens_source=(r.get("usage") or {}).get("reasoning_tokens_source", "reported"),
            prompt_tokens=prompt, reasoning_tokens=reasoning, visible_tokens=visible,
            completion_tokens=completion, estimate_tokens=est_tokens,
            total_tokens=prompt + completion + est_tokens,
            budget_kept=("" if r.get("budget") is None else int(visible <= r["budget"])),
            bangla_share=bangla_share(r["answer"]),
            # language of the hidden reasoning, when saved with --save-reasoning (blank otherwise)
            reasoning_kind=r.get("reasoning_kind") or "",
            reasoning_bangla_share=bangla_share(r["reasoning"]) if r.get("reasoning") else "",
        ))

    out = HERE / "results" / "graded.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(graded[0]))
        w.writeheader()
        w.writerows(graded)

    groups = defaultdict(list)
    for g in graded:
        groups[(g["model"], g["effort"], g["shots"], g["lang"], g["source"], g["condition"])].append(g)
    head = ("model", "effort", "shots", "lang", "source", "condition", "n", "acc%", "part%", "no_final",
            "trunc", "refused", "vis_med", "reason_mean", "total_mean", "tok/correct", "bangla%", "think_bangla%")
    print("\t".join(head))
    for k in sorted(groups):
        g = groups[k]
        acc = st.mean(x["correct"] for x in g)
        total = st.mean(x["total_tokens"] for x in g)
        think = [x["reasoning_bangla_share"] for x in g if x["reasoning_bangla_share"] != ""]
        think_pct = round(100 * st.mean(think)) if think else "-"
        print("\t".join(map(str, (*k, len(g), round(100 * acc, 1),
                                  round(100 * st.mean(x["part_score"] for x in g), 1),
                                  sum(1 - x["has_final"] for x in g), sum(x["truncated"] for x in g),
                                  sum(x["refused"] for x in g),
                                  st.median(x["visible_tokens"] for x in g),
                                  round(st.mean(x["reasoning_tokens"] for x in g)),
                                  round(total), round(total / acc) if acc else "-",
                                  round(100 * st.mean(x["bangla_share"] for x in g)), think_pct))))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main(sys.argv[1:])
