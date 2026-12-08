"""Staff workflows for document indexing and procedure drafts."""

from hashlib import sha256
from threading import Lock

from sqlalchemy import delete, or_, select
from werkzeug.exceptions import abort

from models import PROCEDURE_NAME_MAX_LENGTH, Document, Draft, Procedure, db, new_id
from services import commit
from services.ingestion.documents import read_source, structure, vectorize
from services.ingestion.layout import CODE
from services.rag.extraction import extract_field, recover_value
from services.rag.knowledge import FIELDS, KNOWLEDGE_KEY, PROCESS_FIELD, build_knowledge, load_knowledge, store_knowledge
from services.rag.retrieval import Search, reference_id, visible_rows

upload_lock = Lock()
write_lock = Lock()


def required_text(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        abort(400, description=f"{label} phải có từ 1 đến {maximum} ký tự.")
    return value.strip()


def procedure_catalog_fields(payload):
    fields = {}
    for key, label, maximum in (("group", "Nhóm thủ tục", 200),
                                ("applicable_subjects", "Đối tượng áp dụng", 4000)):
        if key in payload:
            value = payload[key]
            fields[key] = "" if isinstance(value, str) and not value.strip() else required_text(value, label, maximum)
    if "common_situations" in payload:
        situations = payload["common_situations"]
        if not isinstance(situations, list) or len(situations) > 12:
            abort(400, description="Nhập tối đa 12 tình huống phổ biến.")
        fields["common_situations"] = list(dict.fromkeys(
            required_text(item, "Tình huống phổ biến", 300) for item in situations
        ))
    return fields


def upload_document(title, filename, data):
    digest = sha256(data).hexdigest()
    if not upload_lock.acquire(blocking=False):
        abort(409, description="Một tài liệu đang được vector hóa. Hãy thử lại sau.")
    try:
        doc = db.session.scalar(select(Document).where(
            Document.title == title, or_(Document.metadata_fields["pending_upload"].as_string() == digest,
                                        Document.metadata_fields["_file_digest"].as_string() == digest)))
        if doc and not doc.metadata_fields.get("pending_upload"):
            return doc, 200
        created = doc is None
        if created:
            text, pages, headings = read_source(filename, data)
            header = "\n".join(line for line in text.splitlines()[:15] if line.strip().casefold().startswith("số:"))
            code = CODE.search(title) or CODE.search(header)
            doc = Document(title=title, filename=filename, file=data, text=text, metadata_fields={
                "status": "indexing", "pending_upload": digest, "_file_digest": digest,
                "reference_code": code.group().upper() if code else None,
            })
            structure(doc, pages, headings)
            db.session.add(doc)
            commit()
        vectorize(doc)
        return doc, 201 if created else 200
    finally:
        upload_lock.release()


def document_links(doc, chunk_ids):
    linked = []
    for procedure in db.session.scalars(select(Procedure).order_by(Procedure.name)):
        members = (procedure.fields.get(KNOWLEDGE_KEY) or {}).get("chunks", {})
        if (doc.id in procedure.source_ids or chunk_ids.intersection(members)
                or any(link["document_id"] == doc.id for link in procedure.fields.get("documents", []))):
            linked.append({"id": procedure.id, "name": procedure.name})
    search = Search(visible_rows())
    references, seen = {}, set()
    for origin in search.documents.get(doc.id, []):
        for ref in origin.span.get("references", []):
            marker = reference_id(doc.id, ref)
            if marker in seen:
                continue
            seen.add(marker)
            targets = search.target(origin, ref)
            target = targets[0].document if targets else None
            if target and target.id == doc.id:
                continue
            key = target.id if target else marker
            entry = references.setdefault(key, {"id": key, "citations": [],
                                                 "document": target})
            if ref["citation"] not in entry["citations"]:
                entry["citations"].append(ref["citation"])
    return linked, references.values()


def latest_draft(procedure_id):
    return db.session.scalar(select(Draft).where(Draft.procedure_id == procedure_id)
                             .order_by(Draft.created_at.desc(), Draft.id.desc())
                             .execution_options(populate_existing=True))


def draft_values(draft):
    return {field: recover_value(value) if isinstance(value, str) and
            draft.evidence.get("field_warnings", {}).get(field) == "invalid_format" else value
            for field, value in draft.proposal.items()}


def create_procedure(payload):
    name = required_text(payload.get("name"), "Tên thủ tục", PROCEDURE_NAME_MAX_LENGTH)
    procedure = Procedure(name=name, code="TT-" + new_id().upper(), fields={
        "status": "draft", "aliases": [], "documents": [], "steps": [],
        "requirements": [], "submission_methods": [], **procedure_catalog_fields(payload),
    })
    db.session.add(procedure)
    commit()
    return procedure


def update_procedure_catalog(procedure_id, payload):
    updates = procedure_catalog_fields(payload)
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, with_for_update=True)
        procedure.fields = {**procedure.fields, **updates}
        commit()
    return procedure


