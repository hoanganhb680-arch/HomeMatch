"""3-Tier Hybrid Search Engine for F05 Catalog (Task 15 / E16).

Combines:
1. Tier 1 — Exact Okapi BM25 lexical scoring (plus PostgreSQL `ts_rank_cd` / `pg_search` when present)
   preserving narrow Vietnamese alley numbers & building names (`ngõ 68 Cầu Giấy`).
2. Tier 2 — 768-dim Dense Vector Retrieval (`pgvector 0.8` HNSW with
   `SET LOCAL hnsw.iterative_scan = relaxed_order` on PostgreSQL, NumPy cosine parity offline).
   In `MODEL_MODE=fixture`, uses deterministic Vietnamese concept + character n-gram 768-dim embeddings
   so semantic queries ("nhiều nắng yên tĩnh làm remote") work cleanly at $0 offline.
3. Reciprocal Rank Fusion (`RRF`, k=60) + config-gated Cross-Encoder / Heuristic Reranker
   (`F05_RERANKER_ENABLED`, default `0` until offline A/B NDCG@10 verified).
"""

from __future__ import annotations

import hashlib
import logging
import math
import re
import unicodedata
from collections import Counter
from typing import Any

import numpy as np
from sqlalchemy import text

logger = logging.getLogger("homematch.hybrid_search")

EMBEDDING_DIM = 768
RRF_K = 60
_CONCEPT_DIM_START = 0
_NGRAM_DIM_START = 64
_NGRAM_DIM_COUNT = EMBEDDING_DIM - _NGRAM_DIM_START

# Vietnamese rental semantic concept clusters mapped into dedicated latent dimensions [0..63]
# so synonym queries match even with zero exact keyword overlap.
_SEMANTIC_CONCEPTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "sunlight_bright",
        (
            "nhieu nang",
            "don nang",
            "don sang",
            "sang thoang",
            "cua so lon",
            "cua so to",
            "thoang mat",
            "ban cong thoang",
            "huong dong",
            "huong nam",
            "anh sang tu nhien",
            "nang sang",
        ),
    ),
    (
        "quiet_remote_work",
        (
            "yen tinh",
            "yen binh",
            "it on",
            "khong on",
            "lam remote",
            "lam viec tai nha",
            "wfh",
            "ngo cut",
            "cach am",
            "moi truong yen",
        ),
    ),
    (
        "noisy_dark_negative",
        (
            "on ao",
            "mat duong lon",
            "tang ham",
            "khong cua so",
            "bi bi",
            "toi tam",
        ),
    ),
    (
        "fire_safety_pccc",
        (
            "pccc",
            "thoat hiem",
            "thang thoat hiem",
            "binh chua chay",
            "phong chay",
            "bao chay",
            "cua chong chay",
        ),
    ),
    (
        "ev_charging",
        (
            "sac xe dien",
            "xe may dien",
            "vinfast",
            "o sac xe",
            "tram sac",
        ),
    ),
    (
        "pet_friendly",
        (
            "thu cung",
            "nuoi meo",
            "nuoi cho",
            "pet friendly",
            "cho nuoi pet",
            "nuoi pet",
        ),
    ),
    (
        "private_laundry",
        (
            "may giat rieng",
            "giat rieng",
            "may giat trong phong",
        ),
    ),
    (
        "balcony",
        (
            "ban cong",
            "lo gia",
            "san phoi",
        ),
    ),
    (
        "full_furnished",
        (
            "full do",
            "day du noi that",
            "full noi that",
            "dieu hoa",
            "nong lanh",
            "tu lanh",
            "giuong tu",
        ),
    ),
    (
        "transit_access",
        (
            "tau dien",
            "metro",
            "xe buyt",
            "ben xe",
            "gan truong",
            "truc chinh",
        ),
    ),
    (
        "flood_free",
        (
            "khong ngap",
            "cao rao",
            "thoat nuoc tot",
        ),
    ),
    (
        "private_kitchen",
        (
            "bep rieng",
            "nau an",
            "ke bep",
            "tu bep",
        ),
    ),
    (
        "security_fingerprint",
        (
            "van tay",
            "camera",
            "an ninh",
            "bao ve 24",
            "gio giac tu do",
            "khong chung chu",
        ),
    ),
    (
        "elevator",
        (
            "thang may",
            "ham de xe",
            "ham gui xe",
        ),
    ),
)


def fold_vi(text_in: str) -> str:
    """Lowercase and strip Vietnamese diacritics while keeping digits and alphanumerics."""
    s = unicodedata.normalize("NFKD", (text_in or "").casefold().replace("đ", "d"))
    stripped = "".join(ch for ch in s if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z0-9]+", stripped))


def tokenize_vi(text_in: str) -> list[str]:
    folded = fold_vi(text_in)
    return folded.split() if folded else []


