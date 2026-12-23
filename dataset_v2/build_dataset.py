
import csv
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
NCTB_Q = HERE / "nctb_questions.json"  # the 150 NCTB questions (text + original answer text)
MGSM = HERE / "raw_mgsm" / "mgsm_parallel.jsonl"
NCTB_EN = HERE / "nctb_en.json"  # English translations; edit this file, not the outputs
MAX_PER_TEMPLATE = 3

# Approximate answers (the source key used ≈) are scored with a relative tolerance.
APPROX = 0.005

# Hand-written keys for the 150 NCTB items, checked by recomputing each one.
# id: (template, [(part, value, unit), ...], [flags])
# value: number, [numbers] for an unordered set, or str for a symbolic answer.
# A unit ending in "~" marks an approximate value.
K = {
    1: ("stats_grouped", [("median", 150, "taka"), ("mode", 140, "taka"), ("mean", 151.38, "taka~")], ["missing_data"]),
    2: ("stats_mixed", [("pie_angle", 60, "degree"), ("mean", 8, ""), ("median", 10, ""), ("modes", [3, 11], ""), ("classes", 10, "count")], []),
    3: ("mensuration", [("depth", 118.11, "inch~"), ("bank_area", 1056, "m2"), ("pump_time", 31.2, "hour~")], ["assumes_bank_inside_plot"]),
    4: ("mensuration", [("area", 4.05, "hectare~"), ("boundary", 1005.84, "m~"), ("wall_volume", 225.9, "m3~")], []),
    5: ("linear_system", [("y_intercept", "(0,-5)", "point"), ("garden1_length", 60, "m"), ("garden1_width", 40, "m"),
                          ("garden2_length", 55, "m"), ("garden2_width", 45, "m")], ["asks_for_graph"]),
    6: ("rectangle_eq", [("length", 18, "m"), ("width", 10, "m")], []),
    7: ("budget_share", [("other_marks", 240, "")], []),
    8: ("age", [("son", 14, "year"), ("father", 42, "year")], []),
    9: ("average", [("mean", 80, ""), ("percent", 80, "percent")], []),
    10: ("percent_chain", [("final_price", 3600, "taka")], []),
    11: ("profit_discount", [("buyer_pays", 2592, "taka")], []),
    12: ("profit_discount", [("selling_price", 13800, "taka"), ("marked_price", 14526.32, "taka~")], ["ambiguous_wording"]),
    13: ("percent_chain", [("final_price", 3600, "taka")], []),
    14: ("percent_chain", [("final_salary", 29700, "taka")], []),
    15: ("budget_share", [("other_spending", 6500, "taka")], []),
    16: ("fraction", [("part_read", "5/8", "fraction")], []),
    17: ("average", [("mean", 82.5, ""), ("percent", 82.5, "percent")], []),
    18: ("algebra_symbolic", [("expansion", "a^2-8a+16", "expression")], ["symbolic"]),
    19: ("cost_selling", [("profit_rate", 15, "percent")], ["inverse_of_65"]),
    20: ("simple_interest", [("total", 9440, "taka"), ("interest", 1440, "taka")], []),
    21: ("cost_selling", [("selling_price", 2760, "taka")], []),
    22: ("simple_interest", [("interest", 500, "taka")], []),
    23: ("cost_selling", [("selling_price", 3400, "taka")], []),
    24: ("percent_of", [("number", 400, "")], []),
    25: ("work_rate", [("days", 9, "day")], []),
    26: ("unitary", [("price", 675, "taka")], []),
    27: ("ratio", [("x", 15, "")], []),
    28: ("average", [("mean", 26, "")], []),
    29: ("average", [("sum", 144, "")], []),
    30: ("average", [("mean", 76, "")], []),
    31: ("cost_selling", [("cost_price", 800, "taka")], []),
    32: ("ratio", [("ratio", "3:4", "ratio")], []),
    33: ("unitary", [("price", 560, "taka")], []),
    34: ("cost_selling", [("selling_price", 2900, "taka")], []),
    35: ("percent_chain", [("final_price", 2584, "taka")], []),
    36: ("cost_selling", [("selling_price", 4400, "taka")], ["inverse_of_94"]),
    37: ("budget_share", [("remaining", 20000, "taka")], []),
    38: ("work_rate", [("days", 36, "day")], []),
    39: ("machine_rate", [("products", 5760, "count")], []),
    40: ("simple_interest", [("interest", 3600, "taka"), ("total", 18600, "taka")], []),
    41: ("average", [("mean", 80, "")], []),
    42: ("ratio", [("boys", 25, "people"), ("girls", 20, "people")], []),
    43: ("fraction", [("litres_needed", 600, "litre")], []),
    44: ("percent_of", [("number", 450, "")], []),
    45: ("growth", [("new_price", 28000, "taka")], []),
    46: ("growth", [("total", 9200, "taka")], []),
    47: ("unitary", [("distance", 270, "km")], []),
    48: ("fraction", [("unread", "7/20", "fraction")], []),
    49: ("percent_chain", [("rice_left", 48, "kg")], []),
    50: ("pass_fail", [("failed", 280, "people")], []),
    51: ("profit_discount", [("buyer_pays", 4320, "taka")], []),
    52: ("work_rate", [("days", 16, "day")], []),
    53: ("unitary", [("rice", 60, "kg")], []),
    54: ("linear_number", [("number", 14, "")], []),
    55: ("linear_number", [("number", 12, "")], []),
    56: ("age", [("son", 8, "year"), ("father", 24, "year")], []),
    57: ("two_numbers", [("numbers", [27, 18], "")], []),
    58: ("linear_number", [("number", 70, "")], []),
    59: ("rectangle_eq", [("width", 10, "m"), ("length", 16, "m")], []),
    60: ("ratio", [("first", 480, "taka"), ("second", 240, "taka")], []),
    61: ("pass_fail", [("marks", 175, "")], []),
    62: ("linear_number", [("number", 80, "")], []),
    63: ("two_numbers", [("numbers", [35, 36], "")], []),
    64: ("cost_selling", [("selling_price", 4200, "taka")], []),
    65: ("cost_selling", [("cost_price", 2400, "taka")], ["inverse_of_19"]),
    66: ("cost_selling", [("loss", 240, "taka"), ("selling_price", 2160, "taka")], []),
    67: ("percent_chain", [("final_price", 4400, "taka")], []),
    68: ("simple_interest", [("interest", 3600, "taka")], []),
    69: ("simple_interest", [("total", 17700, "taka")], []),
    70: ("simple_interest", [("rate", 6, "percent")], []),
    71: ("growth", [("population", 89600, "people")], []),
    72: ("reverse_percent", [("old_price", 3000, "taka")], []),
    73: ("budget_share", [("take_home", 30450, "taka")], []),
    74: ("work_rate", [("days", 12, "day")], []),
    75: ("machine_rate", [("products", 3600, "count")], []),
    76: ("unitary", [("distance", 560, "km")], []),
    77: ("work_rate", [("days", 7.5, "day")], []),
    78: ("unitary", [("distance", 37.5, "km")], []),
    79: ("quadratic_number", [("roots", [8, -3], "")], []),
    80: ("two_numbers", [("numbers", [12, 8], "")], []),
    81: ("rectangle_eq", [("width", 8, "m"), ("length", 12, "m")], []),
    82: ("quadratic_number", [("roots", [4, -9], "")], []),
    83: ("two_numbers", [("numbers", [13, 15], "")], []),
    84: ("age", [("son", 25, "year"), ("father", 55, "year")], []),
    85: ("two_numbers", [("numbers", [15, 10], "")], []),
    86: ("rectangle_eq", [("width", 5, "m"), ("length", 13, "m")], []),
    87: ("growth", [("bacteria", 32000, "count")], []),
    88: ("growth", [("value", 32000, "taka")], []),
    89: ("power", [("number", 30, "")], []),
    90: ("power", [("number", 20, "")], []),
    91: ("profit_discount", [("profit_rate", 12.5, "percent")], []),
    92: ("profit_discount", [("buyer_pays", 7140, "taka")], []),
    93: ("cost_selling", [("profit_rate", 20, "percent")], []),
    94: ("cost_selling", [("cost_price", 5000, "taka")], ["inverse_of_36"]),
    95: ("reverse_percent", [("old_price", 3500, "taka")], []),
    96: ("simple_interest", [("total", 35000, "taka")], []),
    97: ("compound_interest", [("total", 24200, "taka")], []),
    98: ("compound_interest", [("interest", 3310, "taka")], []),
    99: ("simple_interest", [("years", 3, "year")], []),
    100: ("compound_interest", [("difference", 50, "taka")], []),
    101: ("work_rate", [("days", 18, "day")], []),
    102: ("work_rate", [("days", 12, "day")], []),
    103: ("pipes", [("hours", 3.6, "hour")], []),
    104: ("pipes", [("hours", 24, "hour")], []),
    105: ("speed", [("distance", 330, "km")], []),
    106: ("average", [("mean", 76, "")], ["duplicate_of_30"]),
    107: ("average", [("sixth", 28, "")], []),
    108: ("average", [("mean", 64.5, ""), ("mode", 70, "")], []),
    109: ("budget_share", [("income", 40000, "taka")], []),
    110: ("percent_chain", [("final_price", 4800, "taka"), ("change", -200, "taka")], []),
    111: ("reverse_percent", [("number", 500, "")], []),
    112: ("pass_fail", [("total_marks", 200, "")], []),
    113: ("budget_share", [("income", 30000, "taka")], []),
    114: ("profit_discount", [("profit", 800, "taka")], []),
    115: ("percent_chain", [("final_price", 9000, "taka"), ("change", 12.5, "percent")], []),
    116: ("ratio", [("boys", 240, "people"), ("girls", 160, "people")], []),
    117: ("ratio", [("milk", 30, "litre"), ("water", 12, "litre")], []),
    118: ("ratio", [("water_added", 12, "litre")], []),
    119: ("average", [("mean", 81.25, "")], []),
    120: ("cost_selling", [("profit", 1250, "taka")], []),
    121: ("percent_chain", [("value", 810000, "taka~")], []),
    122: ("percent_chain", [("value", 60000, "taka")], []),
    123: ("percent_of", [("number", 400, "")], []),
    124: ("sets", [("percent", 80, "percent")], []),
    125: ("percent_chain", [("change", 8, "percent")], []),
    126: ("profit_discount", [("marked_price", 2588.24, "taka~")], []),
    127: ("average", [("fifth", 67, "")], []),
    128: ("budget_share", [("food_other", 30000, "taka")], []),
    129: ("profit_discount", [("profit_rate", 15, "percent")], []),
    130: ("reverse_percent", [("number", 400, ""), ("result", 320, "")], []),
    131: ("fraction", [("total", 800, "people"), ("girls", 480, "people")], []),
    132: ("work_rate", [("days", 20, "day")], []),
    133: ("percent_chain", [("total", 63250, "taka")], []),
    134: ("unitary", [("empty_seats", 9, "count")], []),
    135: ("fraction", [("sugar_left", 16, "kg")], []),
    136: ("fraction", [("remaining", 3900, "taka")], []),
    137: ("percent_chain", [("passed", 384, "people")], []),
    138: ("cost_selling", [("selling_price", 5600, "taka")], []),
    139: ("linear_number", [("number", 12, "")], []),
    140: ("two_numbers", [("boys", 38, "people"), ("girls", 30, "people")], []),
    141: ("cost_selling", [("net_profit", 0, "taka")], ["verdict_answer"]),
    142: ("speed", [("speed", 60, "kmph")], []),
    143: ("sets", [("students", 48, "people")], []),
    144: ("percent_chain", [("final_price", 2800, "taka"), ("change", 0, "percent")], []),
    145: ("algebra_symbolic", [("equation", "x^2-11x+28=0", "expression")], ["symbolic"]),
    146: ("rectangle_eq", [("width", 15, "m"), ("length", 20, "m")], []),
    147: ("compound_interest", [("total", 44100, "taka")], []),
    148: ("ratio", [("bangla", 80, ""), ("english", 100, ""), ("math", 120, "")], []),
    149: ("machine_rate", [("products", 4000, "count")], []),
    150: ("quadratic_number", [("positive_root", 6, "")], []),
}

