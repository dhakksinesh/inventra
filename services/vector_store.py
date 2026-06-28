"""Vector store for semantic search using Pinecone with BM25 hybrid search."""

import re
from typing import Dict, Any, List, Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from config.logger import get_logger
from config.settings import get_settings

logger = get_logger(__name__)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def embed_text(text: str, task_type: str = "passage") -> List[float]:
    """Generate embeddings using Pinecone's inference API."""
    try:
        settings = get_settings()
        api_key = settings.pinecone_api_key
        if not api_key:
            return [0.0] * settings.pinecone_embedding_dim

        url = "https://api.pinecone.io/embed"
        headers = {
            "Api-Key": api_key,
            "Content-Type": "application/json",
            "X-Pinecone-Api-Version": "2026-04",
        }
        payload = {
            "model": settings.pinecone_embedding_model,
            "parameters": {
                "input_type": task_type,
                "truncate": "END",
            },
            "inputs": [{"text": text}],
        }

        if settings.pinecone_embedding_dim != 1024:
            payload["parameters"]["dimension"] = settings.pinecone_embedding_dim

        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        return response.json()["data"][0]["values"]
    except Exception as e:
        logger.warning(f"Embedding failed for {task_type}: {e}")
        return [0.0] * settings.pinecone_embedding_dim


def embed_query(query: str) -> List[float]:
    """Generate embedding for a query."""
    return embed_text(query, task_type="query")


def _get_pinecone_index():
    """Connect to an existing Pinecone index."""
    try:
        from pinecone import Pinecone
    except ImportError:
        logger.warning("pinecone>=7.3.0 not installed. Run: pip install 'pinecone>=7.3.0'")
        return None

    settings = get_settings()
    api_key = settings.pinecone_api_key
    if not api_key:
        return None

    client = Pinecone(api_key=api_key)
    index_name = settings.pinecone_index_name

    existing = client.list_indexes()
    if hasattr(existing, 'names'):
        names = existing.names()
    else:
        names = [idx.name for idx in existing]

    if index_name not in names:
        logger.error(f"Pinecone index '{index_name}' does not exist. Please create it in the Pinecone console.")
        return None

    return client.Index(index_name)


def _get_index_stats() -> Optional[int]:
    """Get the total number of vectors in the index."""
    try:
        settings = get_settings()
        from pinecone import Pinecone
        client = Pinecone(api_key=settings.pinecone_api_key)
        index_name = settings.pinecone_index_name

        existing = client.list_indexes()
        if hasattr(existing, 'names'):
            names = existing.names()
        else:
            names = [idx.name for idx in existing]

        if index_name not in names:
            return None

        stats = client.Index(index_name).describe_index_stats()
        return stats.total_vector_count
    except Exception:
        return None


def _tokenize(text: str) -> List[str]:
    """Simple tokenizer for BM25."""
    return re.findall(r'\b[a-zA-Z]{2,}\b', text.lower())


def _compute_bm25(query_tokens: List[str], doc_tokens: List[str], k1: float = 1.5, b: float = 0.75) -> float:
    """Compute BM25 score between query and document."""
    if not doc_tokens or not query_tokens:
        return 0.0

    doc_len = len(doc_tokens)
    avg_doc_len = doc_len
    score = 0.0

    term_freq = {}
    for token in doc_tokens:
        term_freq[token] = term_freq.get(token, 0) + 1

    for query_token in query_tokens:
        if query_token in term_freq:
            tf = term_freq[query_token]
            numerator = tf * (k1 + 1)
            denominator = tf + k1 * (1 - b + b * doc_len / max(avg_doc_len, 1))
            score += numerator / denominator

    return score


