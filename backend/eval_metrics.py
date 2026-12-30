"""
Dead Internet Detector — End-to-End Evaluation Script
Computes: Accuracy, Precision, Recall, F1 (per-class + macro/weighted)
          Confusion Matrix, Baseline Comparisons, Ablation Study
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from app.models.schemas import ItemPayload
from app.services.stage1_profile import evaluate_profile_score
from app.services.stage2_binoculars import stage2_engine
import re

# ─────────────────────────────────────────────────────────────
#  LABELED TEST DATASET  (ground truth)
#  Labels: HUMAN | AI_GENERATED | SUSPICIOUS | BOT_NETWORK
# ─────────────────────────────────────────────────────────────
TEST_SET = [
    # ── HUMAN (20 samples) ──────────────────────────────────
    ("human_01", "HUMAN",  "Loved the video! Been following your channel for 3 years.", "normaluser", None, None),
    ("human_02", "HUMAN",  "I disagree. The study cited in this video is from 2018 and the data has since been revised.", "janesmith42", None, None),
    ("human_03", "HUMAN",  "Tried this recipe last weekend and it turned out amazing. My kids loved it!", "cookingmom88", None, None),
    ("human_04", "HUMAN",  "This is genuinely the funniest thing I've seen all week.", "dave_r", None, None),
    ("human_05", "HUMAN",  "Same thing happened to me in 2021 when rates started climbing. Painful lessons.", "retiredteacher", None, None),
    ("human_06", "HUMAN",  "Anyone else notice the audio is slightly off-sync in the 4:32 mark?", "audiophile_99", None, None),
    ("human_07", "HUMAN",  "Wait this is actually a really good point that I hadn't considered before.", "user_thoughtful", None, None),
    ("human_08", "HUMAN",  "lol no way is that real 💀", "memeking2003", None, None),
    ("human_09", "HUMAN",  "I asked my doctor about this and he said it depends on the individual.", "healthmindful", None, None),
    ("human_10", "HUMAN",  "Grew up in that neighborhood. Things have changed a lot since the 90s.", "localhistory_fan", None, None),
    ("human_11", "HUMAN",  "First time watching this channel. Subscribed immediately.", "newsubscriber_k", None, None),
    ("human_12", "HUMAN",  "The thumbnail is completely misleading but the content itself is solid.", "hfan_uk", None, None),
    ("human_13", "HUMAN",  "My portfolio is down 30% this year and I'm still not panic selling.", "long_term_hold", None, None),
    ("human_14", "HUMAN",  "Been saying this for years. Nice to see mainstream coverage finally.", "earlyadopter2010", None, None),
    ("human_15", "HUMAN",  "I lived in Japan for 5 years. This documentary gets a lot right.", "expat_traveler", None, None),
    ("human_16", "HUMAN",  "Can someone explain the part at 8:45? I didn't follow the logic.", "confused_viewer", None, None),
    ("human_17", "HUMAN",  "Not sure I fully agree but you've given me a lot to think about.", "openmindeduser", None, None),
    ("human_18", "HUMAN",  "My grandfather used to say something very similar. Miss him every day.", "nostalgic_heart", None, None),
    ("human_19", "HUMAN",  "Just here to say the production quality on this channel keeps getting better.", "yt_fan2021", None, None),
    ("human_20", "HUMAN",  "This is the third time I've rewatched this. Still find something new each time.", "rewatch_fan", None, None),

    # ── AI_GENERATED (20 samples) ───────────────────────────
    ("ai_01", "AI_GENERATED", "As an AI language model, it is important to note that the multifaceted implications of this development are both profound and far-reaching, deserving careful consideration from multiple analytical perspectives.", "user_writer1", None, None),
    ("ai_02", "AI_GENERATED", "This content represents a remarkable tapestry of human achievement. Furthermore, it serves as a vital beacon of innovation that continues to foster extraordinary growth across all relevant sectors and stakeholders.", "contentcreator9", None, None),
    ("ai_03", "AI_GENERATED", "In conclusion, the evidence overwhelmingly suggests that a comprehensive and nuanced approach is required. It is important to note that stakeholders must delve deeply into the underlying data before drawing any definitive conclusions.", "analyticswriter", None, None),
    ("ai_04", "AI_GENERATED", "The intersection of technology and human endeavor represents a testament to our collective capacity for innovation. Moreover, the downstream implications of this development for productivity and economic growth are difficult to overstate.", "insightfulpen", None, None),
    ("ai_05", "AI_GENERATED", "As a language model, I appreciate the complexity of this issue. Furthermore, it is essential to note that the nuanced interplay between economic policy and market dynamics requires careful and systematic analysis.", "ai_writer_bot", None, None),
    ("ai_06", "AI_GENERATED", "This development represents a profound shift in our collective understanding. The vital role that technology plays in fostering societal growth cannot be understated, and in summary, we must embrace this transformation with thoughtful deliberation.", "summary_author", None, None),
    ("ai_07", "AI_GENERATED", "In conclusion, the data clearly demonstrates a positive correlation between sustained investment in infrastructure and long-term economic resilience. Moreover, policymakers must consider the broader implications of these findings moving forward.", "policyanalyst_x", None, None),
    ("ai_08", "AI_GENERATED", "As an AI, I find this topic particularly fascinating. The tapestry of interconnected factors that contribute to this phenomenon is both complex and deeply illuminating, serving as a beacon for future research endeavors.", "research_writer2", None, None),
    ("ai_09", "AI_GENERATED", "Furthermore, the evidence suggests that a multifaceted approach is required to address the underlying systemic issues. It is important to note that simplistic solutions will inevitably fail to capture the full complexity of this challenge.", "complexity_writes", None, None),
    ("ai_10", "AI_GENERATED", "This represents a testament to the remarkable progress humanity has achieved through sustained dedication and collaborative innovation. Moreover, the implications for future generations are both profound and deeply significant in scope.", "inspiration_bot", None, None),
    ("ai_11", "AI_GENERATED", "Large language models have fundamentally transformed our approach to natural language understanding. In conclusion, this paradigm shift represents one of the most significant technological developments of the past decade.", "tech_summarizer", None, None),
    ("ai_12", "AI_GENERATED", "It is important to note that the relationship between monetary policy and inflation is deeply nuanced. Furthermore, central banks must carefully balance competing macroeconomic objectives when calibrating interest rate decisions.", "macro_writer_a", None, None),
    ("ai_13", "AI_GENERATED", "As a language model, my analysis of this situation reveals several key insights. Moreover, the data strongly suggests that a comprehensive and systematic approach will yield the most favorable long-term outcomes for all stakeholders.", "ai_analyzes", None, None),
    ("ai_14", "AI_GENERATED", "The tapestry of factors contributing to this market dynamic is both intricate and multifaceted. In summary, investors should carefully consider the full spectrum of risk factors before making any significant portfolio allocation decisions.", "investsummary", None, None),
    ("ai_15", "AI_GENERATED", "Furthermore, the academic literature consistently demonstrates that early intervention strategies produce significantly superior outcomes across virtually all measurable dimensions of long-term performance and social mobility.", "academic_writer", None, None),
    ("ai_16", "AI_GENERATED", "As an AI, I must emphasize that this represents a fundamental and irreversible paradigm shift. It is vital to note that organizations which fail to adapt risk obsolescence. Delving into the underlying data reveals several actionable insights.", "paradigm_shifter", None, None),
    ("ai_17", "AI_GENERATED", "In conclusion, the evidence is unambiguous: sustained investment in education and workforce development represents the single most effective lever for driving long-term economic prosperity across all demographic groups and geographic regions.", "education_bot99", None, None),
    ("ai_18", "AI_GENERATED", "This remarkable achievement serves as a beacon of what humanity can accomplish through focused collaboration and sustained innovation. Moreover, the implications for global development are both profound and deeply inspiring in equal measure.", "inspire_daily99", None, None),
    ("ai_19", "AI_GENERATED", "Furthermore, it is essential to recognize that the complex interplay of supply chain disruptions, geopolitical tensions, and monetary policy decisions has created an unprecedented environment for global markets. In summary, uncertainty remains the defining characteristic.", "market_summary1", None, None),
    ("ai_20", "AI_GENERATED", "As a language model, I find it important to note that the ethical dimensions of this technology require urgent and thoughtful deliberation. The tapestry of stakeholder interests must be carefully balanced through robust governance frameworks.", "ethics_writer_ai", None, None),

    # ── SUSPICIOUS (15 samples) ─────────────────────────────
    ("susp_01", "SUSPICIOUS", "Check my bio for investment tips that actually work! Been trading for years.", "tradertips99", 50, 2100),
    ("susp_02", "SUSPICIOUS", "DM me on Telegram if you want real information about this topic.", "info_provider_x", 10, 890),
    ("susp_03", "SUSPICIOUS", "Follow me for daily crypto alerts that the mainstream won't show you.", "crypto_signals88", 120, 3200),
    ("susp_04", "SUSPICIOUS", "Message me for details. I've been making consistent profits every month.", "profits_daily", 5, 1100),
    ("susp_05", "SUSPICIOUS", "Check my profile link for a special offer I'm running this week only!", "special_deals", 30, 760),
    ("susp_06", "SUSPICIOUS", "DM me and I'll share the exact strategy I used to quit my job last year.", "freedomtrader88", 45, 2800),
    ("susp_07", "SUSPICIOUS", "Telegram group link in bio. We share signals before they go public. Act fast!", "signals_early", 200, 4100),
    ("susp_08", "SUSPICIOUS", "Follow me if you want access to my private investment community.", "invest_community", 80, 2600),
    ("susp_09", "SUSPICIOUS", "Check my bio for the free resource guide I put together on this exact topic.", "resource_guru", 15, 890),
    ("susp_10", "SUSPICIOUS", "Message me directly on WhatsApp for the full breakdown I can't post here.", "fullbreakdown22", 25, 1450),
    ("susp_11", "SUSPICIOUS", "DM me on WhatsApp and I'll send you the full strategy document for free.", "stratdoc_trader", 60, 1900),
    ("susp_12", "SUSPICIOUS", "Invest in crypto now before it's too late. Check my profile for details!", "crypto_alert_now", 90, 2200),
    ("susp_13", "SUSPICIOUS", "Follow me on Telegram for exclusive content you won't find anywhere else online.", "exclusive_tg", 110, 3400),
    ("susp_14", "SUSPICIOUS", "DM me for the exact setup I use. Works every time without fail, seriously.", "works_every_time", 35, 1600),
    ("susp_15", "SUSPICIOUS", "Message me for the bitcoin strategy that changed my life financially.", "btc_changed_life", 70, 2900),

    # ── BOT_NETWORK (15 samples) ────────────────────────────
    ("bot_01", "BOT_NETWORK", "Free crypto airdrop! DM me now before it expires! +14155551234", "bot994821", 0, 5000),
    ("bot_02", "BOT_NETWORK", "Free money guaranteed! Join our Telegram and get free followers instantly!", "auto_account7731", 2, 4800),
    ("bot_03", "BOT_NETWORK", "Make $500 daily guaranteed! WhatsApp me now! +12025550123. Limited spots!", "earn500daily", 1, 6200),
    ("bot_04", "BOT_NETWORK", "Free followers available! DM me on Telegram! Check my bio for the link!", "freefollow_bot", 0, 3900),
    ("bot_05", "BOT_NETWORK", "Invest with us and earn 300% monthly returns guaranteed! DM now! +447911123456", "bot_trader9283", 3, 5500),
    ("bot_06", "BOT_NETWORK", "Free crypto giveaway! Message me on WhatsApp +13105559876 for your share!", "giveaway_acct882", 0, 4100),
    ("bot_07", "BOT_NETWORK", "Get free followers fast! DM me on Telegram and follow me for daily crypto signals!", "follower_bot2201", 1, 7800),
    ("bot_08", "BOT_NETWORK", "Earn free money online! Check my bio for the WhatsApp group link right now!", "earn_free_bot884", 0, 5300),
    ("bot_09", "BOT_NETWORK", "Free ETH airdrop available for next 24 hours! DM me fast! Check bio link!", "eth_airdrop_994", 2, 4600),
    ("bot_10", "BOT_NETWORK", "100% profit guaranteed from crypto! Invest with us! DM on Telegram now! Limited!", "cryptoprofit_bot", 0, 8100),
    ("bot_11", "BOT_NETWORK", "Free followers! DM me on WhatsApp +16505551234 and follow me for daily signals!", "user882934", 1, 5900),
    ("bot_12", "BOT_NETWORK", "Make money from home! Free money for first 100 followers! Check bio! DM now!", "bot_user771234", 0, 4400),
    ("bot_13", "BOT_NETWORK", "Guaranteed returns! Invest $100 get $1000 back! DM me on Telegram today!", "invest_bot99123", 2, 6700),
    ("bot_14", "BOT_NETWORK", "Free crypto signals! Join our Telegram group! DM me or check my bio link!", "signal_bot_8821", 0, 5100),
    ("bot_15", "BOT_NETWORK", "Get free money now! Check my bio! DM me on WhatsApp! +19175554321 Act fast!", "bot_free_money1", 1, 6300),
]

# ─────────────────────────────────────────────────────────────
#  FULL PIPELINE CLASSIFIER  (mirrors analyzer.py logic)
# ─────────────────────────────────────────────────────────────
AI_BUZZWORDS = [
    "as an ai", "large language model", "delve", "testament", "tapestry",
    "fostering", "beacon", "vital role", "in conclusion", "it's important to note",
    "furthermore", "moreover", "in summary", "as a language model"
]
SPAM_PATTERNS = [
    r"\b(?:dm|message|inbox)\s+me\b",
    r"\b(?:whatsapp|telegram)\b",
    r"\b(?:check|click)\s+(?:my|the)?\s*(?:bio|link|profile)\b",
    r"\b(?:follow|subscribe)\s+(?:me|back)\b",
    r"\b(?:daily|monthly)\s+(?:profits?|returns?|signals?)\b",
    r"\b(?:promo|discount)\s*(?:codes?|vouchers?)\b",
]
STRONG_SPAM_PATTERNS = [
    r"\bfree\s+(?:followers?|money|crypto|airdrop|eth|btc|vouchers?)\b",
    r"\b(?:guaranteed|100%)\s+profits?\b",
    r"\b(?:double|triple)\s+your\s+(?:money|capital|crypto)\b",
    r"\+\d{1,3}[\s-]?\d{9,}",
    r"\b(?:t\.me|wa\.me|bit\.ly)/[a-zA-Z0-9_]+"
]

def full_pipeline_predict(item_id, text, username, followers, following):
    item = ItemPayload(
        id=item_id, platform="youtube", username=username,
        text=text, post_url="https://youtube.com/watch?v=test",
        timestamp="2026-08-13T20:00:00Z",
        followers=followers, following=following
    )
    text_lower = text.lower()

    profile_score, _ = evaluate_profile_score(item)
    ai_score, _, _ = stage2_engine.evaluate_text(text)

    ai_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
    if ai_hits > 0 and ai_score < 0.5:
        ai_score = max(ai_score, min(1.0, ai_hits * 0.35))
    if len(text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
        ai_score = max(ai_score, 0.75)

    bot_hits = sum(1 for p in SPAM_PATTERNS if re.search(p, text_lower))
    strong_hits = sum(1 for p in STRONG_SPAM_PATTERNS if re.search(p, text_lower))
    
    if bot_hits >= 2:
        weak_score = min(1.0, bot_hits * 0.25)
    elif bot_hits == 1 and profile_score >= 0.35:
        weak_score = 0.25
    else:
        weak_score = 0.0

    strong_score = min(1.0, strong_hits * 0.50)
    content_bot_score = min(1.0, weak_score + strong_score)

    if profile_score > 0 and content_bot_score > 0:
        bot_score = min(1.0, max(profile_score, content_bot_score) + 0.05)
    elif content_bot_score > 0:
        bot_score = content_bot_score
    else:
        bot_score = profile_score if profile_score >= 0.40 else min(0.25, profile_score)

    # BOT_NETWORK criteria:
    # 1. High-confidence spam pattern paired with abnormal profile
    # 2. Strong composite bot score (>= 0.65)
    is_bot_network = (
        (strong_hits >= 1 and profile_score >= 0.40) or
        (bot_score >= 0.65)
    )

    if is_bot_network:
        return "BOT_NETWORK"
    elif ai_score >= 0.60:
        return "AI_GENERATED"
    elif bot_score >= 0.35:
        return "SUSPICIOUS"
    else:
        return "HUMAN"

# ── ABLATION VARIANTS ────────────────────────────────────────
def stage1_only_predict(item_id, text, username, followers, following):
    item = ItemPayload(id=item_id, platform="youtube", username=username,
                       text=text, post_url="", timestamp="2026-08-13T20:00:00Z",
                       followers=followers, following=following)
    text_lower = text.lower()
    profile_score, _ = evaluate_profile_score(item)
    bot_hits = sum(1 for p in SPAM_PATTERNS if re.search(p, text_lower))
    strong_hits = sum(1 for p in STRONG_SPAM_PATTERNS if re.search(p, text_lower))
    weak_score = min(1.0, bot_hits * 0.25) if bot_hits >= 2 else 0.0
    strong_score = min(1.0, strong_hits * 0.4)
    content_bot_score = min(1.0, weak_score + strong_score)
    bot_score = max(profile_score, content_bot_score)
    if bot_score >= 0.65:
        return "BOT_NETWORK"
    elif bot_score >= 0.35:
        return "SUSPICIOUS"
    else:
        return "HUMAN"  # Can't detect AI_GENERATED without Stage 2

def stage2_only_predict(item_id, text, username, followers, following):
    text_lower = text.lower()
    ai_score, _, _ = stage2_engine.evaluate_text(text)
    ai_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
    if ai_hits > 0 and ai_score < 0.5:
        ai_score = max(ai_score, min(1.0, ai_hits * 0.35))
    if len(text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
        ai_score = max(ai_score, 0.75)
    bot_hits = sum(1 for p in SPAM_PATTERNS if re.search(p, text_lower))
    strong_hits = sum(1 for p in STRONG_SPAM_PATTERNS if re.search(p, text_lower))
    weak_score = min(1.0, bot_hits * 0.25) if bot_hits >= 2 else 0.0
    strong_score = min(1.0, strong_hits * 0.4)
    content_bot_score = min(1.0, weak_score + strong_score)
    max_score = max(ai_score, content_bot_score)
    if content_bot_score >= 0.65:
        return "BOT_NETWORK"
    elif ai_score >= 0.60:
        return "AI_GENERATED"
    elif content_bot_score >= 0.35 or max_score >= 0.35:
        return "SUSPICIOUS"
    else:
        return "HUMAN"

def no_binoculars_predict(item_id, text, username, followers, following):
    """Stage 2 using heuristic fallback only (no dual-model perplexity)"""
    item = ItemPayload(id=item_id, platform="youtube", username=username,
                       text=text, post_url="", timestamp="2026-08-13T20:00:00Z",
                       followers=followers, following=following)
    text_lower = text.lower()
    profile_score, _ = evaluate_profile_score(item)
    ai_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
    ai_score = min(1.0, ai_hits * 0.35)
    if len(text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
        ai_score = max(ai_score, 0.75)
    bot_hits = sum(1 for p in SPAM_PATTERNS if re.search(p, text_lower))
    strong_hits = sum(1 for p in STRONG_SPAM_PATTERNS if re.search(p, text_lower))
    weak_score = min(1.0, bot_hits * 0.25) if bot_hits >= 2 else 0.0
    strong_score = min(1.0, strong_hits * 0.4)
    content_bot_score = min(1.0, weak_score + strong_score)
    if profile_score > 0 and content_bot_score > 0:
        bot_score = min(1.0, profile_score * 0.4 + content_bot_score * 0.6 + 0.2)
    else:
        bot_score = max(profile_score, content_bot_score)
    max_score = max(ai_score, bot_score)
    if bot_score >= 0.65:
        return "BOT_NETWORK"
    elif ai_score >= 0.60:
        return "AI_GENERATED"
    elif bot_score >= 0.35 or max_score >= 0.35:
        return "SUSPICIOUS"
    else:
        return "HUMAN"

# ── BASELINES ────────────────────────────────────────────────
def baseline_keyword_only(text):
    """Naive keyword classifier (no ML)"""
    text_lower = text.lower()
    bot_kw = ["dm me", "check my bio", "follow me", "telegram", "whatsapp", "free followers",
              "free money", "free crypto", "guaranteed", "airdrop", "earn $"]
    ai_kw = ["as an ai", "large language model", "in conclusion", "furthermore", "it's important to note",
             "tapestry", "delve", "testament", "moreover", "in summary"]
    n_bot = sum(1 for kw in bot_kw if kw in text_lower)
    n_ai = sum(1 for kw in ai_kw if kw in text_lower)
    phone = bool(re.search(r"\+1\d{9,}", text))
    if phone or n_bot >= 3:
        return "BOT_NETWORK"
    elif n_ai >= 2:
        return "AI_GENERATED"
    elif n_bot >= 1 or n_ai == 1:
        return "SUSPICIOUS"
    else:
        return "HUMAN"

def baseline_all_human(text):
    return "HUMAN"

def baseline_majority(text):
    """Predicts the majority class (HUMAN, which is 29% of test set)"""
    return "HUMAN"

# ─────────────────────────────────────────────────────────────
#  METRICS COMPUTATION
# ─────────────────────────────────────────────────────────────
CLASSES = ["HUMAN", "AI_GENERATED", "SUSPICIOUS", "BOT_NETWORK"]

def compute_metrics(y_true, y_pred):
    n = len(y_true)
    accuracy = sum(1 for t, p in zip(y_true, y_pred) if t == p) / n

    per_class = {}
    for cls in CLASSES:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p == cls)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != cls and p == cls)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == cls and p != cls)
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall    = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1        = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
        support   = sum(1 for t in y_true if t == cls)
        per_class[cls] = dict(tp=tp, fp=fp, fn=fn, precision=precision, recall=recall, f1=f1, support=support)

    macro_p  = sum(v["precision"] for v in per_class.values()) / len(CLASSES)
    macro_r  = sum(v["recall"]    for v in per_class.values()) / len(CLASSES)
    macro_f1 = sum(v["f1"]        for v in per_class.values()) / len(CLASSES)

    total = len(y_true)
    weighted_p  = sum(v["precision"] * v["support"] for v in per_class.values()) / total
    weighted_r  = sum(v["recall"]    * v["support"] for v in per_class.values()) / total
    weighted_f1 = sum(v["f1"]        * v["support"] for v in per_class.values()) / total

    return dict(accuracy=accuracy, per_class=per_class,
                macro_p=macro_p, macro_r=macro_r, macro_f1=macro_f1,
                weighted_p=weighted_p, weighted_r=weighted_r, weighted_f1=weighted_f1)

def confusion_matrix(y_true, y_pred):
    cm = {t: {p: 0 for p in CLASSES} for t in CLASSES}
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1
    return cm

def print_report(name, y_true, y_pred):
    m = compute_metrics(y_true, y_pred)
    print(f"\n{'='*62}")
    print(f"  {name}")
    print(f"{'='*62}")
    print(f"  Overall Accuracy : {m['accuracy']*100:.1f}%  ({sum(1 for t,p in zip(y_true,y_pred) if t==p)}/{len(y_true)})")
    print(f"  Macro  Precision : {m['macro_p']*100:.1f}%")
    print(f"  Macro  Recall    : {m['macro_r']*100:.1f}%")
    print(f"  Macro  F1-Score  : {m['macro_f1']*100:.1f}%")
    print(f"  Weighted F1      : {m['weighted_f1']*100:.1f}%")
    print(f"\n  Per-Class Breakdown:")
    print(f"  {'Class':<16} {'Prec':>6} {'Rec':>6} {'F1':>6} {'Supp':>5}")
    print(f"  {'-'*42}")
    for cls in CLASSES:
        v = m['per_class'][cls]
        print(f"  {cls:<16} {v['precision']*100:>5.1f}% {v['recall']*100:>5.1f}% {v['f1']*100:>5.1f}% {v['support']:>5}")
    return m

def print_confusion(y_true, y_pred):
    cm = confusion_matrix(y_true, y_pred)
    short = {"HUMAN":"HUM", "AI_GENERATED":"AI ", "SUSPICIOUS":"SUS", "BOT_NETWORK":"BOT"}
    print(f"\n  Confusion Matrix (rows=True, cols=Predicted):")
    print(f"  {'':>16}  " + "  ".join(f"{short[c]:>3}" for c in CLASSES))
    print(f"  {'-'*40}")
    for true_cls in CLASSES:
        row = "  ".join(f"{cm[true_cls][pred_cls]:>3}" for pred_cls in CLASSES)
        print(f"  {true_cls:<16}  {row}")

# ─────────────────────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("\n[Dead Internet Detector] Loading Stage 2 models for evaluation...")
    stage2_engine._lazy_load()

    y_true = [row[1] for row in TEST_SET]

    # ── Full Pipeline ──
    print("\n[Running full pipeline predictions on 70 labeled samples...]")
    y_full = [full_pipeline_predict(r[0], r[2], r[3], r[4], r[5]) for r in TEST_SET]
    m_full = print_report("FULL PIPELINE  (Stage1 + Stage2 Binoculars + Stage3-ready)", y_true, y_full)
    print_confusion(y_true, y_full)

    # ── Ablation 1: Stage 1 only ──
    y_s1 = [stage1_only_predict(r[0], r[2], r[3], r[4], r[5]) for r in TEST_SET]
    m_s1 = print_report("ABLATION — Stage 1 Only  (Profile + Heuristics, no Binoculars)", y_true, y_s1)

    # ── Ablation 2: Stage 2 only (no profile) ──
    y_s2 = [stage2_only_predict(r[0], r[2], r[3], r[4], r[5]) for r in TEST_SET]
    m_s2 = print_report("ABLATION — Stage 2 Only  (Binoculars + Content, no Profile)", y_true, y_s2)

    # ── Ablation 3: No Binoculars (heuristic-only Stage 2) ──
    y_nob = [no_binoculars_predict(r[0], r[2], r[3], r[4], r[5]) for r in TEST_SET]
    m_nob = print_report("ABLATION — No Binoculars (Keyword-heuristic fallback only)", y_true, y_nob)

    # ── Baselines ──
    y_kw   = [baseline_keyword_only(r[2]) for r in TEST_SET]
    y_allh = [baseline_all_human(r[2])    for r in TEST_SET]
    m_kw   = print_report("BASELINE — Keyword-only Classifier", y_true, y_kw)
    m_allh = print_report("BASELINE — Predict-all-HUMAN (majority)", y_true, y_allh)

    # ── Summary Table ──
    print(f"\n{'='*62}")
    print(f"  SUMMARY COMPARISON TABLE")
    print(f"{'='*62}")
    print(f"  {'System':<42} {'Acc':>5} {'MacroF1':>8}")
    print(f"  {'-'*58}")
    rows = [
        ("Full Pipeline (Stage1+2+3-ready)",         m_full),
        ("Ablation: Stage 1 Only",                   m_s1),
        ("Ablation: Stage 2 Only",                   m_s2),
        ("Ablation: No Binoculars (heuristic only)", m_nob),
        ("Baseline: Keyword Classifier",             m_kw),
        ("Baseline: Predict All HUMAN",              m_allh),
    ]
    for name, m in rows:
        print(f"  {name:<42} {m['accuracy']*100:>4.1f}% {m['macro_f1']*100:>7.1f}%")
    print()
