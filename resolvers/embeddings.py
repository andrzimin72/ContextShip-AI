import os
import json
import math
import logging
from typing import Any, Dict, List, Tuple, Optional

import requests

from vector_store import get_vector_store, content_hash
from cache import (
    get_cache,
    cache_key_embedding,
    cache_key_search,
    CACHE_TTL_EMBEDDINGS,
    CACHE_TTL_SEARCH
)

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# ==========================================
# CONFIG
# ==========================================
EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "mock")
EMBEDDING_API_URL = os.environ.get(
    "EMBEDDING_API_URL",
    "https://api.openai.com/v1/embeddings"
)
EMBEDDING_API_KEY = os.environ.get("EMBEDDING_API_KEY", "")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small")

# Hybrid search tuning
HYBRID_ALPHA = float(os.environ.get("HYBRID_ALPHA", "0.6"))
TOP_K_RESULTS = int(os.environ.get("HYBRID_TOP_K", "10"))

# Chunking config
CHUNK_MAX_TOKENS = int(os.environ.get("EMBEDDING_CHUNK_TOKENS", "400"))
CHUNK_OVERLAP_TOKENS = int(os.environ.get("EMBEDDING_CHUNK_OVERLAP", "50"))

# Batch size for embedding API calls
EMBEDDING_BATCH_SIZE = int(os.environ.get("EMBEDDING_BATCH_SIZE", "100"))

# Initialize shared resources
_vector_store = None
_cache = None


def _get_vector_store():
    global _vector_store
    if _vector_store is None:
        _vector_store = get_vector_store()
    return _vector_store


def _get_cache():
    global _cache
    if _cache is None:
        _cache = get_cache()
    return _cache


# ==========================================
# EMBEDDING GENERATION (with caching)
# ==========================================

def generate_embedding(text: str) -> List[float]:
    """
    Generates an embedding vector for text.
    Uses cache to avoid redundant API calls.
    """
    if not text or not text.strip():
        return []
    
    cache = _get_cache()
    content_h = content_hash(text)
    cache_key = cache_key_embedding(content_h, EMBEDDING_MODEL)
    
    # Check cache first
    cached_embedding = cache.get(cache_key)
    if cached_embedding is not None:
        logger.debug(f"Embedding cache HIT for content hash {content_h}")
        return cached_embedding
    
    # Cache miss - generate embedding
    logger.debug(f"Embedding cache MISS for content hash {content_h}")
    
    if EMBEDDING_PROVIDER == "mock":
        embedding = _mock_embedding(text)
    elif EMBEDDING_PROVIDER == "openai":
        embedding = _openai_embedding(text)
    else:
        raise ValueError(f"Unknown EMBEDDING_PROVIDER: {EMBEDDING_PROVIDER}")
    
    # Store in cache
    cache.set(cache_key, embedding, ttl=CACHE_TTL_EMBEDDINGS)
    
    return embedding


def generate_embeddings_batch(texts: List[str]) -> List[List[float]]:
    """
    Generates embeddings for multiple texts in a single batch API call.
    Much more efficient than calling generate_embedding() in a loop.
    """
    if not texts:
        return []
    
    cache = _get_cache()
    results = [None] * len(texts)
    uncached_indices = []
    uncached_texts = []
    
    # Check cache for each text
    for i, text in enumerate(texts):
        if not text or not text.strip():
            results[i] = []
            continue
        
        content_h = content_hash(text)
        cache_key = cache_key_embedding(content_h, EMBEDDING_MODEL)
        cached_embedding = cache.get(cache_key)
        
        if cached_embedding is not None:
            results[i] = cached_embedding
        else:
            uncached_indices.append(i)
            uncached_texts.append(text)
    
    # If all cached, return immediately
    if not uncached_texts:
        logger.debug(f"All {len(texts)} embeddings served from cache")
        return results
    
    logger.info(f"Embedding cache: {len(texts) - len(uncached_texts)}/{len(texts)} hits")
    
    # Generate uncached embeddings
    if EMBEDDING_PROVIDER == "mock":
        new_embeddings = [_mock_embedding(t) for t in uncached_texts]
    elif EMBEDDING_PROVIDER == "openai":
        new_embeddings = _openai_embedding_batch(uncached_texts)
    else:
        raise ValueError(f"Unknown EMBEDDING_PROVIDER: {EMBEDDING_PROVIDER}")
    
    # Store new embeddings in cache and fill results
    for idx, embedding in zip(uncached_indices, new_embeddings):
        results[idx] = embedding
        content_h = content_hash(texts[idx])
        cache_key = cache_key_embedding(content_h, EMBEDDING_MODEL)
        cache.set(cache_key, embedding, ttl=CACHE_TTL_EMBEDDINGS)
    
    return results