class BM25Index:
    """In-memory BM25 index for keyword search."""

    def __init__(self):
        self.documents: List[Dict[str, Any]] = []
        self.doc_tokens: List[List[str]] = []

    def add_documents(self, items: List[Dict[str, Any]]):
        """Add documents to the BM25 index."""
        for item in items:
            text = item.get("text", "")
            tokens = _tokenize(text)
            self.documents.append(item)
            self.doc_tokens.append(tokens)

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Search using BM25 keyword matching."""
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []

        scores = []
        for idx, doc_tokens in enumerate(self.doc_tokens):
            score = _compute_bm25(query_tokens, doc_tokens)
            if score > 0:
                scores.append({"index": idx, "score": score})

        scores.sort(key=lambda x: x["score"], reverse=True)

        results = []
        for item in scores[:top_k]:
            doc = self.documents[item["index"]]
            results.append({
                "id": doc.get("id"),
                "text": doc.get("text", ""),
                "metadata": doc.get("metadata", {}),
                "bm25_score": item["score"]
            })
        return results

    def clear(self):
        """Clear the index."""
        self.documents = []
        self.doc_tokens = []


_bm25_index = BM25Index()


def get_bm25_index() -> BM25Index:
    """Get the global BM25 index."""
    return _bm25_index


def clear_index() -> bool:
    """Clear all vectors from the Pinecone index."""
    try:
        index = _get_pinecone_index()
        if index is None:
            return False
        index.delete(delete_all=True)
        _bm25_index.clear()
        logger.info("Cleared Pinecone and BM25 indexes")
        return True
    except Exception as e:
        logger.error(f"Failed to clear index: {e}")
        return False


def index_unstructured_data(items: List[Dict[str, Any]], source: str = "vendor_notes") -> bool:
    """Index unstructured data into Pinecone and BM25."""
    try:
        settings = get_settings()
        index = _get_pinecone_index()
        if index is None:
            return False

        pinecone_vectors = []
        for item in items:
            embedding = embed_text(item["text"], task_type="passage")
            if embedding and embedding != [0.0] * settings.pinecone_embedding_dim:
                metadata = {
                    "source": source,
                    "id": str(item.get("id", "")),
                    "text": item["text"][:500],
                    **item.get("metadata", {})
                }
                pinecone_vectors.append((str(item.get("id", "")), embedding, metadata))

        if pinecone_vectors:
            index.upsert(vectors=pinecone_vectors)
            logger.info(f"Indexed {len(pinecone_vectors)} vectors for {source}")

        _bm25_index.add_documents([{**item, "metadata": {"source": source, **item.get("metadata", {})}} for item in items])

        return bool(pinecone_vectors)
    except Exception as e:
        logger.error(f"Failed to index data: {e}")
        return False


def search_similar(query: str, top_k: int = 5, source: Optional[str] = None) -> List[Dict[str, Any]]:
    """Search for similar documents using vector similarity."""
    try:
        settings = get_settings()
        index = _get_pinecone_index()
        if index is None:
            return []

        query_embedding = embed_query(query)
        if query_embedding == [0.0] * settings.pinecone_embedding_dim:
            return []

        filter_dict = {}
        if source:
            filter_dict["source"] = source

        results = index.query(
            vector=query_embedding,
            top_k=top_k,
            include_metadata=True,
            filter=filter_dict if filter_dict else None
        )

        matches = []
        for match in results.get("matches", []):
            matches.append({
                "id": match.get("id"),
                "text": match.get("metadata", {}).get("text", ""),
                "metadata": match.get("metadata", {}),
                "vector_score": match.get("score", 0),
                "bm25_score": 0.0,
                "combined_score": match.get("score", 0),
                "source": "vector"
            })
        return matches
    except Exception as e:
        logger.error(f"Vector search failed: {e}")
        return []


def search_keyword(query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    """Search using BM25 keyword matching."""
    return _bm25_index.search(query, top_k)


def search_hybrid(query: str, top_k: int = 5, source: Optional[str] = None,
                   vector_weight: float = 0.6, bm25_weight: float = 0.4) -> List[Dict[str, Any]]:
    """Hybrid search combining vector similarity and BM25 keyword matching with RRF."""
    vector_results = search_similar(query, top_k=top_k * 2, source=source)
    keyword_results = search_keyword(query, top_k=top_k * 2)

    combined = {}
    k = 60

    for rank, item in enumerate(vector_results):
        doc_id = item.get("id", "")
        rrf_score = 1.0 / (k + rank + 1)
        if doc_id not in combined:
            combined[doc_id] = {**item, "vector_rank": rank, "bm25_rank": -1}
        combined[doc_id]["vector_rrf"] = combined[doc_id].get("vector_rrf", 0) + rrf_score

    for rank, item in enumerate(keyword_results):
        doc_id = item.get("id", "")
        rrf_score = 1.0 / (k + rank + 1)
        if doc_id not in combined:
            combined[doc_id] = {**item, "vector_rank": -1, "bm25_rank": rank}
        else:
            combined[doc_id]["bm25_rank"] = rank
        combined[doc_id]["bm25_rrf"] = combined[doc_id].get("bm25_rrf", 0) + rrf_score

    for doc_id, item in combined.items():
        vector_score = item.get("vector_rrf", 0) * vector_weight
        bm25_score = item.get("bm25_rrf", 0) * bm25_weight
        item["combined_score"] = vector_score + bm25_score
        item["vector_score"] = item.get("vector_score", 0)
        item["bm25_score"] = item.get("bm25_score", 0)

    results = sorted(combined.values(), key=lambda x: x["combined_score"], reverse=True)
    return results[:top_k]


def index_vendor_notes() -> int:
    """Index vendor data as unstructured text."""
    from database.db_manager import query as db_query

    sql = """
        SELECT v.vendor_id, v.name, v.reliability_rating,
               GROUP_CONCAT(i.name, ', ') as products
        FROM vendors v
        LEFT JOIN inventory i ON v.vendor_id = i.vendor_id
        GROUP BY v.vendor_id
    """
    vendors = db_query(sql)
    items = [
        {"id": v["vendor_id"], "text": f"{v['name']} provides {v['products']}. Reliability: {v['reliability_rating']}"}
        for v in vendors
    ]
    if items:
        index_unstructured_data(items, source="vendor_notes")
    return len(items)


def index_climate_advisories() -> int:
    """Index weather/climate advisories."""
    advisories = [
        {"id": "monsoon", "text": "Monsoon season: Heavy rainfall expected. High demand for umbrellas, waterproof clothing, hot beverages."},
        {"id": "summer", "text": "Summer forecast: Heatwave conditions. Increased demand for cooling appliances, beverages, summer apparel."},
        {"id": "winter", "text": "Winter advisory: Cold conditions expected. High demand for heaters, warm clothing, hot beverages."},
    ]
    index_unstructured_data(advisories, source="climate_advisories")
    return len(advisories)


def clear_and_reindex() -> Dict[str, int]:
    """Reindex data only if the Pinecone index is empty."""
    results = {}

    existing_count = _get_index_stats()
    if existing_count and existing_count > 0:
        logger.info(f"Pinecone index already has {existing_count} vectors. Skipping reindex.")
        return {"skipped": True, "existing_vectors": existing_count}

    index = _get_pinecone_index()
    if index is None:
        logger.error("Could not connect to Pinecone index. Reindex skipped.")
        return {"error": "Could not connect to Pinecone index"}

    _bm25_index.clear()
    results["vendor_notes"] = index_vendor_notes()
    results["climate_advisories"] = index_climate_advisories()
    logger.info(f"Reindex complete: {results}")
    return results