def publish_procedure(procedure_id):
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, with_for_update=True)
        if procedure.fields.get("status") != "active":
            procedure.fields = {**procedure.fields, "status": "active"}
            commit()
        return procedure


def delete_procedure(procedure_id):
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id)
        db.session.execute(delete(Draft).where(Draft.procedure_id == procedure.id))
        db.session.delete(procedure)
        commit()


def create_knowledge(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    snapshot = build_knowledge(procedure)
    if "procedure" not in snapshot["chunks"].values():
        abort(422, description="Chưa tìm được vùng thủ tục phù hợp. Hãy kiểm tra thông tin danh mục và các tài liệu đã vector hóa.")
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, populate_existing=True)
        if not store_knowledge(procedure, snapshot):
            abort(409, description="Nguồn đã thay đổi trong lúc xây bộ tri thức. Hãy thử lại.")
        commit()
    return procedure


def generate_draft(procedure_id, payload):
    procedure = db.get_or_404(Procedure, procedure_id)
    snapshot = procedure.fields.get(KNOWLEDGE_KEY) or {}
    if not snapshot.get("chunks"):
        abort(409, description="Hãy tạo bộ tri thức cho thủ tục trước.")
    signature = snapshot["signature"]
    existing = latest_draft(procedure_id)
    existing_id = existing.id if existing else None
    current = existing if existing and existing.evidence.get("knowledge") == signature else None
    index = current.evidence["completed"] if current else 0
    expected = current.evidence if current else None
    retry_process = payload.get("retry_process") is True
    if retry_process:
        if index != len(FIELDS):
            abort(409, description="Hãy xử lý các trường trước rồi tổng hợp quy trình.")
        index -= 1
    elif index == len(FIELDS):
        return current
    if not retry_process and payload.get("completed", 0) != index:
        if current:
            return current
        abort(409, description="Bộ tri thức đã thay đổi. Hãy mở lại thủ tục.")
    values = draft_values(current) if current else {}
    refs = dict(current.evidence["field_sources"]) if current else {}
    warnings = dict(current.evidence.get("field_warnings", {})) if current else {}
    field = list(FIELDS)[index]
    if payload.get("skip") is True:
        warnings[field] = "skipped"
    else:
        search, roles = (None, {}) if field == PROCESS_FIELD else load_knowledge(procedure)
        if search is not None and not search.items:
            abort(409, description="Bộ tri thức không còn đoạn nguồn khả dụng. Hãy xây lại bộ tri thức.")
        field, value, citations, warning = extract_field(procedure, search, roles, index, values)
        values[field] = value
        refs[field] = citations
        warnings.pop(field, None)
        if warning:
            warnings[field] = warning
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, populate_existing=True)
        latest = latest_draft(procedure_id)
        if ((procedure.fields.get(KNOWLEDGE_KEY) or {}).get("signature") != signature
                or (latest.id if latest else None) != existing_id
                or (current and latest.evidence != expected)):
            abort(409, description="Tiến độ đã thay đổi. Hãy mở lại bản nháp.")
        draft = latest if current else Draft(procedure_id=procedure_id, proposal={}, evidence={})
        draft.proposal = values
        draft.evidence = {"knowledge": signature, "completed": index + 1,
                          "field_sources": refs, "field_warnings": warnings}
        db.session.add(draft)
        commit()
    return draft


def decide_draft(procedure_id, draft_id, decision, *, allow_partial=False):
    if decision not in {"approve", "reject"}:
        abort(404)
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id)
        draft = latest_draft(procedure.id)
        if not draft or draft.id != draft_id:
            abort(404)
        if decision == "approve":
            partial = allow_partial and bool(draft.proposal)
            if (not (draft.evidence.get("completed") == len(FIELDS) or partial)
                    or draft.evidence.get("knowledge") != (procedure.fields.get(KNOWLEDGE_KEY) or {}).get("signature")):
                abort(409, description="Bản nháp chưa hoàn tất hoặc bộ tri thức đã thay đổi.")
            refs = {field: quotes for field, quotes in draft.evidence["field_sources"].items() if quotes}
            fields = {**procedure.fields, **draft_values(draft), "status": "active",
                      "field_sources": {**procedure.fields.get("field_sources", {}), **refs}}
            if "process_description" in draft.proposal:
                fields["process_steps"] = []
            for field in draft.proposal.keys() - refs.keys():
                fields["field_sources"].pop(field, None)
            procedure.fields = fields
        db.session.delete(draft)
        commit()
    return procedure
