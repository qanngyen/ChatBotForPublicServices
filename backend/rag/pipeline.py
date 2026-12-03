"""Answer with source passages."""

import re

from sqlalchemy import select
from werkzeug.exceptions import HTTPException

from extensions import db
from models.knowledge import Chunk, Procedure
from rag.knowledge import KNOWLEDGE_KEY, load_knowledge
from rag.prompts import read_prompt
from rag.remote import generate, progress
from rag.retrieval import contains_phrase, cosine, optional_embed, retrieve_field, terms, visible_rows

CITATION = r"\[\s*(?:số\s+)?\d+(?:\s*[,;]\s*(?:số\s+)?\d+)*\s*\](?!\()"
CITATION_GROUP = re.compile(rf"{CITATION}(?:[ \t]*(?:[,;][ \t]*)?{CITATION})*", re.IGNORECASE)


def remap_citations(text, passages, sources):
    local = {int(source["citation"]): source for source in passages}
    cited = list(dict.fromkeys(int(number) for group in CITATION_GROUP.finditer(text)
                              for number in re.findall(r"\d+", group[0])))
    invalid = any(number not in local for number in cited)
    # Keep the retrieved passages available if Qwen cannot cite them.
    for source in passages if invalid or not cited else (local[number] for number in cited):
        chunk_id = source["chunk_id"]
        if chunk_id not in sources:
            sources[chunk_id] = {**source, "citation": len(sources) + 1}
    if invalid:
        return None

    def replace(group):
        numbers = dict.fromkeys(sources[local[int(number)]["chunk_id"]]["citation"]
                                for number in re.findall(r"\d+", group[0]))
        return " ".join(f"[{number}]" for number in numbers)

    return CITATION_GROUP.sub(replace, text)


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


def answer_fields(procedure, question, details, as_of, jurisdiction, fields):
    progress("Bộ tri thức thủ tục — Đang nạp chunk", 0, 1)
    search, roles = load_knowledge(procedure, as_of=as_of, jurisdiction=jurisdiction)
    progress(f"Bộ tri thức thủ tục — Đã nạp {len(search.items)} chunk hợp lệ", 1, 1)
    title = procedure_text(procedure)
    sections, sources = [], {}
    for index, (field, label) in enumerate(fields, 1):
        task = f"Trường {index}/{len(fields)} — {label}"
        progress(f"{task} — Đang truy xuất chunk", 0, 2)
        focus = f"{label}. {details}" if details else label
        passages = retrieve_field(search, roles, title, field, focus)
        text = "Chưa tìm thấy nguồn phù hợp cho mục này trong bộ tri thức của thủ tục."
        if passages:
            progress(f"{task} — Tìm được {len(passages)} chunk, đang chờ Qwen", 1, 2)
            instruction = read_prompt("answer")
            if field in {"required_documents", "processing_time", "fee"}:
                instruction += "\n" + read_prompt(field)
            result = "Đã nhận câu trả lời từ Qwen"
            try:
                text = generate(
                    instruction, {"question": question, "requested_field": label,
                                  "procedure": procedure.name, "details": details, "as_of": as_of,
                                  "jurisdiction": jurisdiction or procedure.fields.get("jurisdiction"),
                                  "sources": passages},
                    max_tokens=4096,
                )
            except HTTPException as error:
                if error.code not in (502, 503):
                    raise
                result = f"Qwen trả lỗi HTTP {error.code}"
                text = "Qwen chưa trả được kết quả cho mục này. Bạn có thể xem các đoạn nguồn bên dưới."
            text = remap_citations(text, passages, sources)
            if text is None:
                result = "Qwen trả trích dẫn không hợp lệ"
                text = "Mục này chưa có trích dẫn hợp lệ. Bạn có thể xem các đoạn nguồn bên dưới."
        else:
            result = "Không tìm thấy chunk phù hợp"
        progress(f"{task} — {result}", 2, 2)
        sections.append(f"### {label}\n\n{text}")
        progress("Tra cứu — Số trường đã xử lý", index, len(fields))
    return "\n\n".join(sections), list(sources.values())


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
    query = f"{title}. {question}"
    vector, = optional_embed([query]) if search.items else [None]
    sources = search.context(query, vector, roles, focus=question)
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
