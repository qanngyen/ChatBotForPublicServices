import re

from flask import abort
from sqlalchemy import or_, select

from ai.text import normalize, PROCEDURE_STOP_WORDS as GENERIC
from extensions import db
from models.document import Document
from models.procedure import Procedure, ProcedureChunk, ProcedureDocument, ProcedureRequirement, ProcedureStep
from schemas.drive import drive_reference

FIELDS = ("code", "name", "aliases", "description", "jurisdiction", "status", "processing_agency", "receiving_agency", "processing_time", "fee", "submission_methods", "result_description", "details_source_document_id")
FOLLOWUP_WORDS = GENERIC | set("thanh phan bao gom can nhung gi vay con nay do no thi la phai nop ban chinh sao so luong may o dau noi co quan tiep nhan giai quyet thoi han gian bao lau le phi mat bao nhieu tien ket qua cach hinh thuc truc tuyen truc tiep nhan ai mot bo cua trinh tu ra cong chung sung".split())


def is_followup(query):
    text = normalize(query)
    terms = set(re.findall(r'\w+', text))
    topic = re.search(r'ho so|giay to|buoc|trinh tu|le phi|\bphi\b|thoi (?:han|gian)|bao lau|co quan|tiep nhan|nop|ket qua|ban (?:chinh|sao)|bao nhieu tien', text)
    return bool(topic and terms and terms <= FOLLOWUP_WORDS)


def resolve_chat(query, history, *, procedure_id=None, jurisdiction=None):
    result = resolve(query, procedure_id=procedure_id, jurisdiction=jurisdiction)
    # A new named procedure or an ambiguity takes precedence over old context.
    if procedure_id or result['status'] != 'not_found' or not is_followup(query):
        return result
    previous = next((message for message in reversed(history) if message['role'] == 'assistant'), None)
    if previous and previous.get('procedure_id'):
        return resolve(query, procedure_id=previous['procedure_id'], jurisdiction=jurisdiction)
    return result


def require_procedure(procedure_id):
    procedure = db.session.get(Procedure, procedure_id)
    if procedure is None:
        abort(404, description="Không tìm thấy thủ tục")
    return procedure


def serialize(procedure):
    result = {"id": procedure.id, **{key: getattr(procedure, key) for key in FIELDS}}
    result["documents"] = [{"document_id": link.document_id, "role": link.role, "title": link.document.title, "google_file_url": link.document.google_file_url, "chunk_ids": [scope.chunk_id for scope in procedure.chunk_links if scope.chunk.document_id == link.document_id]} for link in procedure.document_links]
    result["steps"] = [{key: getattr(step, key) for key in ("id", "step_number", "name", "description", "responsible_agency", "processing_time", "source_document_id", "source_chunk_id")} for step in procedure.steps]
    result["requirements"] = [{key: getattr(item, key) for key in ("id", "name", "description", "quantity", "is_required", "document_format", "notes", "display_order", "source_document_id", "source_chunk_id")} for item in procedure.requirements]
    return result


def save(payload, procedure=None):
    if payload.status == 'active' and not payload.documents:
        raise ValueError('Cần tài liệu nguồn đã chọn để công bố thủ tục.')
    duplicate = db.session.scalar(select(Procedure).where(Procedure.code == payload.code))
    if duplicate and (procedure is None or duplicate.id != procedure.id):
        abort(409, description="Mã thủ tục đã tồn tại")
    documents, scopes = {}, {}
    for link in payload.documents:
        document = db.session.get(Document, link.document_id)
        if document is None:
            raise ValueError("Tài liệu nguồn không tồn tại")
        if not document.citation_url:
            raise ValueError("Tài liệu chưa có tệp nguồn hoặc link nguồn hợp lệ")
        if document.google_file_url:
            drive_reference(document.google_file_url)
        documents[document.id] = document
        available = {chunk.id for chunk in document.chunks}
        chosen = set(link.chunk_ids) if link.chunk_ids is not None else available
        if not chosen or not chosen <= available:
            raise ValueError("Phạm vi chunk phải thuộc tài liệu nguồn và không rỗng")
        scopes[document.id] = chosen

    def validate_source(document_id, chunk_id=None):
        if document_id not in documents:
            raise ValueError("Mỗi dữ kiện phải dẫn tài liệu đã liên kết với thủ tục")
        if chunk_id and chunk_id not in scopes[document_id]:
            raise ValueError("Chunk dẫn nguồn phải thuộc phạm vi đã gắn cho thủ tục")

    for item in [*payload.steps, *payload.requirements]:
        validate_source(item.source_document_id, item.source_chunk_id)
    if payload.details_source_document_id:
        validate_source(payload.details_source_document_id)

    if procedure is None:
        procedure = Procedure()
        db.session.add(procedure)
    else:
        procedure.steps.clear()
        procedure.requirements.clear()
        db.session.flush()
        procedure.chunk_links.clear()
        procedure.document_links.clear()
        db.session.flush()
    for key in FIELDS:
        setattr(procedure, key, getattr(payload, key))
    db.session.flush()
    procedure.document_links = [ProcedureDocument(document_id=link.document_id, role=link.role) for link in payload.documents]
    procedure.chunk_links = [ProcedureChunk(chunk_id=chunk_id) for selected in scopes.values() for chunk_id in sorted(selected)]
    db.session.flush()  # Linked-source FKs must exist before facts are inserted.
    procedure.steps = [ProcedureStep(**step.model_dump()) for step in payload.steps]
    procedure.requirements = [ProcedureRequirement(**item.model_dump()) for item in payload.requirements]
    db.session.commit()
    return procedure


def resolve(query, *, procedure_id=None, jurisdiction=None):
    statement = select(Procedure).where(Procedure.status == "active")
    if jurisdiction:
        statement = statement.where(or_(Procedure.jurisdiction.is_(None), Procedure.jurisdiction == jurisdiction))
    catalog = list(db.session.scalars(statement.order_by(Procedure.code)))
    if procedure_id:
        selected = next((procedure for procedure in catalog if procedure.id == procedure_id), None)
        return {"status": "matched" if selected else "not_found", "procedure": selected, "candidates": []}
    text = normalize(query)
    exact = []
    ranked = []
    query_terms = set(re.findall(r"\w+", text)) - GENERIC
    for procedure in catalog:
        names = [procedure.name, *procedure.aliases]
        code = normalize(procedure.code)
        if re.search(r"(?<!\w)" + re.escape(code) + r"(?!\w)", text) or any(re.search(r"(?<!\w)" + re.escape(normalize(name)) + r"(?!\w)", text) for name in names):
            exact.append(procedure)
            continue
        best = 0
        for name in names:
            terms = set(re.findall(r"\w+", normalize(name))) - GENERIC
            common = terms & query_terms
            # Ignore a shared generic syllable; small, distinctive aliases may match.
            if common and (len(common) >= 2 or len(terms) == 1):
                best = max(best, 2 * len(common) / (len(terms) + len(query_terms)))
        if best >= 0.45:
            ranked.append((procedure, best))
    matches = exact
    if not matches and ranked:
        ranked.sort(key=lambda item: (-item[1], item[0].code))
        matches = [procedure for procedure, score in ranked if score >= ranked[0][1] - 0.15]
    if len(matches) == 1:
        return {"status": "matched", "procedure": matches[0], "candidates": []}
    return {"status": "ambiguous" if matches else "not_found", "procedure": None, "candidates": [procedure.summary() for procedure in matches[:8]]}