# ==========================================
# VECTOR STORE OPERATIONS
# ==========================================

def build_search_index(graph_nodes: List[Dict[str, Any]], namespace: str = "default") -> int:
    """
    Builds the vector search index in the persistent vector store.
    Returns the number of vectors upserted.
    """
    vector_store = _get_vector_store()
    
    # Check if index already has data for this namespace
    stats = vector_store.describe()
    ns_stats = stats.get("namespaces", {}).get(namespace, {})
    existing_count = ns_stats.get("vector_count", 0) if isinstance(ns_stats, dict) else 0
    
    vectors_to_upsert = []
    
    for node in graph_nodes:
        text = _node_to_searchable_text(node)
        if not text:
            continue
        
        chunks = _chunk_text(text)
        
        for i, chunk in enumerate(chunks):
            chunk_id = f"{node.get('id')}_chunk_{i}"
            
            # Check if this chunk already exists (skip if so)
            # This is a simple optimization - in production, you'd do a more
            # sophisticated diff to detect changed content
            try:
                embedding = generate_embedding(chunk)
                if not embedding:
                    continue
                
                vectors_to_upsert.append({
                    "id": chunk_id,
                    "values": embedding,
                    "metadata": {
                        "node_id": node.get("id"),
                        "title": node.get("title"),
                        "type": node.get("type"),
                        "url": node.get("url"),
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "content_hash": content_hash(chunk)
                    }
                })
            except Exception as exc:
                logger.exception(f"Failed to process chunk for node {node.get('id')}")
    
    if not vectors_to_upsert:
        logger.info("No vectors to upsert")
        return 0
    
    # Upsert in batches
    upserted = vector_store.upsert(vectors_to_upsert, namespace=namespace)
    logger.info(f"Upserted {upserted} vectors to namespace '{namespace}'")
    
    return upserted


def semantic_search(
    query: str,
    top_k: int = TOP_K_RESULTS,
    namespace: str = "default",
    filter_dict: Optional[Dict] = None
) -> List[Dict[str, Any]]:
    """
    Pure vector similarity search using the persistent vector store.
    Results are cached for performance.
    """
    if not query:
        return []
    
    cache = _get_cache()
    cache_key = cache_key_search(query, namespace, top_k)
    
    # Check cache
    cached_results = cache.get(cache_key)
    if cached_results is not None:
        logger.debug(f"Search cache HIT for query: {query[:50]}...")
        return cached_results
    
    # Cache miss - perform search
    logger.debug(f"Search cache MISS for query: {query[:50]}...")
    
    query_embedding = generate_embedding(query)
    if not query_embedding:
        return []
    
    vector_store = _get_vector_store()
    matches = vector_store.query(
        vector=query_embedding,
        top_k=top_k,
        namespace=namespace,
        filter_dict=filter_dict
    )
    
    # Cache results
    cache.set(cache_key, matches, ttl=CACHE_TTL_SEARCH)
    
    return matches


def hybrid_search(
    issue_key: str,
    raw_nodes: List[Dict[str, Any]],
    raw_edges: List[Dict[str, Any]],
    query_context: str = "",
    namespace: str = "default"
) -> List[Dict[str, Any]]:
    """
    Combines GraphRAG (explicit relationships) with Vector Search (semantic similarity).
    Uses the persistent vector store for much better performance.
    """
    # Step 1: GraphRAG scoring
    graph_scores: Dict[str, float] = {}
    for edge in raw_edges:
        if edge.get("source") == issue_key:
            target_id = edge.get("target")
            weight = float(edge.get("weight", 0.0))
            graph_scores[target_id] = max(graph_scores.get(target_id, 0.0), weight)
    
    # Step 2: Vector search (now using persistent store + cache)
    vector_query = query_context or f"Context for Jira issue {issue_key}"
    vector_results = semantic_search(
        query=vector_query,
        top_k=TOP_K_RESULTS * 2,
        namespace=namespace
    )
    
    # Aggregate vector scores per node
    vector_scores: Dict[str, float] = {}
    for result in vector_results:
        node_id = result.get("metadata", {}).get("node_id")
        if not node_id:
            continue
        score = result.get("score", 0.0)
        vector_scores[node_id] = max(vector_scores.get(node_id, 0.0), score)
    
    # Step 3: Score fusion
    all_node_ids = set(graph_scores.keys()) | set(vector_scores.keys())
    fused_results = []
    
    for node_id in all_node_ids:
        g_score = graph_scores.get(node_id, 0.0)
        v_score = vector_scores.get(node_id, 0.0)
        
        fused_score = (HYBRID_ALPHA * g_score) + ((1 - HYBRID_ALPHA) * v_score)
        
        node = next((n for n in raw_nodes if n.get("id") == node_id), None)
        if not node:
            continue
        
        fused_results.append({
            **node,
            "hybrid_score": fused_score,
            "graph_score": g_score,
            "vector_score": v_score,
            "retrieval_sources": {
                "graph": g_score > 0,
                "vector": v_score > 0
            }
        })
    
    fused_results.sort(key=lambda x: x["hybrid_score"], reverse=True)
    
    logger.info(
        "Hybrid search for %s: %s graph hits, %s vector hits, %s fused results",
        issue_key,
        len(graph_scores),
        len(vector_scores),
        len(fused_results)
    )
    
    return fused_results[:TOP_K_RESULTS]


