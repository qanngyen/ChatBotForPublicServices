"""Embedding providers: Colab ViLegalBERT, optional local adapters, or BM25 only."""
import math
from numbers import Real
from functools import lru_cache

import httpx
from flask import current_app
from ai import colab_embeddings
from ai.embedding_contract import EmbeddingProtocolError


def model_key():
    config = current_app.config
    provider = config["EMBEDDING_PROVIDER"]
    if provider == "disabled":
        return None
    if provider == 'colab_http':
        return colab_embeddings.model_key()
    if provider not in {"sentence_transformers", "local_http"}:
        raise ValueError("EMBEDDING_PROVIDER không được hỗ trợ")
    if not config["EMBEDDING_MODEL"]:
        raise ValueError("Thiếu EMBEDDING_MODEL")
    return f"{provider}:{config['EMBEDDING_MODEL']}"


@lru_cache(maxsize=2)
def load_model(name, device):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(name, device=device, trust_remote_code=False)


def normalize(vector):
    if not vector or any(isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) for value in vector):
        raise ValueError("Embedding trả về vector không hợp lệ")
    norm = math.hypot(*vector)
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("Embedding trả về vector bằng 0")
    return [float(value) / norm for value in vector]


def embed(texts: list[str], *, query=False) -> list[list[float]]:
    if not texts:
        return []
    config = current_app.config
    if model_key() is None:
        return []
    if config['EMBEDDING_PROVIDER'] == 'colab_http':
        vectors = colab_embeddings.embed(texts, query=query)
    elif config["EMBEDDING_PROVIDER"] == "sentence_transformers":
        model = load_model(config["EMBEDDING_MODEL"], config["EMBEDDING_DEVICE"])
        encode = model.encode_query if query else model.encode_document
        vectors = encode(texts, normalize_embeddings=True, batch_size=16).tolist()
    else:
        headers = {}
        if config["EMBEDDING_API_KEY"]:
            headers["Authorization"] = f"Bearer {config['EMBEDDING_API_KEY']}"
        vectors = []
        with httpx.Client(timeout=config["EMBEDDING_TIMEOUT_SECONDS"]) as client:
            for start in range(0, len(texts), 32):
                batch = texts[start:start + 32]
                response = client.post(config["EMBEDDING_BASE_URL"].rstrip("/") + "/embeddings", headers=headers, json={"model": config["EMBEDDING_MODEL"], "input": batch})
                response.raise_for_status()
                data = sorted(response.json()["data"], key=lambda entry: entry["index"])
                if [entry["index"] for entry in data] != list(range(len(batch))):
                    raise ValueError("Embedding API trả về index không hợp lệ")
                vectors.extend(entry["embedding"] for entry in data)
    if len(vectors) != len(texts) or len({len(vector) for vector in vectors}) != 1:
        raise ValueError("Số lượng/kích thước embedding không nhất quán")
    try:
        return [normalize(vector) for vector in vectors]
    except (ValueError, TypeError):
        if config['EMBEDDING_PROVIDER'] == 'colab_http':
            raise EmbeddingProtocolError('Colab trả vector rỗng, không hữu hạn hoặc không phải số') from None
        raise
