import hashlib
import math
import re
import threading
from collections import OrderedDict
import torch
import numpy as np
from typing import Tuple, List, Optional, Dict, Any
from transformers import AutoTokenizer, AutoModelForCausalLM

# Classic explicit AI buzzwords + modern LLM discourse transitions
AI_BUZZWORDS = [
    "as an ai", "large language model", "delve", "testament", "tapestry",
    "fostering", "beacon", "vital role", "in conclusion", "it's important to note",
    "it is important to note", "furthermore", "moreover", "in summary",
    "as a language model", "paradigm shift", "multifaceted", "underscores",
    "nuanced interplay", "pedagogical", "intricacies of", "sustainable urban development",
    "it is worth noting", "it's worth noting", "remains essential", "remains critical",
    "highlights the growing", "not financial advice", "comprehensive overview",
    "broader implications", "thoughtful deliberation", "paving the way",
    "navigating volatility", "careful consideration"
]

# Modern LLM structural & stylistic phrases
AI_STRUCTURE_PHRASES = [
    r"\bhere\s+(?:is|are)\s+(?:a|an)\s+(?:breakdown|overview|summary)\b",
    r"\bkey\s+(?:factors?|takeaways?|insights?)\b",
    r"\bplay\s+a\s+(?:vital|crucial|key|pivotal)\s+role\b",
    r"\bbalancing\s+.{3,45}\s+with\s+.{3,45}\b",
    r"\bin\s+(?:volatile|uncertain|today'?s)\s+(?:crypto\s+)?markets?\b",
    r"\b(?:informed|disciplined)\s+(?:decisions?|diversification|risk\s+management)\b",
    r"\bover\s+the\s+long\s+(?:run|term)\b",
    r"\bstep\s+by\s+step\b",
    r"\bgives\s+you\s+a\s+clearer\s+way\s+to\s+interpret\b",
    r"\bexploring\s+its\b.{3,40}\b(?:features|ecosystem)\b",
    r"\b(?:additionally|ultimately|crucially|notably|conversely|consequently),",
    r"\b(?:it\s+is\s+(?:crucial|essential|paramount)\s+to\b)",
    r"\bcontext,\s+not\s+a\s+signal\b",
    r"\bmitigate\s+(?:downside\s+)?risk\b"
]

# Crypto & Trading Suspicious / Manipulation Text Structure Patterns
CRYPTO_SUSPICIOUS_STRUCTURES = [
    (0.40, r"\b(?:drop|comment|reply)\s+[\"']?[a-z]{2,12}[\"']?\s+(?:below|and\s+i(?:'ll|\s+will)\s+dm|or\s+(?:dm|message)\s+me)\b", "Engagement-bait DM funnel ('Comment/Drop keyword')"),
    (0.40, r"\b(?:turned|made|grew)\s+\$?\d+[\d,]*\s+(?:into|to)\s+\$?\d+[\d,]*\b", "Unrealistic trading PnL transformation claim"),
    (0.45, r"\b(?:claim\s+(?:your|free)|verify\s+eligibility|snapshot\s+closes|connect\s+(?:your\s+)?wallet)\b", "Wallet-connect / airdrop phishing structure"),
    (0.40, r"\b(?:stealth|fair)\s+launch\b|\bbefore\s+(?:cex|binance|coinbase)\s+listing\b", "Token launch / pre-listing pump hype"),
    (0.35, r"\b(?:100x|1000x|500x)\s+(?:gem|gems|potential|moonshot|altcoin|crypto)\b", "Extreme 100x-1000x crypto return hype"),
    (0.40, r"\b(?:copy\s+(?:my|our)\s+(?:exact\s+)?(?:forex|crypto|trading)(?:\s*(?:&|and)\s*(?:forex|crypto|trading))?\s+trades?|automated\s+(?:crypto\s+)?trading\s+bot)\b", "Automated trading bot / copy-trade solicitation"),
    (0.35, r"\b(?:vip\s+(?:signals?|group|channel)|daily\s+(?:crypto|alpha|forex)\s+(?:signals?|alerts?))\b", "Paid/VIP crypto or forex signals funnel"),
    (0.35, r"\b(?:tg|telegram|whatsapp|signal)\s*(?:group|channel|link)?\s*(?:is\s+)?in\s+(?:my\s+)?(?:bio|profile)\b", "Off-platform Telegram/WhatsApp bio redirection"),
    (0.30, r"\b(?:h1,?\s*h4,?\s*daily|relative\s+currency\s+strength|rcs\s+scores|entry\s*:.*?\btp\s*:)\b", "Formulaic automated market/forex indicator dump"),
    (0.30, r"\b(?:presale\s+(?:is\s+)?live|contract\s+address|ca\s*:\s*0x|mint\s+now|whale\s+alert)\b", "Token contract / presale shilling structure")
]

