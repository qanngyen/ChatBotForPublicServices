"""Build canonical steps/requirements with per-item source provenance."""
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import current_app

from repositories.chunk_repository import eligible_chunks
from schemas.retrieval import RetrievedChunk


def build(procedure, ranked_chunks, *, jurisdiction=None, as_of=None):
    as_of = as_of or datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
    eligible = eligible_chunks(procedure_id=procedure.id, as_of=as_of, jurisdiction=jurisdiction, limit=current_app.config["RETRIEVAL_MAX_CHUNKS"])
    chunk_map = {chunk.id: chunk for chunk in eligible}
    documents = {chunk.document_id: chunk.document for chunk in eligible}
    sources = [chunk.model_dump() for chunk in ranked_chunks]
    source_keys = {source["chunk_id"]: index + 1 for index, source in enumerate(sources)}

    def evidence(document_id, chunk_id=None):
        if document_id not in documents or (chunk_id and (chunk_id not in chunk_map or chunk_map[chunk_id].document_id != document_id)):
            return None
        key = chunk_id or "document:" + document_id
        if key not in source_keys:
            doc = documents[document_id]
            chunk = chunk_map.get(chunk_id)
            sources.append(RetrievedChunk(
                chunk_id=key, document_id=doc.id, procedure_id=procedure.id,
                content=chunk.content if chunk else "Dữ liệu cấu trúc do người quản lý nhập và gắn nguồn từ tài liệu này; chưa có vị trí trang cụ thể.",
                title=doc.title, source_url=doc.citation_url, google_file_url=doc.google_file_url,
                page_number=chunk.page_number if chunk else None,
                section=chunk.section if chunk else None, jurisdiction=doc.jurisdiction,
                effective_from=str(doc.effective_from) if doc.effective_from else None,
                effective_until=str(doc.effective_until) if doc.effective_until else None,
                content_kind=chunk.content_kind if chunk else "structured",
                evidence_type="chunk" if chunk else "document",
            ).model_dump())
            source_keys[key] = len(sources)
        return source_keys[key]

    steps, requirements = [], []
    for step in procedure.steps:
        citation = evidence(step.source_document_id, step.source_chunk_id)
        if citation:
            steps.append({"number": step.step_number, "name": step.name, "description": step.description, "responsible_agency": step.responsible_agency, "processing_time": step.processing_time, "citation": citation})
    for item in procedure.requirements:
        citation = evidence(item.source_document_id, item.source_chunk_id)
        if citation:
            requirements.append({"name": item.name, "description": item.description, "quantity": item.quantity, "is_required": item.is_required, "document_format": item.document_format, "notes": item.notes, "citation": citation})
    details = {}
    citation = evidence(procedure.details_source_document_id) if procedure.details_source_document_id else None
    if citation:
        details = {key: getattr(procedure, key) for key in ("processing_agency", "receiving_agency", "processing_time", "fee", "submission_methods", "result_description") if getattr(procedure, key)}
        if details:
            details["citation"] = citation
    for index, source in enumerate(sources, 1):
        source["citation"] = index
    return sources, {"procedure": procedure.summary(), "steps": steps, "requirements": requirements, "details": details, "as_of": as_of.isoformat()}


def source_footer(sources):
    return "\n\nNguồn tài liệu:\n" + "\n".join(f"[{source['citation']}] {source['title']}: {source.get('google_file_url') or source.get('source_url')}" for source in sources)


def render(data, sources):
    lines = [f"Thủ tục: {data['procedure']['name']} ({data['procedure']['code']})", "", "1. Các bước thực hiện"]
    if data["steps"]:
        for step in data["steps"]:
            text = f"Bước {step['number']}: {step['name']}"
            if step["description"]:
                text += " — " + step["description"]
            if step["responsible_agency"]:
                text += "; cơ quan: " + step["responsible_agency"]
            if step["processing_time"]:
                text += "; thời gian: " + step["processing_time"]
            lines.append(text + f" [{step['citation']}]")
    else:
        excerpts = [source for source in sources if source["content_kind"] == "steps"]
        lines.extend([f"Trích tài liệu: {source['content']} [{source['citation']}]" for source in excerpts] or ["Chưa có dữ liệu nguồn cho mục này."])
    lines.extend(["", "2. Hồ sơ cần chuẩn bị"])
    if data["requirements"]:
        for item in data["requirements"]:
            text = "- " + item["name"]
            if item["description"]:
                text += " — " + item["description"]
            if item["quantity"] is not None:
                text += f"; số lượng: {item['quantity']}"
            if item["document_format"]:
                text += "; hình thức: " + item["document_format"]
            text += "; " + ("bắt buộc theo nguồn đã nhập" if item["is_required"] else "tùy trường hợp theo nguồn đã nhập")
            if item["notes"]:
                text += "; " + item["notes"]
            lines.append(text + f" [{item['citation']}]")
    else:
        excerpts = [source for source in sources if source["content_kind"] == "requirements"]
        lines.extend([f"Trích tài liệu: {source['content']} [{source['citation']}]" for source in excerpts] or ["Chưa có dữ liệu nguồn cho mục này."])
    lines.extend(["", "3. Cơ quan, thời hạn, lệ phí và kết quả"])
    labels = {"processing_agency": "Cơ quan thực hiện", "receiving_agency": "Nơi tiếp nhận", "processing_time": "Thời hạn", "fee": "Lệ phí", "submission_methods": "Cách nộp", "result_description": "Kết quả"}
    details = data["details"]
    for key, label in labels.items():
        value = details.get(key)
        lines.append(f"- {label}: " + ((", ".join(value) if isinstance(value, list) else value) + f" [{details['citation']}]" if value else "Chưa có dữ liệu nguồn."))
    general = [source for source in sources if source["evidence_type"] == "chunk" and source["content_kind"] not in {"steps", "requirements"}]
    if general:
        lines.extend(["", "Trích đoạn liên quan:"] + [f"[{source['citation']}] {source['content']}" for source in general])
    return "\n".join(lines)
