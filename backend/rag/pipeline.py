"""Answer with source passages."""

import re

from sqlalchemy import select
from werkzeug.exceptions import HTTPException

from extensions import db
from models.knowledge import Chunk, Procedure
from rag.knowledge import KNOWLEDGE_KEY, load_knowledge
from rag.prompts import read_prompt
from rag.remote import generate, progress
from rag.retrieval import contains_phrase, cosine, optional_embed, terms, visible_rows

def procedure_text(procedure):
    return f"{procedure.name}. {(procedure.fields.get('description') or '')[:1200]}"


def active_procedures():
    return [p for p in db.session.scalars(select(Procedure).order_by(Procedure.name))
            if p.fields.get("status") == "active"]


def resolve_procedure(question, history, catalog, *, as_of=None, jurisdiction=None):
    names = {p.id: [p.name, p.code, *p.fields.get("aliases", [])] for p in catalog}
    exact = [p for p in catalog if any(contains_phrase(question, name) for name in names[p.id])]
    if exact:
        return (exact[0], []) if len(exact) == 1 else (None, exact[:3])
    query = set(terms(question))
    ranked = sorted(((len(query & set(terms(p.name))), p) for p in catalog),
                    key=lambda pair: (-pair[0], pair[1].code))
    previous = next((message.procedure_id for message in reversed(history) if message.procedure_id), None)
    best = ranked[0][0] if ranked else 0
    prior = next((p for p in catalog if p.id == previous), None)
    followup = any(contains_phrase(question, part)
                   for part in ("thủ tục này", "hồ sơ này", "phí", "lệ phí", "bao lâu", "thời hạn", "nộp ở đâu", "còn"))
    if prior and followup and (not best or ranked[0][1].id == prior.id):
        return prior, []
    stored = [(p, p.fields[KNOWLEDGE_KEY]) for p in catalog if p.fields.get(KNOWLEDGE_KEY)]
    by_chunk = {}
    for procedure, knowledge in stored:
        for chunk_id, role in knowledge["chunks"].items():
            if role == "procedure":
                by_chunk.setdefault(chunk_id, []).append(procedure.id)
    if by_chunk:
        vector, = optional_embed([question])
        if vector:
            scores = {}
            for chunk, _ in visible_rows(Chunk.id.in_(by_chunk), as_of=as_of, jurisdiction=jurisdiction):
                score = cosine(vector, chunk.vector)
                for procedure_id in by_chunk[chunk.id]:
                    scores[procedure_id] = max(scores.get(procedure_id, 0), score)
            semantic = sorted(((scores.get(p.id, 0), p) for p in catalog),
                              key=lambda pair: (-pair[0], pair[1].code))
            top = semantic[0][0]
            runner_up = semantic[1][0] if len(semantic) > 1 else 0
            if top >= 0.55 and top - runner_up >= 0.08:
                return semantic[0][1], []
            if top >= 0.55 and not best:
                return None, [p for score, p in semantic[:3] if score >= max(0.55, top - 0.08)]
    return None, [p for score, p in ranked[:3] if score >= max(1, best - 1)]


def answer(question, history, selected, *, as_of=None, jurisdiction=None):
    progress("Hội thoại", 0, 3)
    if selected is None:
        catalog = active_procedures()
        if not catalog:
            progress("Hội thoại: danh mục trống", 3, 3)
            return "Chưa có thủ tục trong danh mục để tra cứu.", [], {}, None
        selected, suggestions = resolve_procedure(question, history, catalog, as_of=as_of, jurisdiction=jurisdiction)
        if selected is None:
            progress("Hội thoại: cần xác định thủ tục", 3, 3)
            return "Bạn có thể cho biết tên thủ tục cần tra cứu không?", [], {
                "candidates": [p.public() for p in suggestions]}, None
    progress("Xác định thủ tục", 1, 3)
    title = procedure_text(selected)
    search, roles = load_knowledge(selected, as_of=as_of, jurisdiction=jurisdiction)
    term = f"{title}. {question}"
    vector, = optional_embed([term]) if search.items else [None]
    sources = search.context(term, vector, roles, focus=question)
    progress("Tìm và ghép nguồn trong bộ tri thức thủ tục", 2, 3)
    if sources:
        recent = [{"role": msg.role, "content": msg.content[:500]} for msg in history[-4:]]
        try:
            text = generate(
                read_prompt("answer"),
                {"question": question, "procedure": selected.name, "as_of": as_of,
                 "history": recent, "sources": sources},
                thinking=True, max_tokens=3000,
            )
        except HTTPException as error:
            if error.code not in (502, 503):
                raise
            text = "Qwen hiện chưa sẵn sàng. Bạn có thể xem các đoạn nguồn đã tìm được bên dưới."
        citations = re.findall(r"\[(\d+)\]", text)
        valid = {str(source["citation"]) for source in sources}
        if citations and any(citation not in valid for citation in citations):
            text = "Câu trả lời chưa có trích dẫn hợp lệ. Bạn có thể xem các đoạn nguồn bên dưới."
    else:
        text = ("Chưa có đoạn tài liệu phù hợp trong bộ tri thức của thủ tục này."
                if roles else "Thủ tục này chưa có bộ tri thức để tra cứu.")
    progress("Hội thoại", 3, 3)
    return text, sources, {"procedure": selected.public()}, selected.id