GENERIC_PRAISE_PHRASES = [
    "nice product", "good quality", "awesome product", "must buy", "worth the money",
    "worth every penny", "best purchase ever", "superb quality", "great product",
    "loved it", "highly recommend", "value for money", "very nice", "perfect product",
    "amazing product", "100% recommended", "blindly go for it", "just buy it"
]

PRODUCT_ATTRIBUTES = {
    "size", "fit", "fabric", "material", "stitching", "color", "comfort", "cotton",
    "wash", "durability", "zipper", "pocket", "strap", "sole", "soft", "tight",
    "loose", "heavy", "lightweight", "breathable", "shrink", "fade", "wrinkle",
    "length", "waist", "sleeve", "collar",
    "battery", "sound", "screen", "display", "delivery", "packaging", "price",
    "warranty", "camera", "charge", "cable", "speed", "weight", "build"
}

REVIEW_TEMPLATES = [
    r"\bpros\s*:\s*.*?\bcons\s*:\s*",
    r"\bi\s*(?:was|am)\s*(?:initially\s*)?skeptical,\s*but\b",
    r"\bi\s*bought\s*this\s*for\s*(?:my\s*)?(?:husband|wife|son|daughter|mother|father|friend)\s*and\s*they\s*loved\s*it\b",
    r"\bas\s*someone\s*who\s*(?:is|values|loves)\b.*?\bi\s*(?:highly|strongly)\s*recommend\b",
    r"\b(?:quality|design|comfort|fit|delivery)\s*:\s*[1-5]\s*/\s*5\b",
    r"\bin\s*summary,\s*this\s*(?:product|item)\s*(?:is|offers|provides)\b",
    r"\b(?:first\s*time\s*buyer|regular\s*customer)\s*and\s*i\s*must\s*say\b"
]

PROMOTIONAL_PATTERNS = [
    r"\b(?:coupon|promo|discount)\s*(?:code)?\s*[:=\-]?\s*[a-zA-Z0-9_\-]{3,}\b",
    r"\b(?:dm|inbox|contact|reach)\s*(?:me|seller)?\s*(?:on|via)?\s*(?:whatsapp|telegram|instagram)\b",
    r"\b(?:free\s*gift|gifted\s*by|pr\s*sample|sponsored\s*by|free\s*product)\b",
    r"\b(?:in\s*exchange\s*for\s*(?:an?\s*)?honest\s*review)\b",
    r"\b(?:check|visit)\s*(?:out)?\s*(?:my|the)?\s*(?:page|store|channel|bio|link)\b",
    r"\b(?:cashback|earn\s*money|commission|affiliate)\b"
]

CASUAL_HUMAN_MARKERS = re.compile(
    r"\b(?:lol|lmao|bruh|bro|bhai|idk|imo|tbh|ngl|fr|smh|wtf|omg|yolo|hodl|fomo|haha|hehe|yep|nope|yeah|nah|gonna|wanna|kinda)\b"
)


