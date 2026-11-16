from ai import embeddings
from ai.text import normalize


def classify_section(section):
    heading = normalize(section or "")
    for kind, labels in (
        ("requirements", ("thanh phan ho so", "ho so can", "giay to can")),
        ("steps", ("trinh tu", "cac buoc", "buoc ", "quy trinh")),
        ("processing_time", ("thoi han", "thoi gian giai quyet")),
        ("fee", ("le phi", "phi ")),
        ("agency", ("co quan", "noi tiep nhan")),
    ):
        if any(label in heading for label in labels):
            return kind
    return "general"


def embed_chunks(chunks):
    key = embeddings.model_key()
    vectors = embeddings.embed([chunk["content"] for chunk in chunks])
    return [{**chunk, "content_kind": classify_section(chunk.get("section")), "embedding": vectors[index] if vectors else None, "embedding_model": key} for index, chunk in enumerate(chunks)]
