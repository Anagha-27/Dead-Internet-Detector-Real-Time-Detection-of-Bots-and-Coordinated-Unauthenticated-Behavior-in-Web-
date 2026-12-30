import hashlib
import math
import logging
import threading
from collections import deque, OrderedDict
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
import numpy as np

# Configure logging
logger = logging.getLogger("stage3_clustering")

# In-memory storage for completed Stage 3 cluster results (keyed by item_id)
CLUSTER_RESULTS_CACHE: Dict[str, Dict[str, Any]] = {}

# ── Curated SBERT Semantic Prototype Banks ───────────────────────────────────

AI_STRUCTURE_PROTOTYPES = [
    "As an AI language model, it is important to note that the multifaceted implications of this topic deserve careful consideration.",
    "In conclusion, this paradigm shift underscores the vital role of sustainable innovation and balanced governance across all stakeholders.",
    "Furthermore, delving into the intricacies of macroeconomic dynamics reveals a delicate balance between liquidity and inflation containment.",
    "Here is a breakdown of the key factors shaping the market today: institutional inflows provide stability while disciplined risk management remains essential.",
    "Ultimately, understanding how decentralized liquidity pools operate helps market participants make more informed, disciplined decisions over the long run.",
    "Bitcoin's recent consolidation around key support levels highlights the growing maturity of institutional adoption amid broader macroeconomic headwinds.",
    "Exploring its Layer 2 blockchain features and ecosystem, this project demonstrates significant advancements in scalability and decentralized finance.",
    "Reading market structure step by step gives you a clearer way to interpret what price is doing without treating any single indicator as a guarantee.",
    "That is an insightful perspective! Balancing risk and reward in volatile market conditions requires thoughtful deliberation and systematic oversight.",
    "Moreover, the intersection of artificial intelligence and blockchain technology serves as a testament to our collective capacity for digital transformation.",
    "In summary, organizations and investors should carefully evaluate the full spectrum of risk factors before making significant allocation decisions.",
    "Notably, this comprehensive overview illustrates how emerging technologies continue to foster efficiency, resilience, and long-term value creation."
]

CRYPTO_SUSPICIOUS_PROTOTYPES = [
    "DM me on Telegram or WhatsApp for daily crypto trading signals and guaranteed 300% profits.",
    "Free crypto airdrop reward! Connect your wallet now to verify eligibility before the snapshot closes.",
    "Check my bio link for 100x crypto gems and exclusive VIP trading alpha before the next bull run.",
    "I turned $500 into $18,000 this week using this automated crypto trading bot. Drop INFO below and I will DM you.",
    "Copy my exact forex and crypto trades for consistent weekly passive income. Comment READY to join.",
    "Whale alert: new stealth fair launch token has 1000x potential gem! Join our Telegram group before CEX listing.",
    "Guaranteed returns on Bitcoin and USDT mining! Double your capital in 24 hours, limited spots available.",
    "Funded prop firm trader account challenge passed in 2 days, stacking daily payouts with zero risk.",
    "H1 H4 Daily Relative Currency Strength RCS scores for EURUSD USDJPY GBPUSD forex signals.",
    "Claim your free ETH BTC token giveaway instantly! Send message or click link in profile before it expires.",
    "Follow me back for insider stock alerts, leverage crypto calls, and daily VIP signals channel.",
    "Use referral promo code now for bonus deposit and 50x leverage trading rewards on our platform.",
    "Treat support and resistance as zones and join our trading plan academy for live XAUUSD forex signals.",
    "Buy presale now! Contract address live on Solana, 100x moonshot gem selling out fast don't miss out!"
]

ORGANIC_HUMAN_PROTOTYPES = [
    "My portfolio is down 30% this year and I am still holding without panic selling.",
    "Just moved my Bitcoin off the exchange to cold storage hardware wallet, network fees were super low today.",
    "Why did Ethereum dump right after I opened a position lol classic bad timing.",
    "Wait this is actually a really good point I had not considered before, thanks for explaining.",
    "Anyone else having audio sync issues around the four minute mark or is my player lagging?",
    "Tried making this recipe over the weekend and my oven ran hot, crust got dark but inside was good.",
    "The cotton t-shirt fits nicely and the fabric feels soft after washing.",
    "Has anyone tried running the latest patch on Linux yet? Getting random stutters on my setup.",
    "Dogecoin is the people's crypto, still remember buying my first few coins back in 2017.",
    "Regrettably my third-quarter red candles cannot be claimed as a dependent on taxes haha.",
    "Federal regulators issued a public warning today about sophisticated phishing scams targeting startups.",
    "Can someone explain how gas fees are calculated during high network congestion? Still confused.",
    "This documentary gets a lot right about living abroad for five years.",
    "Battery life on this phone lasts two full days even with heavy screen use."
]