# Flags that remove an item from the main numeric set. Everything else is kept but reviewed.
EXCLUDE = {"missing_data", "duplicate_of_30"}
REVIEW = {"ambiguous_wording", "asks_for_graph", "assumes_bank_inside_plot", "symbolic", "verdict_answer"}


def part(name, value, unit):
    approx = unit.endswith("~")
    unit = unit.rstrip("~")
    kind = ("set" if isinstance(value, list) else
            unit if unit in {"point", "fraction", "ratio", "expression"} else "number")
    return {"name": name, "value": value, "unit": unit, "type": kind,
            "rel_tol": APPROX if approx else 0.0}


def nctb_items():
    questions = json.loads(NCTB_Q.read_text(encoding="utf-8"))["items"]
    assert len(questions) == len(K) == 150 and [q["old_id"] for q in questions] == list(range(1, 151))
    english = json.loads(NCTB_EN.read_text(encoding="utf-8"))["items"] if NCTB_EN.exists() else {}
    per_template = defaultdict(int)
    for i, q in enumerate(questions, 1):
        template, parts, flags = K[i]
        if EXCLUDE & set(flags):
            status = "exclude"
        elif REVIEW & set(flags) or any(f.startswith("inverse_of") for f in flags):
            status = "review"
        else:
            status = "keep"
        # Cap near-identical templates so 150 items are not mostly the same few problems.
        if status == "keep":
            per_template[template] += 1
            if per_template[template] > MAX_PER_TEMPLATE:
                status = "reserve"
        en = english.get(str(i), {})
        yield {
            "id": f"nctb-{i:03d}", "source": "nctb", "old_id": i,
            "question": {"bn": q["question"], "en": en.get("en")},
            "en_status": en.get("status"), "en_checked_by": en.get("checked_by") or None,
            "answer_parts": [part(*p) for p in parts], "n_parts": len(parts),
            "template": template, "flags": flags, "status": status,
            "old_key_text": q["answer_text"],
        }