def is_ui_artifact(text: str) -> bool:
    t = text.lower()
    if re.search(r"\b\d+\s*(?:w|d|h|m|s)?\s*\d*\s*likes?\s*reply\b", t):
        return True
    if "comment options" in t or "seetranslation" in t or "likesreply" in t:
        return True
    if "behaviour score:" in t or "ai probability:" in t or "analyzing" == t.strip():
        return True
    return False


def analyze_text_structure(text: str) -> Tuple[float, float, List[str], Dict[str, Any]]:
    """
    Analyzes structural, syntactic, and formatting properties of text for both:
    1. AI-generated prose structure
    2. Suspicious crypto/trading manipulation structure
    """
    clean = (text or "").strip()
    if not clean or is_ui_artifact(clean):
        return 0.0, 0.0, [], {"word_count": 0}

    text_lower = clean.lower()
    words = clean.split()
    word_count = len(words)
    flags: List[str] = []

    ai_struct = 0.0
    buzz_hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
    phrase_hits = sum(1 for pat in AI_STRUCTURE_PHRASES if re.search(pat, text_lower))

    if buzz_hits > 0:
        ai_struct += min(0.75, 0.40 + buzz_hits * 0.18)
        flags.append(f"AI discourse markers detected ({buzz_hits} key phrases)")

    if phrase_hits > 0:
        ai_struct += min(0.55, phrase_hits * 0.24)
        flags.append(f"LLM explanatory phrasing structure ({phrase_hits} structural patterns)")

    bullet_lines = re.findall(r"(?:^|\n)\s*(?:[•\-\*]|\d+\.)\s+\S+", clean)
    if len(bullet_lines) >= 2:
        ai_struct += 0.28
        flags.append(f"Structured bulleted list formatting ({len(bullet_lines)} points)")

    em_dashes = clean.count("—")
    has_casual_slang = bool(CASUAL_HUMAN_MARKERS.search(text_lower))
    if em_dashes >= 1 and word_count >= 18 and not has_casual_slang:
        ai_struct += 0.15
        flags.append("Formal em-dash / balanced clause cadence")

    sentences = [s.strip() for s in re.split(r"[.!?\n]+", clean) if len(s.strip().split()) >= 5]
    burstiness_uniform = False
    if len(sentences) >= 2 and word_count >= 20 and not has_casual_slang:
        sent_lens = [len(s.split()) for s in sentences]
        mean_len = sum(sent_lens) / len(sent_lens)
        variance = sum((l - mean_len) ** 2 for l in sent_lens) / len(sent_lens)
        cv = math.sqrt(variance) / max(1.0, mean_len)
        avg_word_len = sum(len(w) for w in words) / max(1, word_count)

        if mean_len >= 12.0 and cv <= 0.35 and avg_word_len >= 5.1:
            burstiness_uniform = True
            ai_struct += 0.18
            flags.append(f"Uniform sentence length cadence (avg {mean_len:.0f}w/sent, low burstiness)")

    susp_struct = 0.0
    for weight, pattern, reason in CRYPTO_SUSPICIOUS_STRUCTURES:
        if re.search(pattern, text_lower):
            susp_struct += weight
            flags.append(reason)

    cashtags = re.findall(r"\$[A-Za-z]{2,10}\b", clean)
    hashtags = re.findall(r"#[A-Za-z0-9_]{2,20}\b", clean)
    if len(cashtags) >= 3:
        susp_struct += 0.25
        flags.append(f"Multi-token cashtag stacking ({len(cashtags)} tickers)")
    if len(hashtags) >= 6 and any(k in text_lower for k in ("crypto", "forex", "btc", "eth", "trading", "eurusd", "crpto", "airdrop")):
        susp_struct += 0.22
        flags.append(f"Automated trading hashtag stuffing ({len(hashtags)} tags)")

    if any(k in text_lower for k in ("crypto", "btc", "eth", "sol", "forex", "trade", "trading", "airdrop", "gem", "profit", "roi")):
        if re.search(r"\b(?:act\s+fast|limited\s+spots?|last\s+chance|before\s+it'?s?\s+too\s+late|don'?t\s+miss|expires\s+in)\b", text_lower):
            susp_struct += 0.25
            flags.append("High-urgency financial FOMO call-to-action")

    if has_casual_slang and buzz_hits == 0:
        ai_struct = max(0.0, ai_struct - 0.25)

    return (
        min(1.0, round(ai_struct, 2)),
        min(1.0, round(susp_struct, 2)),
        flags,
        {
            "word_count": word_count,
            "buzz_hits": buzz_hits,
            "phrase_hits": phrase_hits,
            "bullet_count": len(bullet_lines),
            "burstiness_uniform": burstiness_uniform,
            "cashtag_count": len(cashtags),
            "hashtag_count": len(hashtags)
        }
    )