# ==========================================
# EMBEDDING PROVIDERS
# ==========================================

def _openai_embedding(text: str) -> List[float]:
    """Single-text embedding via OpenAI API."""
    if not EMBEDDING_API_KEY:
        raise ValueError("EMBEDDING_API_KEY is not configured.")
    
    payload = {
        "model": EMBEDDING_MODEL,
        "input": text
    }
    headers = {
        "Authorization": f"Bearer {EMBEDDING_API_KEY}",
        "Content-Type": "application/json"
    }
    
    response = requests.post(
        EMBEDDING_API_URL,
        headers=headers,
        json=payload,
        timeout=30
    )
    response.raise_for_status()
    
    data = response.json()
    return data["data"][0]["embedding"]


def _openai_embedding_batch(texts: List[str]) -> List[List[float]]:
    """Batch embedding via OpenAI API - much more efficient."""
    if not EMBEDDING_API_KEY:
        raise ValueError("EMBEDDING_API_KEY is not configured.")
    
    if not texts:
        return []
    
    all_embeddings = []
    
    # Process in batches to avoid API limits
    for i in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        batch = texts[i:i + EMBEDDING_BATCH_SIZE]
        
        payload = {
            "model": EMBEDDING_MODEL,
            "input": batch
        }
        headers = {
            "Authorization": f"Bearer {EMBEDDING_API_KEY}",
            "Content-Type": "application/json"
        }
        
        response = requests.post(
            EMBEDDING_API_URL,
            headers=headers,
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        
        data = response.json()
        # Sort by index to maintain order
        sorted_data = sorted(data["data"], key=lambda x: x["index"])
        batch_embeddings = [item["embedding"] for item in sorted_data]
        all_embeddings.extend(batch_embeddings)
    
    return all_embeddings


def _mock_embedding(text: str) -> List[float]:
    """Deterministic pseudo-embedding for testing."""
    import hashlib
    DIM = 128
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    
    values = []
    for i in range(DIM):
        byte = digest[i % len(digest)]
        values.append(((byte + i) % 256) / 127.5 - 1.0)
    
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


# ==========================================
# CHUNKING & TEXT PROCESSING
# ==========================================

def _chunk_text(text: str) -> List[str]:
    """Simple whitespace-based chunker with overlap."""
    words = text.split()
    if len(words) <= CHUNK_MAX_TOKENS:
        return [text]
    
    chunks = []
    stride = CHUNK_MAX_TOKENS - CHUNK_OVERLAP_TOKENS
    for i in range(0, len(words), stride):
        chunk_words = words[i:i + CHUNK_MAX_TOKENS]
        chunks.append(" ".join(chunk_words))
        if i + CHUNK_MAX_TOKENS >= len(words):
            break
    
    return chunks


def _node_to_searchable_text(node: Dict[str, Any]) -> str:
    """Converts a graph node into a single searchable text blob."""
    parts = []
    
    title = node.get("title", "")
    if title:
        parts.append(title)
    
    content = node.get("content", "")
    if content:
        parts.append(content)
    
    attachments = node.get("attachments", [])
    if attachments:
        attachment_names = [a.get("name", "") for a in attachments if a.get("name")]
        if attachment_names:
            parts.append("Attachments: " + ", ".join(attachment_names))
    
    return "\n".join(parts).strip()