class Stage3ClusteringEngine:
    """
    Stage 3 Network & Semantic Clustering Engine using SBERT (all-MiniLM-L6-v2) + HDBSCAN.
    Includes fast per-text embedding LRU memoization & cached buffer matrix for low CPU latency.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", min_cluster_size: int = 2):
        self.model_name = model_name
        self.min_cluster_size = min_cluster_size
        self.model = None
        self.load_attempted = False
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()

        self._proto_cache_method: Optional[str] = None
        self._proto_ai: Optional[np.ndarray] = None
        self._proto_susp: Optional[np.ndarray] = None
        self._proto_human: Optional[np.ndarray] = None
        self._tfidf_vocab = None

        # LRU cache of normalized SBERT embeddings keyed by SHA-256 of stripped text
        self._emb_cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._max_emb_cache = 4096

        # Rolling real-time stream buffer + cached stacked numpy matrix
        self._recent_buffer: deque = deque(maxlen=400)
        self._recent_mat_cache: Optional[np.ndarray] = None
        self._next_live_cluster_id: int = 100

    def _lazy_load_sbert(self):
        with self._lock:
            if self.load_attempted:
                return
            self.load_attempted = True
            try:
                from sentence_transformers import SentenceTransformer
                logger.info(f"[Stage3Engine] Loading SBERT model: {self.model_name}...")
                try:
                    self.model = SentenceTransformer(self.model_name, local_files_only=True)
                except Exception:
                    self.model = SentenceTransformer(self.model_name)
                logger.info("[Stage3Engine] SBERT model loaded successfully.")
            except Exception as e:
                logger.warning(f"[Stage3Engine] Could not load SentenceTransformer ({e}). Falling back to TF-IDF vectorizer.")
                self.model = None

    def get_shared_sbert_model(self):
        self._lazy_load_sbert()
        return self.model

    def compute_embeddings(self, texts: List[str]) -> Tuple[np.ndarray, str]:
        """Computes normalized SBERT embeddings with fast LRU text-hash memoization."""
        self._lazy_load_sbert()
        if not texts:
            return np.empty((0, 384)), "skipped"

        if self.model is not None:
            try:
                n = len(texts)
                out = [None] * n
                uncached_indices = []
                uncached_texts = []
                uncached_hashes = []

                for i, t in enumerate(texts):
                    clean = (t or "").strip()
                    h = hashlib.sha256(clean.encode("utf-8")).hexdigest()
                    with self._cache_lock:
                        cached_vec = self._emb_cache.get(h)
                        if cached_vec is not None:
                            self._emb_cache.move_to_end(h)
                            out[i] = cached_vec
                            continue
                    uncached_indices.append(i)
                    uncached_texts.append(t)
                    uncached_hashes.append(h)

                if uncached_texts:
                    emb = self.model.encode(uncached_texts, convert_to_numpy=True, show_progress_bar=False)
                    norms = np.linalg.norm(emb, axis=1, keepdims=True)
                    norms[norms == 0] = 1e-6
                    emb = emb / norms
                    with self._cache_lock:
                        for j, idx in enumerate(uncached_indices):
                            vec = emb[j]
                            out[idx] = vec
                            h = uncached_hashes[j]
                            self._emb_cache[h] = vec
                            self._emb_cache.move_to_end(h)
                            if len(self._emb_cache) > self._max_emb_cache:
                                self._emb_cache.popitem(last=False)

                return np.vstack(out), "sbert"
            except Exception as e:
                logger.error(f"[Stage3Engine] Embedding generation error: {e}")

        try:
            from sklearn.feature_extraction.text import TfidfVectorizer
            vectorizer = TfidfVectorizer(max_features=384, stop_words='english')
            X = vectorizer.fit_transform(texts).toarray()
            norms = np.linalg.norm(X, axis=1, keepdims=True)
            norms[norms == 0] = 1e-6
            return X / norms, "tfidf_fallback"
        except Exception as e:
            logger.error(f"[Stage3Engine] Fallback TF-IDF failed ({e}), returning zero embeddings.")
            return np.zeros((len(texts), 384)), "tfidf_fallback"

    def _ensure_prototype_embeddings(self) -> str:
        self._lazy_load_sbert()
        target_method = "sbert" if self.model is not None else "tfidf_fallback"

        if self._proto_cache_method == target_method and self._proto_ai is not None:
            return target_method

        with self._lock:
            if self._proto_cache_method == target_method and self._proto_ai is not None:
                return target_method

            if self.model is not None:
                try:
                    all_protos = AI_STRUCTURE_PROTOTYPES + CRYPTO_SUSPICIOUS_PROTOTYPES + ORGANIC_HUMAN_PROTOTYPES
                    emb = self.model.encode(all_protos, convert_to_numpy=True, show_progress_bar=False)
                    norms = np.linalg.norm(emb, axis=1, keepdims=True)
                    norms[norms == 0] = 1e-6
                    emb = emb / norms

                    n_ai = len(AI_STRUCTURE_PROTOTYPES)
                    n_susp = len(CRYPTO_SUSPICIOUS_PROTOTYPES)
                    self._proto_ai = emb[:n_ai]
                    self._proto_susp = emb[n_ai:n_ai + n_susp]
                    self._proto_human = emb[n_ai + n_susp:]
                    self._proto_cache_method = "sbert"
                    return "sbert"
                except Exception as e:
                    logger.warning(f"[Stage3Engine] Prototype SBERT encoding failed: {e}")

            try:
                from sklearn.feature_extraction.text import TfidfVectorizer
                all_protos = AI_STRUCTURE_PROTOTYPES + CRYPTO_SUSPICIOUS_PROTOTYPES + ORGANIC_HUMAN_PROTOTYPES
                vec = TfidfVectorizer(max_features=384, ngram_range=(1, 2), stop_words='english')
                X = vec.fit_transform(all_protos).toarray()
                norms = np.linalg.norm(X, axis=1, keepdims=True)
                norms[norms == 0] = 1e-6
                X = X / norms
                n_ai = len(AI_STRUCTURE_PROTOTYPES)
                n_susp = len(CRYPTO_SUSPICIOUS_PROTOTYPES)
                self._tfidf_vocab = vec
                self._proto_ai = X[:n_ai]
                self._proto_susp = X[n_ai:n_ai + n_susp]
                self._proto_human = X[n_ai + n_susp:]
                self._proto_cache_method = "tfidf_fallback"
            except Exception:
                self._proto_cache_method = "none"

            return self._proto_cache_method

    def evaluate_batch_network(
        self,
        items: List[Any],
        record_to_buffer: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Real-time Stage 3 SBERT evaluation executed synchronously per batch with cached embeddings.
        """
        n = len(items)
        if n == 0:
            return []

        texts = [str(getattr(it, "text", "") or "") for it in items]
        handles = [
            str(getattr(it, "author_handle", None) or getattr(it, "username", "") or "anonymous").strip().lower()
            for it in items
        ]
        item_ids = [str(getattr(it, "id", None) or f"tmp_{i}") for i, it in enumerate(items)]
        platforms = [str(getattr(getattr(it, "platform", None), "value", getattr(it, "platform", "general"))).lower() for it in items]

        method = self._ensure_prototype_embeddings()

        # Skip SBERT encoding completely for tiny (<4 word) texts
        long_indices = [i for i, t in enumerate(texts) if len(t.strip().split()) >= 4]
        if not long_indices:
            return [{
                "similarity_score": 0.0,
                "network_cluster_sim": 0.0,
                "sbert_ai_score": 0.0,
                "sbert_crypto_susp_score": 0.0,
                "sbert_semantic_score": 0.0,
                "cluster_id": None,
                "cluster_size": None,
                "coordination_strength": None,
                "stage3_flags": [],
                "stage3_method": method
            } for _ in range(n)]

        dim = self._proto_ai.shape[1] if self._proto_ai is not None else 384
        embeddings = np.zeros((n, dim), dtype=np.float32)
        long_texts = [texts[i] for i in long_indices]

        if method == "sbert" and self.model is not None:
            long_emb, method = self.compute_embeddings(long_texts)
        elif method == "tfidf_fallback" and self._tfidf_vocab is not None:
            X = self._tfidf_vocab.transform(long_texts).toarray()
            norms = np.linalg.norm(X, axis=1, keepdims=True)
            norms[norms == 0] = 1e-6
            long_emb = X / norms
        else:
            long_emb, method = self.compute_embeddings(long_texts)

        for k, idx in enumerate(long_indices):
            embeddings[idx] = long_emb[k]

        if self._proto_ai is not None and embeddings.shape[1] == self._proto_ai.shape[1]:
            sim_ai_mat = np.clip(embeddings @ self._proto_ai.T, 0.0, 1.0)
            sim_susp_mat = np.clip(embeddings @ self._proto_susp.T, 0.0, 1.0)
            sim_hum_mat = np.clip(embeddings @ self._proto_human.T, 0.0, 1.0)
        else:
            sim_ai_mat = np.zeros((n, 1))
            sim_susp_mat = np.zeros((n, 1))
            sim_hum_mat = np.zeros((n, 1))

        intra_sim_mat = np.clip(embeddings @ embeddings.T, 0.0, 1.0)
        np.fill_diagonal(intra_sim_mat, 0.0)

        cross_max_sims = [0.0] * n
        cross_match_cluster: List[Optional[int]] = [None] * n

        with self._lock:
            buf_snapshot = list(self._recent_buffer)
            buf_mat = self._recent_mat_cache

        if buf_snapshot and buf_mat is not None and embeddings.shape[1] == buf_mat.shape[1]:
            cross_mat = np.clip(embeddings @ buf_mat.T, 0.0, 1.0)
            for i in long_indices:
                row = cross_mat[i]
                for b_idx, b_entry in enumerate(buf_snapshot):
                    if b_entry["id"] == item_ids[i]:
                        row[b_idx] = 0.0
                best_idx = int(np.argmax(row))
                best_sim = float(row[best_idx])
                if best_sim >= 0.78:
                    cross_max_sims[i] = best_sim
                    cross_match_cluster[i] = buf_snapshot[best_idx].get("cluster_id")

        batch_cluster_ids: List[Optional[int]] = [None] * n
        batch_cluster_sizes: List[Optional[int]] = [None] * n
        batch_coord_strengths: List[Optional[float]] = [None] * n

        if len(long_indices) >= 2:
            visited = set()
            for i in long_indices:
                if i in visited:
                    continue
                comp = [i]
                visited.add(i)
                queue = [i]
                sims_in_comp = []
                while queue:
                    curr = queue.pop(0)
                    for j in long_indices:
                        if j not in visited:
                            s = float(intra_sim_mat[curr, j])
                            if s >= 0.80 and (handles[curr] != handles[j] or s >= 0.94):
                                visited.add(j)
                                comp.append(j)
                                queue.append(j)
                                sims_in_comp.append(s)
                if len(comp) >= 2:
                    with self._lock:
                        cid = self._next_live_cluster_id
                        self._next_live_cluster_id += 1
                    avg_s = round(float(np.mean(sims_in_comp)) if sims_in_comp else 0.85, 3)
                    for member_idx in comp:
                        batch_cluster_ids[member_idx] = cid
                        batch_cluster_sizes[member_idx] = len(comp)
                        batch_coord_strengths[member_idx] = avg_s

        results: List[Dict[str, Any]] = []
        new_buf_entries = []

        for i in range(n):
            word_count = len(texts[i].strip().split())
            flags: List[str] = []

            if word_count < 4:
                results.append({
                    "similarity_score": 0.0,
                    "network_cluster_sim": 0.0,
                    "sbert_ai_score": 0.0,
                    "sbert_crypto_susp_score": 0.0,
                    "sbert_semantic_score": 0.0,
                    "cluster_id": None,
                    "cluster_size": None,
                    "coordination_strength": None,
                    "stage3_flags": [],
                    "stage3_method": method
                })
                continue

            ai_row = np.sort(sim_ai_mat[i])[::-1]
            susp_row = np.sort(sim_susp_mat[i])[::-1]
            hum_row = np.sort(sim_hum_mat[i])[::-1]

            ai_top = float(np.mean(ai_row[:min(2, len(ai_row))]))
            susp_top = float(np.mean(susp_row[:min(2, len(susp_row))]))
            hum_top = float(np.mean(hum_row[:min(2, len(hum_row))]))

            ai_max = float(ai_row[0])
            susp_max = float(susp_row[0])

            ai_margin = ai_top - hum_top
            susp_margin = susp_top - hum_top

            sbert_ai_score = 0.0
            if ai_max >= 0.42 and ai_margin > 0.02:
                sbert_ai_score = min(1.0, max(0.0, (ai_max - 0.35) * 1.4 + max(0.0, ai_margin) * 1.6))
            elif ai_max >= 0.56 and ai_margin > -0.03:
                sbert_ai_score = min(1.0, (ai_max - 0.45) * 1.3)

            sbert_crypto_susp = 0.0
            if susp_max >= 0.40 and susp_margin > 0.02:
                sbert_crypto_susp = min(1.0, max(0.0, (susp_max - 0.32) * 1.5 + max(0.0, susp_margin) * 1.8))
            elif susp_max >= 0.55 and susp_margin > -0.02:
                sbert_crypto_susp = min(1.0, (susp_max - 0.45) * 1.35)

            intra_max = float(np.max(intra_sim_mat[i])) if n > 1 else 0.0
            net_sim = max(intra_max, cross_max_sims[i])

            network_cluster_sim = 0.0
            if net_sim >= 0.78:
                network_cluster_sim = round(min(1.0, net_sim), 2)
            elif net_sim >= 0.62:
                network_cluster_sim = round((net_sim - 0.50) * 1.2, 2)

            cid = batch_cluster_ids[i]
            csize = batch_cluster_sizes[i]
            cstrength = batch_coord_strengths[i]

            if cid is None and cross_max_sims[i] >= 0.82:
                cid = cross_match_cluster[i]
                if cid is None:
                    with self._lock:
                        cid = self._next_live_cluster_id
                        self._next_live_cluster_id += 1
                csize = 2
                cstrength = round(cross_max_sims[i], 3)

            if network_cluster_sim >= 0.75:
                flags.append(f"Stage 3 SBERT detected high semantic repetition across posts (sim: {round(net_sim, 2)})")
            if sbert_crypto_susp >= 0.40:
                flags.append(f"SBERT semantic match to suspicious crypto/trading manipulation patterns ({round(sbert_crypto_susp * 100)}%)")
            if sbert_ai_score >= 0.40:
                flags.append(f"SBERT semantic match to synthetic AI text structure ({round(sbert_ai_score * 100)}%)")

            sbert_semantic_score = round(max(sbert_ai_score, sbert_crypto_susp), 2)
            stage3_sim_score = round(min(1.0, max(network_cluster_sim, 0.85 * sbert_semantic_score)), 2)

            results.append({
                "similarity_score": stage3_sim_score,
                "network_cluster_sim": network_cluster_sim,
                "sbert_ai_score": round(sbert_ai_score, 2),
                "sbert_crypto_susp_score": round(sbert_crypto_susp, 2),
                "sbert_semantic_score": sbert_semantic_score,
                "cluster_id": cid,
                "cluster_size": csize,
                "coordination_strength": cstrength,
                "stage3_flags": flags,
                "stage3_method": method
            })

            if record_to_buffer and word_count >= 5:
                new_buf_entries.append({
                    "id": item_ids[i],
                    "handle": handles[i],
                    "platform": platforms[i],
                    "emb": embeddings[i],
                    "cluster_id": cid
                })

        if new_buf_entries:
            with self._lock:
                self._recent_buffer.extend(new_buf_entries)
                self._recent_mat_cache = np.vstack([b["emb"] for b in self._recent_buffer])

        return results

    def _parse_timestamp(self, ts_str: Optional[str]) -> Optional[datetime]:
        if not ts_str:
            return None
        try:
            clean_ts = ts_str.replace("Z", "+00:00")
            return datetime.fromisoformat(clean_ts)
        except Exception:
            return None

    def compute_temporal_similarity(self, ts1_str: Optional[str], ts2_str: Optional[str], tau_seconds: float = 3600.0) -> float:
        dt1 = self._parse_timestamp(ts1_str)
        dt2 = self._parse_timestamp(ts2_str)
        if dt1 is None or dt2 is None:
            return 0.5
        
        delta_sec = abs((dt1 - dt2).total_seconds())
        return math.exp(-delta_sec / tau_seconds)

    def compute_rating_similarity(self, r1: Optional[float], r2: Optional[float]) -> float:
        if r1 is None or r2 is None:
            return 0.5
        try:
            v1, v2 = float(r1), float(r2)
            if v1 == v2 and v1 in (1.0, 5.0):
                return 1.0
            diff = abs(v1 - v2)
            return max(0.0, 1.0 - (diff / 4.0))
        except (ValueError, TypeError):
            return 0.5

    def build_network_graph(
        self,
        texts: List[str],
        timestamps: List[Optional[str]],
        embeddings: np.ndarray,
        similarity_threshold: float = 0.55,
        reviewers: Optional[List[str]] = None,
        product_ids: Optional[List[Optional[str]]] = None,
        ratings: Optional[List[Optional[float]]] = None
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        import networkx as nx

        n = len(texts)
        if reviewers is None:
            reviewers = [f"user_{i}" for i in range(n)]
        if product_ids is None:
            product_ids = [None] * n
        if ratings is None:
            ratings = [None] * n

        G = nx.Graph()
        for i in range(n):
            G.add_node(i, reviewer=reviewers[i], text=texts[i][:30], product_id=product_ids[i])

        edges_info = []
        if n < 2:
            return [], {
                "num_nodes": n,
                "num_edges": 0,
                "connected_components": n,
                "density": 0.0,
                "status": "insufficient_network_evidence"
            }

        for i in range(n):
            for j in range(i + 1, n):
                sim_text = float(np.dot(embeddings[i], embeddings[j]))
                sim_text = max(0.0, min(1.0, sim_text))

                sim_time = self.compute_temporal_similarity(timestamps[i], timestamps[j])

                p1, p2 = product_ids[i], product_ids[j]
                sim_prod = 1.0 if (p1 and p2 and p1 == p2) else (0.2 if (p1 and p2) else 0.5)

                sim_rate = self.compute_rating_similarity(ratings[i], ratings[j])

                edge_weight = round(0.40 * sim_text + 0.20 * sim_time + 0.20 * sim_prod + 0.20 * sim_rate, 3)

                if edge_weight >= similarity_threshold:
                    G.add_edge(i, j, weight=edge_weight)
                    edges_info.append({
                        "source": reviewers[i],
                        "target": reviewers[j],
                        "source_index": i,
                        "target_index": j,
                        "weight": edge_weight,
                        "text_similarity": round(sim_text, 3),
                        "temporal_proximity": round(sim_time, 3),
                        "temporal_similarity": round(sim_time, 3),
                        "same_product": bool(p1 and p2 and p1 == p2),
                        "rating_match": round(sim_rate, 3)
                    })

        num_edges = G.number_of_edges()
        graph_stats = {
            "num_nodes": G.number_of_nodes(),
            "num_edges": num_edges,
            "connected_components": nx.number_connected_components(G),
            "density": round(nx.density(G), 3) if n > 1 else 0.0,
            "status": "sufficient" if num_edges > 0 else "insufficient_network_evidence"
        }
        return edges_info, graph_stats

    def build_reviewer_graph(
        self,
        reviewers: List[str],
        texts: List[str],
        timestamps: List[Optional[str]],
        product_ids: List[Optional[str]],
        ratings: List[Optional[float]],
        embeddings: np.ndarray,
        similarity_threshold: float = 0.55
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        return self.build_network_graph(
            texts=texts,
            timestamps=timestamps,
            embeddings=embeddings,
            similarity_threshold=similarity_threshold,
            reviewers=reviewers,
            product_ids=product_ids,
            ratings=ratings
        )

    def cluster_hdbscan(
        self,
        embeddings: np.ndarray,
        edges_info: Optional[List[Dict[str, Any]]] = None,
        return_meta: bool = False
    ) -> Any:
        n_samples = len(embeddings)
        if n_samples < self.min_cluster_size:
            logger.info(f"[Stage3Engine] Batch size ({n_samples}) < min_cluster_size ({self.min_cluster_size}). Returning insufficient evidence.")
            return ([None] * n_samples, {}) if return_meta else [None] * n_samples

        labels = np.full(n_samples, -1, dtype=int)
        
        try:
            import hdbscan
            clusterer = hdbscan.HDBSCAN(
                min_cluster_size=self.min_cluster_size,
                metric='euclidean',
                cluster_selection_epsilon=0.50
            )
            labels = clusterer.fit_predict(embeddings)
            if all(l < 0 for l in labels) and n_samples >= self.min_cluster_size:
                from sklearn.cluster import DBSCAN
                db = DBSCAN(eps=0.30, min_samples=self.min_cluster_size, metric='cosine')
                labels = db.fit_predict(embeddings)
        except Exception:
            try:
                from sklearn.cluster import DBSCAN
                db = DBSCAN(eps=0.30, min_samples=self.min_cluster_size, metric='cosine')
                labels = db.fit_predict(embeddings)
            except Exception as e_db:
                logger.error(f"[Stage3Engine] Clustering fallback failed ({e_db}). Returning noise labels.")

        cluster_ids: List[Optional[int]] = []
        cluster_members: Dict[int, List[int]] = {}

        for idx, label in enumerate(labels):
            if label < 0:
                cluster_ids.append(None)
            else:
                cid = int(label) + 1
                cluster_ids.append(cid)
                cluster_members.setdefault(cid, []).append(idx)

        cluster_meta: Dict[int, Dict[str, Any]] = {}
        for cid, member_indices in cluster_members.items():
            c_size = len(member_indices)
            member_set = set(member_indices)
            internal_weights = []

            if edges_info:
                for edge in edges_info:
                    if edge.get("source_index") in member_set and edge.get("target_index") in member_set:
                        internal_weights.append(edge.get("weight", 0.0))

            avg_strength = round(float(np.mean(internal_weights)), 3) if internal_weights else 0.65
            cluster_meta[cid] = {
                "cluster_id": cid,
                "cluster_size": c_size,
                "coordination_strength": avg_strength
            }

        return (cluster_ids, cluster_meta) if return_meta else cluster_ids

    def process_batch(self, items: List[Any]) -> Dict[str, Any]:
        n = len(items)
        if n == 0:
            return {"status": "insufficient_evidence", "clusters": {}, "graph_stats": {"status": "insufficient_network_evidence"}}

        texts = [getattr(item, 'text', '') for item in items]
        timestamps = [getattr(item, 'timestamp', None) for item in items]
        item_ids = [getattr(item, 'id', str(idx)) for idx, item in enumerate(items)]
        reviewers = [getattr(item, 'author_handle', None) or getattr(item, 'username', 'anonymous') for item in items]
        product_ids = [getattr(item, 'product_id', None) for item in items]
        ratings = [getattr(item, 'rating', None) for item in items]

        embeddings, stage3_method = self.compute_embeddings(texts)

        edges, graph_stats = self.build_reviewer_graph(
            reviewers=reviewers,
            texts=texts,
            timestamps=timestamps,
            product_ids=product_ids,
            ratings=ratings,
            embeddings=embeddings
        )

        is_sparse = (n < self.min_cluster_size) or (graph_stats.get("num_edges", 0) == 0)

        if is_sparse:
            cluster_ids = [None] * n
            cluster_meta = {}
            status_text = "insufficient_evidence"
            note = "Insufficient network evidence to determine coordination (sparse or single-review context)"
        else:
            cluster_ids, cluster_meta = self.cluster_hdbscan(embeddings, edges, return_meta=True)
            status_text = "completed"
            note = f"Stage 3 network graph clustered into {len(cluster_meta)} active groups"

        clustered_summary = {}
        for idx, item_id in enumerate(item_ids):
            cid = cluster_ids[idx]
            meta = cluster_meta.get(cid, {}) if cid else {}
            item_result = {
                "id": item_id,
                "status": status_text,
                "cluster_id": cid,
                "cluster_size": meta.get("cluster_size", 1 if cid else None),
                "coordination_strength": meta.get("coordination_strength", 0.0),
                "stage3_method": stage3_method,
                "graph_stats": graph_stats,
                "note": note
            }
            clustered_summary[item_id] = item_result
            CLUSTER_RESULTS_CACHE[item_id] = item_result

        return {
            "status": status_text,
            "stage3_method": stage3_method,
            "clusters": clustered_summary,
            "cluster_meta": cluster_meta,
            "edges": edges,
            "graph_stats": graph_stats,
            "note": note
        }

# Singleton instance
stage3_engine = Stage3ClusteringEngine()

def run_stage3_clustering_background(items: List[Any]):
    try:
        stage3_engine.process_batch(items)
    except Exception as e:
        logger.error(f"[Stage3Background] Unexpected error in background clustering: {e}")

def get_cluster_result(item_id: str) -> Dict[str, Any]:
    if item_id in CLUSTER_RESULTS_CACHE:
        return CLUSTER_RESULTS_CACHE[item_id]
    return {
        "id": item_id,
        "status": "pending",
        "cluster_id": None,
        "cluster_size": None,
        "coordination_strength": 0.0,
        "stage3_method": None,
        "graph_stats": None,
        "note": "Stage 3 clustering in progress"
    }
