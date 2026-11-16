"""BM25 retrieval with optional semantic search, date/location filters and RRF."""
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app

from ai import embeddings, vectorstore
from repositories.chunk_repository import eligible_chunks
from schemas.retrieval import RetrievedChunk
from services.reranking_service import fuse
from services import procedure_service

STOP = set("toi ban minh can nhung gi la va cua cho o duoc co khong nao hay vui long xin chao".split())


def tokens(text):
    normalized = unicodedata.normalize("NFD", text.casefold()).replace("đ", "d")
    normalized = "".join(char for char in normalized if unicodedata.category(char) != "Mn")
    return [word for word in re.findall(r"\w+", normalized) if word not in STOP]


def bm25(query, chunks):
    terms = set(tokens(query))
    if not terms or not chunks:
        return []
    documents = [Counter(tokens(f"{chunk.document.title}\n{chunk.section or ''}\n{chunk.content}")) for chunk in chunks]
    average = sum(sum(counts.values()) for counts in documents) / len(documents) or 1
    frequencies = {term: sum(term in counts for counts in documents) for term in terms}
    ranking = []
    for chunk, counts in zip(chunks, documents):
        length = sum(counts.values())
        score = 0
        for term in terms:
            frequency = counts[term]
            if frequency:
                idf = math.log(1 + (len(documents) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
                score += idf * frequency * 2.5 / (frequency + 1.5 * (0.25 + 0.75 * length / average))
        if score > 0:
            ranking.append((chunk, score))
    return sorted(ranking, key=lambda pair: (-pair[1], pair[0].id))


def search(query: str, top_k: int | None = None, *, procedure_id=None, jurisdiction=None, as_of=None) -> list[RetrievedChunk]:
    config = current_app.config
    top_k = top_k or config["RETRIEVAL_TOP_K"]
    as_of = as_of or datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    # Resolve only catalog metadata first. No global chunk/vector search is allowed.
    resolution = procedure_service.resolve(query, procedure_id=procedure_id, jurisdiction=jurisdiction)
    if resolution["status"] != "matched":
        return []
    procedure_id = resolution["procedure"].id
    chunks = eligible_chunks(procedure_id=procedure_id, as_of=as_of, jurisdiction=jurisdiction, limit=config["RETRIEVAL_MAX_CHUNKS"])
    rankings = [bm25(query, chunks)]
    key = embeddings.model_key()
    if key and chunks:
        if any(chunk.embedding_model != key or not chunk.embedding for chunk in chunks):
            raise ValueError("Kho tài liệu chưa có embedding theo cấu hình hiện tại; hãy lập lại chỉ mục")
        query_vector = embeddings.embed([query], query=True)[0]
        rankings.append(vectorstore.search(query_vector, chunks, key, config["SEMANTIC_MIN_SCORE"]))
    results = []
    for chunk, score in fuse(rankings, top_k):
        doc = chunk.document
        results.append(RetrievedChunk(
            chunk_id=chunk.id, document_id=doc.id, content=chunk.content,
            score=score, source_url=doc.citation_url, google_file_url=doc.google_file_url, page_number=chunk.page_number,
            section=chunk.section, title=doc.title, jurisdiction=doc.jurisdiction,
            procedure_id=procedure_id, content_kind=chunk.content_kind,
            effective_from=doc.effective_from.isoformat() if doc.effective_from else None,
            effective_until=doc.effective_until.isoformat() if doc.effective_until else None,
        ))
    return results
