"""Exact cosine search over normalized vectors stored in SQL JSON (small corpora).

No PostgreSQL extension is required. Replace this adapter with pgvector for scale.
"""


def search(query_vector, chunks, model_key, min_score=0.35):
    ranked = []
    for chunk in chunks:
        if chunk.embedding_model != model_key or not chunk.embedding:
            continue
        if len(chunk.embedding) != len(query_vector):
            raise ValueError("Kích thước embedding đã đổi; hãy lập lại chỉ mục")
        score = sum(a * b for a, b in zip(query_vector, chunk.embedding))
        if score >= min_score:
            ranked.append((chunk, score))
    return sorted(ranked, key=lambda pair: pair[1], reverse=True)
