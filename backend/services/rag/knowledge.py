"""Persist the chunk membership of a procedure and reuse its indexed vectors."""

import json
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy import select

from models import Chunk, Document, Procedure, db
from services.rag.remote import progress
from services.rag.retrieval import Search, cosine, normalized, optional_embed, terms, visible_rows

KNOWLEDGE_KEY = "_knowledge"
PROCESS_FIELD = "process_description"

# Keep the order used by the extraction drafts.
FIELDS = {
    "applicable_subjects": "Đối tượng được đăng ký thực hiện thủ tục",
    "prerequisites": "Điều kiện thực hiện thủ tục",
    "fee": "Lệ phí, mức thu, điều kiện miễn giảm và thời điểm nộp nếu có",
    "processing_time": "Các mốc thời gian từ lúc tiếp nhận đến khi trả kết quả cuối cùng",
    "required_documents": "Hồ sơ cần chuẩn bị, giấy tờ và biểu mẫu",
    "receiving_agency": "Cơ quan nhận hồ sơ và cách nộp nếu nguồn quy định",
    PROCESS_FIELD: "Tổng hợp quy trình thực hiện từ chuẩn bị hồ sơ đến nhận kết quả",
}


def procedure_context(procedure):
    fields = procedure.fields
    return {
        "group": fields.get("group") or "",
        "applicable_subjects": (fields.get("applicable_subjects") or "")[:4000],
        "common_situations": fields.get("common_situations") or [],
    }


def active_procedures():
    query = select(Procedure).where(Procedure.fields["status"].as_string() == "active")
    return db.session.scalars(query.order_by(Procedure.name)).all()


def procedure_text(procedure):
    context = procedure_context(procedure)
    details = (
        ("Nhóm thủ tục", context["group"]),
        ("Đối tượng áp dụng", context["applicable_subjects"]),
        ("Tình huống phổ biến", "; ".join(context["common_situations"])),
    )
    parts = [procedure.name]
    parts.extend(f"{label}: {value}" for label, value in details if value)
    return ". ".join(parts)


def knowledge_documents():
    metadata = Document.metadata_fields
    return db.session.execute(select(
        Document.id, Document.title, metadata["status"].as_string(), metadata["jurisdiction"].as_string(),
        metadata["effective_from"].as_string(), metadata["effective_until"].as_string(),
        metadata["pending_upload"].as_string(), metadata["_knowledge_revision"].as_string(),
    ).order_by(Document.id)).all()


def knowledge_signature(procedure, as_of=None, jurisdiction=None, *, documents=None):
    jurisdiction = jurisdiction or procedure.fields.get("jurisdiction")
    effective_date = as_of or datetime.now(timezone(timedelta(hours=7))).date().isoformat()
    eligible = [list(row) for row in (knowledge_documents() if documents is None else documents) if row[2] == "active"
                and (not jurisdiction or not row[3] or normalized(jurisdiction) == normalized(row[3]))
                and (not row[4] or row[4] <= effective_date) and (not row[5] or row[5] >= effective_date)]
    state = [2, procedure.name, procedure_context(procedure), sorted(procedure.source_ids),
             as_of, jurisdiction, eligible]
    return sha256(json.dumps(state, ensure_ascii=False).encode("utf-8")).hexdigest()


def load_knowledge(procedure, *, as_of=None, jurisdiction=None):
    roles = (procedure.fields.get(KNOWLEDGE_KEY) or {}).get("chunks", {})
    jurisdiction = jurisdiction or procedure.fields.get("jurisdiction")
    return Search(visible_rows(Chunk.id.in_(roles), as_of=as_of, jurisdiction=jurisdiction)), roles


def procedure_evidence(question, catalog, *, as_of=None, jurisdiction=None):
    owners = {}
    for procedure in catalog:
        roles = (procedure.fields.get(KNOWLEDGE_KEY) or {}).get("chunks", {})
        place = jurisdiction or procedure.fields.get("jurisdiction")
        for chunk_id, role in roles.items():
            if role == "procedure":
                owners.setdefault(chunk_id, []).append((procedure.id, normalized(place) if place else None))
    if not owners:
        return {}
    rows = list(visible_rows(Chunk.id.in_(owners), as_of=as_of, jurisdiction=jurisdiction))
    if not rows:
        return {}
    vector, = optional_embed([question])
    query = set(terms(question))
    best = {}
    for chunk, document in rows:
        place = document.metadata_fields.get("jurisdiction")
        place = normalized(place) if place else None
        similarity = cosine(vector, chunk.vector) if vector and len(vector) == len(chunk.vector or []) else 0
        overlap = len(query & set(terms(chunk.content))) / max(1, len(query))
        rank = (similarity, overlap)
        for procedure_id, scope in owners[chunk.id]:
            if scope and place and scope != place:
                continue
            if rank > best.get(procedure_id, ((0, 0), ""))[0]:
                best[procedure_id] = (rank, chunk.content[:1200])
    return best


def build_knowledge(procedure):
    title = procedure_text(procedure)
    jurisdiction = procedure.fields.get("jurisdiction")
    signature = knowledge_signature(procedure)
    progress("Xây dựng bộ tri thức thủ tục", 0, 2)
    corpus = Search(visible_rows(jurisdiction=jurisdiction))
    vector, = optional_embed([title]) if corpus.items else [None]
    seeds = corpus.seeds(procedure.name, title, vector, procedure.source_ids)
    progress("Tìm vùng thủ tục", 1, 2)
    roles = corpus.knowledge(seeds, procedure.name)
    snapshot = {"signature": signature, "chunks": roles,
                "roots": list(dict.fromkeys([*procedure.source_ids, *(seed.document.id for seed in seeds)]))}
    progress("Lưu phạm vi nguồn thủ tục", 2, 2)
    return snapshot


def store_knowledge(procedure, snapshot):
    if snapshot["signature"] != knowledge_signature(procedure):
        return False
    if procedure.fields.get(KNOWLEDGE_KEY) != snapshot:
        procedure.fields = {**procedure.fields, KNOWLEDGE_KEY: snapshot}
    return True