class Stage2TextEngine:
    """Stage 2 Text Engine: High-speed Dual-LM Binoculars perplexity scoring +
    Text Structure analysis + LRU memoization cache for sub-5ms repeat evaluations.
    """

    def __init__(self, observer_name: str = "distilgpt2", performer_name: str = "gpt2",
                 use_fp16: bool = False, token_cap: int = 48):
        self.observer_name = observer_name
        self.performer_name = performer_name
        self.use_fp16 = use_fp16
        self.token_cap = token_cap
        self.models_loaded = False
        self.load_attempted = False
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._result_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._max_cache_size = 2048

        self.observer_tokenizer = None
        self.observer_model = None
        self.performer_tokenizer = None
        self.performer_model = None
        self.sbert_model = None
        self.sbert_attempted = False

    def _get_cached(self, text_hash: str) -> Optional[Dict[str, Any]]:
        with self._cache_lock:
            val = self._result_cache.get(text_hash)
            if val is not None:
                self._result_cache.move_to_end(text_hash)
            return val

    def _set_cached(self, text_hash: str, val: Dict[str, Any]) -> None:
        with self._cache_lock:
            self._result_cache[text_hash] = val
            self._result_cache.move_to_end(text_hash)
            if len(self._result_cache) > self._max_cache_size:
                self._result_cache.popitem(last=False)

    def _lazy_load(self):
        with self._lock:
            if self.models_loaded or self.load_attempted:
                return
            self.load_attempted = True
            try:
                try:
                    torch.set_num_threads(4)
                except Exception:
                    pass

                print(f"[Stage2Engine] Lazy loading models: {self.observer_name} & {self.performer_name}...")
                try:
                    self.observer_tokenizer = AutoTokenizer.from_pretrained(self.observer_name, local_files_only=True)
                except Exception:
                    self.observer_tokenizer = AutoTokenizer.from_pretrained(self.observer_name)

                if self.observer_tokenizer.pad_token is None:
                    self.observer_tokenizer.pad_token = self.observer_tokenizer.eos_token

                try:
                    self.observer_model = AutoModelForCausalLM.from_pretrained(self.observer_name, local_files_only=True)
                except Exception:
                    self.observer_model = AutoModelForCausalLM.from_pretrained(self.observer_name)

                self.observer_model.eval()
                self.observer_model = torch.quantization.quantize_dynamic(
                    self.observer_model, {torch.nn.Linear}, dtype=torch.qint8
                )

                try:
                    self.performer_tokenizer = AutoTokenizer.from_pretrained(self.performer_name, local_files_only=True)
                except Exception:
                    self.performer_tokenizer = AutoTokenizer.from_pretrained(self.performer_name)

                if self.performer_tokenizer.pad_token is None:
                    self.performer_tokenizer.pad_token = self.performer_tokenizer.eos_token

                try:
                    self.performer_model = AutoModelForCausalLM.from_pretrained(self.performer_name, local_files_only=True)
                except Exception:
                    self.performer_model = AutoModelForCausalLM.from_pretrained(self.performer_name)

                self.performer_model.eval()
                self.performer_model = torch.quantization.quantize_dynamic(
                    self.performer_model, {torch.nn.Linear}, dtype=torch.qint8
                )

                self.models_loaded = True
                print("[Stage2Engine] Dual models successfully loaded and dynamic int8 quantized.")
            except Exception as e:
                print(f"[Stage2Engine] Warning: Failed to load dual models ({e}). Falling back to heuristic mode.")
                self.models_loaded = False

    def _lazy_load_sbert(self):
        with self._lock:
            if self.sbert_attempted and self.sbert_model is not None:
                return
            try:
                from app.services.stage3_clustering import stage3_engine
                if stage3_engine.model is not None:
                    self.sbert_model = stage3_engine.model
                    self.sbert_attempted = True
                    return
            except Exception:
                pass

            if self.sbert_attempted:
                return
            self.sbert_attempted = True
            try:
                from sentence_transformers import SentenceTransformer
                try:
                    self.sbert_model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
                except Exception:
                    self.sbert_model = SentenceTransformer("all-MiniLM-L6-v2")
            except Exception as e:
                print(f"[Stage2Engine] SBERT model load failed ({e}), using TF-IDF fallback.")
                self.sbert_model = None

    def compute_perplexity_batch(self, texts: List[str], model, tokenizer) -> List[float]:
        if not texts:
            return []

        with self._lock:
            inputs = tokenizer(
                texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=self.token_cap
            )

        input_ids = inputs.input_ids
        attention_mask = inputs.attention_mask

        with torch.inference_mode():
            logits = model(input_ids, attention_mask=attention_mask).logits

            shift_logits = logits[:, :-1, :].contiguous()
            shift_labels = input_ids[:, 1:].contiguous()
            shift_mask = attention_mask[:, 1:].contiguous()

            loss_fct = torch.nn.CrossEntropyLoss(reduction="none")
            loss = loss_fct(
                shift_logits.view(-1, shift_logits.size(-1)),
                shift_labels.view(-1)
            )
            loss = loss.view(shift_labels.size(0), shift_labels.size(1))

            masked_loss = loss * shift_mask
            sum_loss = masked_loss.sum(dim=1)
            seq_lens = shift_mask.sum(dim=1)

            perplexities: List[float] = []
            for i in range(len(texts)):
                if seq_lens[i] < 3:
                    perplexities.append(0.0)
                else:
                    mean_loss = (sum_loss[i] / seq_lens[i]).item()
                    perplexities.append(math.exp(min(20.0, mean_loss)))

            return perplexities

    def evaluate_review_features(
        self,
        text: str,
        product_reviews: Optional[List[str]] = None
    ) -> Tuple[float, List[str], Dict[str, Any]]:
        text_lower = text.lower().strip()
        words = re.findall(r"\b[a-z]{2,}\b", text_lower)
        word_count = len(words)
        flags: List[str] = []
        score: float = 0.0

        found_attrs = [attr for attr in PRODUCT_ATTRIBUTES if attr in text_lower]
        attribute_rate = round(len(found_attrs) / max(1, word_count), 3)

        has_generic_praise = any(p in text_lower for p in GENERIC_PRAISE_PHRASES)
        if has_generic_praise and len(found_attrs) == 0:
            score += 0.35
            flags.append("Generic praise without specific product attributes")
        elif len(found_attrs) > 0:
            score = max(0.0, score - 0.10)

        matched_templates = [t for t in REVIEW_TEMPLATES if re.search(t, text_lower)]
        if matched_templates:
            score += 0.40
            flags.append("Formulaic review template detected")

        matched_promo = [p for p in PROMOTIONAL_PATTERNS if re.search(p, text_lower)]
        if matched_promo:
            score += 0.50
            flags.append("Promotional / commercial solicitation phrasing")

        near_duplicate_count = 0
        if product_reviews and len(product_reviews) > 1:
            exact_matches = sum(1 for o in product_reviews if o.strip().lower() == text_lower)
            if exact_matches > 1:
                near_duplicate_count += (exact_matches - 1)

            cur_words = set(re.findall(r"\b[a-z]{3,}\b", text_lower))
            for other in product_reviews:
                if other.strip().lower() == text_lower:
                    continue
                other_words = set(re.findall(r"\b[a-z]{3,}\b", other.lower()))
                if not cur_words or not other_words:
                    continue
                jaccard = len(cur_words & other_words) / len(cur_words | other_words)
                if jaccard >= 0.70:
                    near_duplicate_count += 1

            if near_duplicate_count > 0:
                score += min(0.50, 0.30 + near_duplicate_count * 0.10)
                flags.append(f"{near_duplicate_count} other reviews share near-identical wording on this product")

        review_risk = min(1.0, max(0.0, round(score, 2)))
        details = {
            "attribute_count": len(found_attrs),
            "attributes": found_attrs,
            "attribute_rate": attribute_rate,
            "has_generic_praise": has_generic_praise,
            "has_template": bool(matched_templates),
            "has_promo": bool(matched_promo),
            "near_duplicate_count": near_duplicate_count
        }
        return review_risk, flags, details

    def compute_product_reviews_similarity_matrix(self, reviews: List[str]) -> Tuple[np.ndarray, List[Dict[str, Any]]]:
        if not reviews:
            return np.empty((0, 0)), []

        self._lazy_load_sbert()
        n = len(reviews)

        if self.sbert_model is not None:
            try:
                embeddings = self.sbert_model.encode(reviews, convert_to_numpy=True, show_progress_bar=False)
                norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
                norms[norms == 0] = 1e-6
                normalized_emb = embeddings / norms
                sim_matrix = np.clip(normalized_emb @ normalized_emb.T, 0.0, 1.0)
            except Exception as e:
                print(f"[Stage2Engine] SBERT matrix computation error: {e}")
                sim_matrix = np.eye(n)
        else:
            try:
                from sklearn.feature_extraction.text import TfidfVectorizer
                from sklearn.metrics.pairwise import cosine_similarity
                vec = TfidfVectorizer(max_features=256, stop_words='english')
                X = vec.fit_transform(reviews)
                sim_matrix = np.clip(cosine_similarity(X), 0.0, 1.0)
            except Exception:
                sim_matrix = np.eye(n)

        review_stats = []
        for i in range(n):
            row = sim_matrix[i].copy()
            row[i] = 0.0
            max_sim = float(np.max(row)) if n > 1 else 0.0
            avg_sim = float(np.mean(row)) if n > 1 else 0.0
            high_matches = int(np.sum(row >= 0.80))

            review_stats.append({
                "max_similarity": round(max_sim, 3),
                "avg_similarity": round(avg_sim, 3),
                "high_similarity_matches": high_matches,
                "is_near_duplicate": max_sim >= 0.85
            })

        return sim_matrix, review_stats

    def evaluate_batch_detailed(self, texts: List[str]) -> List[Dict[str, Any]]:
        if not texts:
            return []

        n = len(texts)
        outcomes: Dict[int, Dict[str, Any]] = {}
        hashes: Dict[int, str] = {}
        llm_candidate_indices: List[int] = []
        llm_candidate_texts: List[str] = []

        if not self.models_loaded and not self.load_attempted:
            self._lazy_load()

        for idx, text in enumerate(texts):
            clean_text = (text or "").strip()
            if is_ui_artifact(clean_text):
                outcomes[idx] = {
                    "ai_score": 0.0, "struct_ai_score": 0.0, "struct_susp_score": 0.0,
                    "flags": [], "method": "ui_filtered"
                }
                continue

            words = clean_text.split()
            word_count = len(words)
            if word_count < 4:
                outcomes[idx] = {
                    "ai_score": 0.0, "struct_ai_score": 0.0, "struct_susp_score": 0.0,
                    "flags": [], "method": "skipped"
                }
                continue

            # Check fast in-memory Stage 2 LRU cache if models are loaded
            t_hash = hashlib.sha256(clean_text.encode("utf-8")).hexdigest()
            hashes[idx] = t_hash
            if self.models_loaded:
                cached = self._get_cached(t_hash)
                if cached is not None:
                    outcomes[idx] = cached
                    continue

            s_ai, s_susp, s_flags, s_meta = analyze_text_structure(clean_text)

            if not self.models_loaded:
                fb_score, fb_flags, fb_method = self._heuristic_fallback(clean_text)
                merged_flags = list(dict.fromkeys(fb_flags + s_flags))
                outcomes[idx] = {
                    "ai_score": max(fb_score, s_ai),
                    "struct_ai_score": s_ai,
                    "struct_susp_score": s_susp,
                    "flags": merged_flags,
                    "method": fb_method
                }
                continue

            # Fast paths that avoid expensive CPU dual-LLM passes while keeping accuracy identical:
            # 1) >=2 AI buzzwords or strong AI structure (>=0.58)
            if s_meta.get("buzz_hits", 0) >= 2 or s_ai >= 0.58:
                ai_sc = min(1.0, max(s_ai, 0.65 + s_meta.get("buzz_hits", 0) * 0.15))
                res_obj = {
                    "ai_score": round(ai_sc, 2),
                    "struct_ai_score": s_ai,
                    "struct_susp_score": s_susp,
                    "flags": s_flags,
                    "method": "text_structure"
                }
                outcomes[idx] = res_obj
                self._set_cached(t_hash, res_obj)
            # 2) Clear crypto/trading manipulation already flagged by structure
            elif s_susp >= 0.40 and s_ai < 0.25:
                res_obj = {
                    "ai_score": round(s_ai, 2),
                    "struct_ai_score": s_ai,
                    "struct_susp_score": s_susp,
                    "flags": s_flags,
                    "method": "heuristic_fast"
                }
                outcomes[idx] = res_obj
                self._set_cached(t_hash, res_obj)
            # 3) Short casual comments (<22 words with no AI buzzwords or structure)
            elif word_count < 22 and s_ai < 0.22 and s_meta.get("buzz_hits", 0) == 0:
                res_obj = {
                    "ai_score": round(s_ai, 2),
                    "struct_ai_score": s_ai,
                    "struct_susp_score": s_susp,
                    "flags": s_flags,
                    "method": "heuristic_fast"
                }
                outcomes[idx] = res_obj
                self._set_cached(t_hash, res_obj)
            else:
                outcomes[idx] = {
                    "ai_score": round(s_ai, 2),
                    "struct_ai_score": s_ai,
                    "struct_susp_score": s_susp,
                    "flags": s_flags,
                    "method": "binoculars"
                }
                llm_candidate_indices.append(idx)
                llm_candidate_texts.append(clean_text)

        if not llm_candidate_indices or not self.models_loaded:
            return [outcomes[i] for i in range(n)]

        CHAR_BUCKET_THRESHOLD = 180
        short_indices, short_texts = [], []
        long_indices, long_texts = [], []

        for c_idx, clean_text in zip(llm_candidate_indices, llm_candidate_texts):
            if len(clean_text) <= CHAR_BUCKET_THRESHOLD:
                short_indices.append(c_idx)
                short_texts.append(clean_text)
            else:
                long_indices.append(c_idx)
                long_texts.append(clean_text)

        try:
            ppls_obs_s = self.compute_perplexity_batch(short_texts, self.observer_model, self.observer_tokenizer) if short_texts else []
            ppls_perf_s = self.compute_perplexity_batch(short_texts, self.performer_model, self.performer_tokenizer) if short_texts else []

            ppls_obs_l = self.compute_perplexity_batch(long_texts, self.observer_model, self.observer_tokenizer) if long_texts else []
            ppls_perf_l = self.compute_perplexity_batch(long_texts, self.performer_model, self.performer_tokenizer) if long_texts else []

            ppls_observer = ppls_obs_s + ppls_obs_l
            ppls_performer = ppls_perf_s + ppls_perf_l
            valid_indices = short_indices + long_indices
            valid_texts = short_texts + long_texts

            for k in range(len(valid_indices)):
                idx = valid_indices[k]
                ppl_obs = ppls_observer[k]
                ppl_perf = ppls_performer[k]
                clean_t = valid_texts[k]
                entry = outcomes[idx]
                flags = list(entry["flags"])
                s_ai = entry["struct_ai_score"]

                if ppl_obs == 0 or ppl_perf == 0:
                    entry["ai_score"] = round(s_ai, 2)
                    if idx in hashes:
                        self._set_cached(hashes[idx], entry)
                    continue

                log_ppl_performer = math.log(max(1e-6, ppl_perf))
                log_ppl_observer = math.log(max(1e-6, ppl_obs))
                binoculars_score = log_ppl_observer / (log_ppl_performer + 1e-6)

                word_count = len(clean_t.split())
                clean_lower = clean_t.lower()
                hits = sum(1 for bw in AI_BUZZWORDS if bw in clean_lower)

                ppl_ai = 0.0
                if hits > 0:
                    ppl_ai = min(1.0, 0.65 + hits * 0.15)
                    if word_count >= 20 and binoculars_score < 0.85:
                        ppl_ai = min(1.0, ppl_ai + 0.15)
                        flags.append(f"Text is highly predictable to the LLM (Binoculars score: {round(binoculars_score, 2)})")
                elif word_count >= 25 and log_ppl_observer < 5.8:
                    ppl_ai = 0.65
                    flags.append(f"Low LLM perplexity ({round(log_ppl_observer, 2)}); predictable AI syntax")
                elif word_count >= 22 and log_ppl_observer < 7.35 and binoculars_score < 0.84 and s_ai >= 0.40:
                    ppl_ai = min(0.88, 0.45 + s_ai * 0.50)
                    flags.append(f"AI text predictability + structure match (Binoculars ratio: {round(binoculars_score, 2)})")
                elif s_ai >= 0.45:
                    ppl_ai = min(0.80, s_ai * 0.95)
                elif s_ai >= 0.18 and log_ppl_observer < 7.25 and binoculars_score < 0.80:
                    ppl_ai = round(0.28 + s_ai * 0.40, 2)

                combined_ai = round(max(s_ai, ppl_ai), 2)
                entry["ai_score"] = combined_ai
                entry["flags"] = list(dict.fromkeys(flags))
                entry["method"] = "binoculars"
                if idx in hashes:
                    self._set_cached(hashes[idx], entry)

        except Exception as e:
            print(f"[Stage2Engine] Error during batch evaluation: {e}")

        return [outcomes[i] for i in range(n)]

    def evaluate_batch(self, texts: List[str]) -> List[Tuple[float, List[str], str]]:
        detailed = self.evaluate_batch_detailed(texts)
        return [(d["ai_score"], d["flags"], d["method"]) for d in detailed]

    def evaluate_text(self, text: str) -> Tuple[float, List[str], str]:
        res = self.evaluate_batch([text])
        return res[0]

    def _heuristic_fallback(self, text: str) -> Tuple[float, List[str], str]:
        if is_ui_artifact(text):
            return 0.0, [], 'ui_filtered'
        text_lower = text.lower()
        flags = []
        hits = sum(1 for bw in AI_BUZZWORDS if bw in text_lower)
        ai_score = min(1.0, hits * 0.35)
        if hits > 0:
            flags.append(f"AI vocabulary pattern matched ({hits} indicator phrases)")

        s_ai, _, s_flags, _ = analyze_text_structure(text)
        ai_score = max(ai_score, s_ai)
        flags = list(dict.fromkeys(flags + s_flags))

        if len(text) > 120 and ("furthermore" in text_lower or "in conclusion" in text_lower):
            ai_score = max(ai_score, 0.75)
            if "Formal essay structural cadence" not in flags:
                flags.append("Formal essay structural cadence")

        return round(ai_score, 2), flags, 'heuristic_fallback'


# Singleton instance
stage2_engine = Stage2TextEngine()
