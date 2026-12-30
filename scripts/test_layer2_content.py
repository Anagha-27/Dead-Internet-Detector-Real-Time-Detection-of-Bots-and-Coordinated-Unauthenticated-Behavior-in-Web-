"""
test_layer2_content.py — Layer 2 (Stage 2 Binoculars & Content Engine) Calibration & Test Suite.

Evaluates Stage 2 text evaluation:
- AI-generated long & medium texts
- Formulaic LLM buzzword patterns
- Organic human casual text, slang, Hinglish, emojis
- Edge cases: very short comments, UI artifacts
"""

import sys, os
backend_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, backend_root)

from app.services.stage2_binoculars import stage2_engine

TEST_TEXTS = [
    # ── Category 1: Real AI Generated (Expected ai_score >= 0.60) ──────────────
    {
        "text": "As an AI language model, it is important to note that the multifaceted implications of this development are both profound and far-reaching, deserving careful consideration from multiple analytical perspectives.",
        "expected_ai": True,
        "type": "AI_EXPLICIT"
    },
    {
        "text": "This content represents a remarkable tapestry of human achievement. Furthermore, it serves as a vital beacon of innovation that continues to foster extraordinary growth across all relevant sectors.",
        "expected_ai": True,
        "type": "AI_BUZZWORDS"
    },
    {
        "text": "In conclusion, the empirical data clearly indicates that a comprehensive and nuanced approach is required. It is important to note that stakeholders must delve deeply into the underlying systemic mechanisms.",
        "expected_ai": True,
        "type": "AI_ACADEMIC"
    },
    {
        "text": "The juxtaposition of traditional pedagogical frameworks with digital learning environments underscores a fundamental paradigm shift. In summary, education must adapt to modern technological realities.",
        "expected_ai": True,
        "type": "AI_ESSAY"
    },
    {
        "text": "Moreover, delving into the intricacies of macroeconomic policies reveals a delicate balance between fiscal stimulus and inflation containment. In summary, monetary prudence remains paramount.",
        "expected_ai": True,
        "type": "AI_ESSAY"
    },

    # ── Category 2: Human Long Comments (Expected ai_score < 0.40) ─────────────
    {
        "text": "I lived in Japan for five years and this documentary gets almost everything right. The neighborhood they filmed in has changed a lot since the subway expansion in 2018 though.",
        "expected_ai": False,
        "type": "HUMAN_LONG"
    },
    {
        "text": "I tried baking this bread yesterday and my oven was running way hotter than the recipe called for. Crust came out super dark but the crumb inside was still soft and chewy.",
        "expected_ai": False,
        "type": "HUMAN_LONG"
    },
    {
        "text": "Been following this team since 2012 when they were still playing in the lower division. Crazy to see them finally lifting the trophy after all those heartbreak seasons.",
        "expected_ai": False,
        "type": "HUMAN_LONG"
    },

    # ── Category 3: Human Casual / Short / Slang (Expected ai_score < 0.30) ────
    {
        "text": "Same story bhai 😭",
        "expected_ai": False,
        "type": "HUMAN_SLANG"
    },
    {
        "text": "so am sad dude 😭😭😭😭😭😭",
        "expected_ai": False,
        "type": "HUMAN_SLANG"
    },
    {
        "text": "lol no way is that real 💀",
        "expected_ai": False,
        "type": "HUMAN_SHORT"
    },
    {
        "text": "Bro read the 2nd line on the screenshot u posted, under payable amount.",
        "expected_ai": False,
        "type": "HUMAN_COLLOQUIAL"
    },
    {
        "text": "Dogecoin is the people's crypto",
        "expected_ai": False,
        "type": "HUMAN_CASUAL"
    },
    {
        "text": "2 w19 likesReplyComment options",
        "expected_ai": False,
        "type": "UI_FRAGMENT"
    }
]

def run_layer2_test():
    print("=" * 70)
    print("LAYER 2 (STAGE 2: BINOCULARS & CONTENT ENGINE) CALIBRATION & TEST")
    print("=" * 70)

    texts = [t["text"] for t in TEST_TEXTS]
    results = stage2_engine.evaluate_batch(texts)

    correct = 0
    total = len(TEST_TEXTS)

    print(f"{'Type':<18} {'Expected':<10} {'Score':<8} {'Method':<14} {'Status':<8}")
    print("-" * 70)

    for item, (score, flags, method) in zip(TEST_TEXTS, results):
        pred_ai = (score >= 0.50)
        passed = (pred_ai == item["expected_ai"])
        if passed:
            correct += 1

        exp_str = "AI" if item["expected_ai"] else "HUMAN"
        pred_str = "AI" if pred_ai else "HUMAN"
        status_str = "PASS" if passed else "FAIL"

        print(f"{item['type']:<18} {exp_str:<10} {score:<8.2f} {method:<14} {status_str:<8}")
        if not passed:
            print(f"   [MISCLASSIFIED TEXT]: {item['text'][:65]}...")
            print(f"   [FLAGS]: {flags}")

    accuracy = (correct / total) * 100
    print("-" * 70)
    print(f"Layer 2 Accuracy: {accuracy:.1f}% ({correct}/{total})")
    print("=" * 70)
    return accuracy

if __name__ == "__main__":
    run_layer2_test()