def _hash_bucket(token: str, n_buckets: int) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    idx = val % n_buckets
    sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
    return idx, sign


def embed_text_768(text_in: str) -> list[float]:
    """Produce a deterministic L2-normalized 768-dim Vietnamese semantic + lexical vector."""
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    folded = fold_vi(text_in)
    if not folded:
        return vec.tolist()

    # 1. Semantic concept activations in dims [0..63] with high weight for rental intent parity
    padded = f" {folded} "
    for idx, (_name, phrases) in enumerate(_SEMANTIC_CONCEPTS):
        dim = _CONCEPT_DIM_START + idx
        if dim >= _NGRAM_DIM_START:
            break
        hits = sum(1 for phrase in phrases if f" {phrase} " in padded or phrase in folded)
        if hits > 0:
            vec[dim] += 2.4 * math.log1p(hits)

    # 2. Signed feature-hashing of unigrams, bigrams, and char trigrams into dims [64..767]
    tokens = folded.split()
    for tok in tokens:
        b, s = _hash_bucket(f"w:{tok}", _NGRAM_DIM_COUNT)
        vec[_NGRAM_DIM_START + b] += s * 1.2
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                tb, ts = _hash_bucket(f"c:{tri}", _NGRAM_DIM_COUNT)
                vec[_NGRAM_DIM_START + tb] += ts * 0.35

    for i in range(len(tokens) - 1):
        bg = f"{tokens[i]}_{tokens[i + 1]}"
        b, s = _hash_bucket(f"b:{bg}", _NGRAM_DIM_COUNT)
        vec[_NGRAM_DIM_START + b] += s * 1.5

    norm = float(np.linalg.norm(vec))
    if norm > 1e-9:
        vec /= norm
    return [round(float(x), 6) for x in vec]