def mgsm_items():
    for line in MGSM.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        yield {
            "id": f"mgsm-{row['n']:03d}", "source": "mgsm",
            "question": {"bn": row["bn"], "en": row["en"]}, "en_status": "human_translated",
            "answer_parts": [part("answer", row["answer"], "")], "n_parts": 1,
            "template": None, "flags": [], "status": "keep",
        }


def main():
    items = list(nctb_items()) + list(mgsm_items())
    with (HERE / "badr_v2.jsonl").open("w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    with (HERE / "review_sheet.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "status", "flags", "template", "question_bn", "old_key_text", "structured_key",
                     "english_translation", "en_status", "steps", "reviewer1_ok", "reviewer2_ok", "notes"])
        for it in items:
            if it["source"] != "nctb":
                continue
            key = "; ".join(f"{p['name']}={p['value']} {p['unit']}".strip() for p in it["answer_parts"])
            w.writerow([it["id"], it["status"], " ".join(it["flags"]), it["template"], it["question"]["bn"],
                        it["old_key_text"], key, it["question"]["en"] or "", it["en_status"] or "",
                        "", "", "", ""])

    count = defaultdict(int)
    for it in items:
        count[(it["source"], it["status"])] += 1
    for k in sorted(count):
        print(*k, count[k])


if __name__ == "__main__":
    main()
