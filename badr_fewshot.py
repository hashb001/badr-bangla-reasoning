"""Worked examples shown before the question in few-shot runs.

The original Chain of Draft paper used few-shot examples; zero-shot CoD loses
accuracy. Every condition sees the same three problems, written in the style
of that condition, so the only difference between conditions is the style:
  direct: final answer only
  cot:    full sentences
  draft:  short notes (Chain of Draft)
None of these problems, or their numbers, appear in the test set.
"""

EXAMPLES = [
    {
        "q": {"bn": "একটি জামার দাম ৮০০ টাকা। ১৫% ছাড় দিলে জামাটির দাম কত হবে?",
              "en": "A shirt costs 800 taka. If a 15% discount is given, what will the shirt cost?"},
        "cot": {"bn": "ছাড়ের পরিমাণ ৮০০ টাকার ১৫%, অর্থাৎ ৮০০ × ১৫/১০০ = ১২০ টাকা। তাই নতুন দাম ৮০০ − ১২০ = ৬৮০ টাকা।",
                "en": "The discount is 15% of 800 taka, which is 800 × 15/100 = 120 taka. So the new price is 800 − 120 = 680 taka."},
        "draft": {"bn": "ছাড় = ৮০০×১৫/১০০ = ১২০; ৮০০−১২০ = ৬৮০",
                  "en": "discount = 800×15/100 = 120; 800−120 = 680"},
        "final": {"bn": "৬৮০ টাকা", "en": "680 taka"},
    },
    {
        "q": {"bn": "৬ জন শ্রমিক একটি কাজ ১০ দিনে শেষ করে। ৪ জন শ্রমিক কাজটি কত দিনে শেষ করবে?",
              "en": "6 workers finish a job in 10 days. In how many days will 4 workers finish the job?"},
        "cot": {"bn": "মোট কাজ হলো ৬ × ১০ = ৬০ শ্রমিক-দিন। তাই ৪ জন শ্রমিকের লাগবে ৬০ ÷ ৪ = ১৫ দিন।",
                "en": "The total work is 6 × 10 = 60 worker-days. So 4 workers will need 60 ÷ 4 = 15 days."},
        "draft": {"bn": "কাজ = ৬×১০ = ৬০; ৬০÷৪ = ১৫",
                  "en": "work = 6×10 = 60; 60÷4 = 15"},
        "final": {"bn": "১৫ দিন", "en": "15 days"},
    },
    {
        "q": {"bn": "একটি আয়তাকার বাগানের দৈর্ঘ্য ১২ মিটার এবং প্রস্থ ৭ মিটার। বাগানটির পরিসীমা ও ক্ষেত্রফল নির্ণয় কর।",
              "en": "A rectangular garden is 12 metres long and 7 metres wide. Find the perimeter and the area of the garden."},
        "cot": {"bn": "বাগানের পরিসীমা হলো ২ × (১২ + ৭) = ২ × ১৯ = ৩৮ মিটার। বাগানের ক্ষেত্রফল হলো ১২ × ৭ = ৮৪ বর্গমিটার।",
                "en": "The perimeter of the garden is 2 × (12 + 7) = 2 × 19 = 38 metres. The area of the garden is 12 × 7 = 84 square metres."},
        "draft": {"bn": "পরিসীমা = ২(১২+৭) = ৩৮; ক্ষেত্রফল = ১২×৭ = ৮৪",
                  "en": "P = 2(12+7) = 38; A = 12×7 = 84"},
        "final": {"bn": "পরিসীমা = ৩৮ মিটার, ক্ষেত্রফল = ৮৪ বর্গমিটার",
                  "en": "perimeter = 38 m, area = 84 m²"},
    },
]


def format_examples(style, lang, english_reasoning=False, n=3):
    """style: direct | cot | draft. english_reasoning: Bangla question, English working, Bangla final line."""
    work_lang = "en" if english_reasoning else lang
    blocks = []
    for ex in EXAMPLES[:n]:
        lines = [f"Question: {ex['q'][lang]}"]
        if style != "direct":
            lines.append(ex[style][work_lang])
        lines.append(f"Final answer: {ex['final'][lang]}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