def reciprocal_rank_fusion(
    *ranked_id_lists: list[str],
    k: int = RRF_K,
    weights: list[float] | None = None,
) -> dict[str, float]:
    """Combine multiple ranked candidate ID lists using exact Reciprocal Rank Fusion (k=60)."""
    scores: dict[str, float] = {}
    w_list = weights or [1.0] * len(ranked_id_lists)
    for id_list, w in zip(ranked_id_lists, w_list, strict=True):
        for rank_idx, doc_id in enumerate(id_list, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + (w / (k + rank_idx))
    return scores


def _bm25_scores(
    doc_tokens_list: list[list[str]],
    query_tokens: list[str],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    n_docs = len(doc_tokens_list)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs
    doc_lens = [len(toks) for toks in doc_tokens_list]
    avg_dl = max(1.0, sum(doc_lens) / n_docs)

    df: Counter[str] = Counter()
    for toks in doc_tokens_list:
        for unique_tok in set(toks):
            df[unique_tok] += 1

    scores: list[float] = []
    q_unique = list(dict.fromkeys(query_tokens))
    for toks, dl in zip(doc_tokens_list, doc_lens, strict=True):
        tf_map = Counter(toks)
        total = 0.0
        for qt in q_unique:
            tf = tf_map.get(qt, 0)
            if tf == 0:
                continue
            doc_freq = df.get(qt, 0)
            idf = math.log((n_docs - doc_freq + 0.5) / (doc_freq + 0.5) + 1.0)
            denom = tf + k1 * (1.0 - b + b * (dl / avg_dl))
            total += idf * (tf * (k1 + 1.0) / max(1e-9, denom))
        scores.append(total)
    return scores


def _cross_rerank_score(doc_text: str, query: str) -> float:
    """Lightweight cross-interaction reranker gated behind F05_RERANKER_ENABLED."""
    q_fold = fold_vi(query)
    d_fold = fold_vi(doc_text)
    if not q_fold or not d_fold:
        return 0.0
    q_toks = q_fold.split()
    d_toks = set(d_fold.split())
    coverage = sum(1 for t in q_toks if t in d_toks) / max(1, len(q_toks))
    exact_phrase_bonus = 0.35 if q_fold in d_fold else 0.0
    # Concept overlap bonus
    q_vec = np.array(embed_text_768(query)[:_NGRAM_DIM_START], dtype=np.float32)
    d_vec = np.array(embed_text_768(doc_text)[:_NGRAM_DIM_START], dtype=np.float32)
    concept_sim = float(np.dot(q_vec, d_vec))
    return round(coverage + exact_phrase_bonus + 0.6 * concept_sim, 5)


from .vn_semantics import doc_violates_negations, extract_vietnamese_negations


def hybrid_rank_documents(
    docs: list[dict[str, Any]],
    query: str,
    *,
    soft_constraints: list[str] | None = None,
    rrf_k: int = RRF_K,
    reranker_enabled: bool = False,
    min_vector_score: float = 0.22,
) -> list[dict[str, Any]]:
    """Run BM25 + 768-dim Dense Vector + RRF (k=60) over candidate catalog documents.

    Each doc expects `{"id": str, "text": str, "embedding"?: list[float] | None}`.
    General Vietnamese clause negations are extracted dynamically and enforced as strict
    post-retrieval exclusion guards (MR-07, works for arbitrary unseen negated attributes).
    """
    cleaned_q = (query or "").strip()
    if not docs or not cleaned_q:
        return []

    positive_q, negation_constraints = extract_vietnamese_negations(cleaned_q)
    filtered_docs = (
        [
            d
            for d in docs
            if not doc_violates_negations(str(d.get("text") or ""), negation_constraints)
        ]
        if negation_constraints
        else docs
    )
    if not filtered_docs:
        return []

    rank_query = positive_q or cleaned_q
    query_tokens = tokenize_vi(rank_query)
    doc_tokens = [tokenize_vi(str(d.get("text") or "")) for d in filtered_docs]
    bm25_vals = _bm25_scores(doc_tokens, query_tokens)

    # Combine query + optional F01 structured soft constraints into the semantic vector channel
    semantic_query = rank_query
    if soft_constraints:
        semantic_query = f"{rank_query} {' '.join(soft_constraints)}"
    q_vec = np.array(embed_text_768(semantic_query), dtype=np.float32)

    doc_vecs = np.zeros((len(filtered_docs), EMBEDDING_DIM), dtype=np.float32)
    for idx, doc in enumerate(filtered_docs):
        emb = doc.get("embedding")
        if isinstance(emb, list) and len(emb) == EMBEDDING_DIM:
            doc_vecs[idx] = np.array(emb, dtype=np.float32)
        else:
            doc_vecs[idx] = np.array(embed_text_768(str(doc.get("text") or "")), dtype=np.float32)

    vec_vals = (doc_vecs @ q_vec).tolist()

    # Keep only documents with genuine lexical OR semantic relevance (eliminating nonsense queries)
    bm25_ranked = [
        filtered_docs[i]["id"]
        for i in sorted(
            range(len(filtered_docs)), key=lambda i: (-bm25_vals[i], filtered_docs[i]["id"])
        )
        if bm25_vals[i] > 0.0
    ]
    vec_ranked = [
        filtered_docs[i]["id"]
        for i in sorted(
            range(len(filtered_docs)), key=lambda i: (-vec_vals[i], filtered_docs[i]["id"])
        )
        if vec_vals[i] >= min_vector_score
    ]

    if not bm25_ranked and not vec_ranked:
        return []

    rrf_map = reciprocal_rank_fusion(bm25_ranked, vec_ranked, k=rrf_k)
    by_id = {
        filtered_docs[i]["id"]: {
            "id": filtered_docs[i]["id"],
            "text": filtered_docs[i].get("text", ""),
            "bm25_score": round(float(bm25_vals[i]), 5),
            "vector_score": round(float(vec_vals[i]), 5),
        }
        for i in range(len(filtered_docs))
    }

    results = []
    for doc_id, rrf_score in rrf_map.items():
        row = by_id[doc_id]
        rerank = _cross_rerank_score(row["text"], rank_query) if reranker_enabled else None
        results.append(
            {
                "id": doc_id,
                "rrf_score": round(float(rrf_score), 6),
                "bm25_score": row["bm25_score"],
                "vector_score": row["vector_score"],
                "rerank_score": rerank,
                "reranked": reranker_enabled,
            }
        )

    if reranker_enabled:
        results.sort(key=lambda r: (-(r["rerank_score"] or 0.0), -r["rrf_score"], r["id"]))
    else:
        results.sort(key=lambda r: (-r["rrf_score"], -r["bm25_score"], -r["vector_score"], r["id"]))
    return results


def pgvector_iterative_search_ids(
    db,
    query_embedding: list[float],
    *,
    limit: int = 100,
) -> list[str] | None:
    """Execute pgvector 0.8 HNSW search with `SET LOCAL hnsw.iterative_scan = relaxed_order` on PostgreSQL."""
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return None
    try:
        with db.begin_nested():
            db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
            vec_literal = "[" + ",".join(f"{x:.6f}" for x in query_embedding) + "]"
            rows = db.execute(
                text(
                    """
                    SELECT id FROM catalog_listings
                    WHERE embedding IS NOT NULL
                    ORDER BY embedding <=> CAST(:qvec AS vector)
                    LIMIT :lim
                    """
                ),
                {"qvec": vec_literal, "lim": max(1, int(limit))},
            ).scalars()
            return list(rows)
    except Exception as err:  # noqa: BLE001 - graceful fallback when pgvector extension absent
        logger.debug("pgvector_iterative_scan_fallback err=%s", type(err).__name__)
        return None
