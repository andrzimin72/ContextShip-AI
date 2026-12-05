import os
import json
import logging
import hashlib
from typing import Any, Dict, List, Optional, Tuple
from abc import ABC, abstractmethod

logger = logging.getLogger()

# ==========================================
# CONFIG
# ==========================================
VECTOR_STORE_PROVIDER = os.environ.get("VECTOR_STORE_PROVIDER", "memory")
# Options: "memory", "pinecone", "weaviate"

# Pinecone config
PINECONE_API_KEY = os.environ.get("PINECONE_API_KEY", "")
PINECONE_ENVIRONMENT = os.environ.get("PINECONE_ENVIRONMENT", "aws-us-east-1")
PINECONE_INDEX_NAME = os.environ.get("PINECONE_INDEX_NAME", "contextship")
PINECONE_DIMENSION = int(os.environ.get("PINECONE_DIMENSION", "1536"))


# ==========================================
# ABSTRACT BASE CLASS
# ==========================================
class VectorStore(ABC):
    """Abstract interface for vector storage backends."""
    
    @abstractmethod
    def upsert(self, vectors: List[Dict[str, Any]], namespace: str = "default") -> int:
        """Insert or update vectors. Returns count of upserted vectors."""
        pass
    
    @abstractmethod
    def query(
        self,
        vector: List[float],
        top_k: int = 10,
        namespace: str = "default",
        filter_dict: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """Query for similar vectors. Returns list of matches with scores."""
        pass
    
    @abstractmethod
    def delete(self, ids: List[str], namespace: str = "default") -> int:
        """Delete vectors by ID. Returns count of deleted vectors."""
        pass
    
    @abstractmethod
    def describe(self) -> Dict[str, Any]:
        """Return stats about the index (vector count, etc.)."""
        pass


# ==========================================
# IN-MEMORY IMPLEMENTATION (For testing/mock)
# ==========================================
class InMemoryVectorStore(VectorStore):
    """Simple in-memory vector store for testing and development."""
    
    def __init__(self):
        self.namespaces: Dict[str, Dict[str, Dict]] = {}
    
    def _get_namespace(self, namespace: str) -> Dict[str, Dict]:
        if namespace not in self.namespaces:
            self.namespaces[namespace] = {}
        return self.namespaces[namespace]
    
    def upsert(self, vectors: List[Dict[str, Any]], namespace: str = "default") -> int:
        ns = self._get_namespace(namespace)
        count = 0
        for vec in vectors:
            vec_id = vec.get("id")
            if not vec_id:
                continue
            ns[vec_id] = vec
            count += 1
        logger.info(f"InMemory: Upserted {count} vectors to namespace '{namespace}'")
        return count
    
    def query(
        self,
        vector: List[float],
        top_k: int = 10,
        namespace: str = "default",
        filter_dict: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        ns = self._get_namespace(namespace)
        
        # Compute cosine similarity for all vectors
        matches = []
        for vec_id, vec_data in ns.items():
            # Apply filter if provided
            if filter_dict:
                metadata = vec_data.get("metadata", {})
                if not all(metadata.get(k) == v for k, v in filter_dict.items()):
                    continue
            
            # Compute cosine similarity
            score = self._cosine_similarity(vector, vec_data.get("values", []))
            matches.append({
                "id": vec_id,
                "score": score,
                "metadata": vec_data.get("metadata", {})
            })
        
        # Sort by score descending
        matches.sort(key=lambda x: x["score"], reverse=True)
        return matches[:top_k]
    
    def delete(self, ids: List[str], namespace: str = "default") -> int:
        ns = self._get_namespace(namespace)
        count = 0
        for vec_id in ids:
            if vec_id in ns:
                del ns[vec_id]
                count += 1
        return count
    
    def describe(self) -> Dict[str, Any]:
        total_vectors = sum(len(ns) for ns in self.namespaces.values())
        return {
            "provider": "memory",
            "total_vectors": total_vectors,
            "namespaces": {ns: len(vecs) for ns, vecs in self.namespaces.items()}
        }
    
    @staticmethod
    def _cosine_similarity(a: List[float], b: List[float]) -> float:
        if not a or not b or len(a) != len(b):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(y * y for y in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)


# ==========================================
# PINECONE IMPLEMENTATION (Production-ready)
# ==========================================
class PineconeVectorStore(VectorStore):
    """
    Production-grade vector store using Pinecone.
    Requires: pip install pinecone-client
    """
    
    def __init__(self):
        try:
            from pinecone import Pinecone, ServerlessSpec
        except ImportError:
            raise ImportError(
                "Pinecone client not installed. Run: pip install pinecone-client"
            )
        
        if not PINECONE_API_KEY:
            raise ValueError("PINECONE_API_KEY environment variable not set")
        
        self.pc = Pinecone(api_key=PINECONE_API_KEY)
        
        # Create index if it doesn't exist
        if PINECONE_INDEX_NAME not in self.pc.list_indexes().names():
            logger.info(f"Creating Pinecone index: {PINECONE_INDEX_NAME}")
            self.pc.create_index(
                name=PINECONE_INDEX_NAME,
                dimension=PINECONE_DIMENSION,
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )
        
        self.index = self.pc.Index(PINECONE_INDEX_NAME)
        logger.info(f"Connected to Pinecone index: {PINECONE_INDEX_NAME}")
    
    def upsert(self, vectors: List[Dict[str, Any]], namespace: str = "default") -> int:
        if not vectors:
            return 0
        
        # Pinecone expects vectors in batches of 100
        batch_size = 100
        total_upserted = 0
        
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i:i + batch_size]
            self.index.upsert(vectors=batch, namespace=namespace)
            total_upserted += len(batch)
        
        logger.info(f"Pinecone: Upserted {total_upserted} vectors to namespace '{namespace}'")
        return total_upserted
    
    def query(
        self,
        vector: List[float],
        top_k: int = 10,
        namespace: str = "default",
        filter_dict: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        query_params = {
            "vector": vector,
            "top_k": top_k,
            "namespace": namespace,
            "include_metadata": True
        }
        
        if filter_dict:
            query_params["filter"] = filter_dict
        
        response = self.index.query(**query_params)
        
        return [
            {
                "id": match["id"],
                "score": match["score"],
                "metadata": match.get("metadata", {})
            }
            for match in response.get("matches", [])
        ]
    
    def delete(self, ids: List[str], namespace: str = "default") -> int:
        if not ids:
            return 0
        self.index.delete(ids=ids, namespace=namespace)
        return len(ids)
    
    def describe(self) -> Dict[str, Any]:
        stats = self.index.describe_index_stats()
        return {
            "provider": "pinecone",
            "index_name": PINECONE_INDEX_NAME,
            "total_vectors": stats.get("total_vector_count", 0),
            "namespaces": stats.get("namespaces", {})
        }


# ==========================================
# FACTORY FUNCTION
# ==========================================
def get_vector_store() -> VectorStore:
    """Returns the appropriate vector store based on configuration."""
    if VECTOR_STORE_PROVIDER == "pinecone":
        return PineconeVectorStore()
    elif VECTOR_STORE_PROVIDER == "memory":
        return InMemoryVectorStore()
    else:
        logger.warning(
            f"Unknown VECTOR_STORE_PROVIDER: {VECTOR_STORE_PROVIDER}. "
            f"Falling back to in-memory store."
        )
        return InMemoryVectorStore()


# ==========================================
# UTILITY: Content Hashing
# ==========================================
def content_hash(text: str) -> str:
    """Generate a deterministic hash for content deduplication."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]