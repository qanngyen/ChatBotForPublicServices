from hashlib import sha256
from pathlib import PureWindowsPath
from threading import Lock

from flask import Blueprint, abort, jsonify, request
from sqlalchemy import delete, or_, select

from extensions import db
from ingestion.documents import read_source, structure, vectorize
from ingestion.layout import CODE
from models.knowledge import PROCEDURE_NAME_MAX_LENGTH, Chunk, Document, Draft, Procedure, new_id
from rag.extraction import FIELDS, extract_field, recover_value
from rag.knowledge import KNOWLEDGE_KEY, build_knowledge, load_knowledge, store_knowledge
from rag.pipeline import procedure_text
from rag.retrieval import Search, reference_id, visible_rows
from routes.knowledge import body, commit, page
from services.auth_service import require_staff

bp = Blueprint("manage", __name__)
bp.before_request(require_staff)
upload_lock = Lock()
write_lock = Lock()


def required_text(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        abort(400, description=f"{label} phải có từ 1 đến {maximum} ký tự.")
    return value.strip()


def document_item(doc):
    return {"id": doc.id, "title": doc.title, "filename": doc.filename,
            "status": "indexing" if doc.metadata_fields.get("pending_upload") else doc.metadata_fields.get("status"),
            "file_url": f"/api/documents/{doc.id}/file"}


@bp.get("/manage/documents")
def documents():
    rows = db.session.scalars(select(Document).order_by(Document.title, Document.id)).all()
    return jsonify(documents=[document_item(doc) for doc in page(rows)], total=len(rows))


@bp.get("/manage/documents/<document_id>")
def document_detail(document_id):
    doc = db.get_or_404(Document, document_id)
    chunk_ids = set(db.session.scalars(select(Chunk.id).where(Chunk.document_id == doc.id)))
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
                                                 "document": document_item(target) if target else None})
            if ref["citation"] not in entry["citations"]:
                entry["citations"].append(ref["citation"])
    return jsonify(document={**document_item(doc), "chunk_count": len(chunk_ids),
                             "procedures": linked, "references": list(references.values())})


@bp.post("/manage/documents")
def upload():
    title = required_text(request.form.get("title"), "Tên tài liệu", 300)
    file = request.files.get("file")
    if not file or not file.filename:
        abort(400, description="Hãy chọn tệp tài liệu.")
    filename = PureWindowsPath(file.filename).name[:300]
    data = file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        abort(413, description="Kích thước tệp vượt quá 20 MB.")
    digest = sha256(data).hexdigest()
    if not upload_lock.acquire(blocking=False):
        abort(409, description="Một tài liệu đang được vector hóa. Hãy thử lại sau.")
    try:
        doc = db.session.scalar(select(Document).where(
            Document.title == title, or_(Document.metadata_fields["pending_upload"].as_string() == digest,
                                        Document.metadata_fields["_file_digest"].as_string() == digest)))
        if doc and not doc.metadata_fields.get("pending_upload"):
            return jsonify(document=document_item(doc))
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
        return jsonify(document=document_item(doc)), 201 if created else 200
    finally:
        upload_lock.release()


def latest_draft(procedure_id):
    return db.session.scalar(select(Draft).where(Draft.procedure_id == procedure_id)
                             .order_by(Draft.created_at.desc(), Draft.id.desc())
                             .execution_options(populate_existing=True))


def draft_values(draft):
    return {field: recover_value(value) if isinstance(value, str) and
            draft.evidence.get("field_warnings", {}).get(field) == "invalid_format" else value
            for field, value in draft.proposal.items()}


def draft_item(draft):
    return {"id": draft.id, "completed": draft.evidence["completed"], "total": len(FIELDS),
            "values": draft_values(draft), "field_warnings": draft.evidence.get("field_warnings", {})}


def knowledge_summary(procedure):
    stored = procedure.fields.get(KNOWLEDGE_KEY) or {}
    groups = list(stored.get("chunks", {}).values())
    return {"procedure": groups.count("procedure"), "shared": groups.count("shared")} if groups else None


@bp.get("/manage/procedures")
def procedures():
    rows = db.session.scalars(select(Procedure).order_by(Procedure.name, Procedure.id)).all()
    return jsonify(procedures=[{"id": row.id, "name": row.name, "description": row.fields.get("description"),
                                "status": row.fields.get("status", "draft")}
                               for row in page(rows)], total=len(rows))


@bp.post("/manage/procedures")
def create_procedure():
    payload = body()
    name = required_text(payload.get("name"), "Tên thủ tục", PROCEDURE_NAME_MAX_LENGTH)
    description = required_text(payload.get("description"), "Mô tả thủ tục", 5000)
    procedure = Procedure(name=name, code="TT-" + new_id().upper(), fields={
        "description": description, "status": "draft", "aliases": [], "documents": [], "steps": [],
        "requirements": [], "submission_methods": [],
    })
    db.session.add(procedure)
    commit()
    return jsonify(procedure=procedure.public()), 201


@bp.get("/manage/procedures/<procedure_id>")
def procedure_detail(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    draft = latest_draft(procedure_id)
    stored = procedure.fields.get(KNOWLEDGE_KEY) or {}
    return jsonify(procedure=procedure.public(), knowledge=knowledge_summary(procedure),
                   draft=draft_item(draft) if draft and draft.evidence.get("knowledge") == stored.get("signature")
                   and "completed" in draft.evidence else None)


@bp.post("/manage/procedures/<procedure_id>/publish")
def publish_procedure(procedure_id):
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, with_for_update=True)
        if procedure.fields.get("status") != "active":
            procedure.fields = {**procedure.fields, "status": "active"}
            commit()
        return jsonify(procedure=procedure.public())


@bp.delete("/manage/procedures/<procedure_id>")
def delete_procedure(procedure_id):
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id)
        db.session.execute(delete(Draft).where(Draft.procedure_id == procedure.id))
        db.session.delete(procedure)
        commit()
    return "", 204


@bp.post("/manage/procedures/<procedure_id>/knowledge")
def create_knowledge(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    snapshot = build_knowledge(procedure, procedure_text(procedure))
    if "procedure" not in snapshot["chunks"].values():
        abort(422, description="Chưa tìm được vùng thủ tục phù hợp. Hãy kiểm tra tên, mô tả và các tài liệu đã vector hóa.")
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id, populate_existing=True)
        if not store_knowledge(procedure, snapshot):
            abort(409, description="Nguồn đã thay đổi trong lúc xây bộ tri thức. Hãy thử lại.")
        commit()
    return jsonify(knowledge=knowledge_summary(procedure))


@bp.post("/manage/procedures/<procedure_id>/draft")
def generate_draft(procedure_id):
    payload = body()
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
        return jsonify(draft=draft_item(current))
    if not retry_process and payload.get("completed", 0) != index:
        if current:
            return jsonify(draft=draft_item(current))
        abort(409, description="Bộ tri thức đã thay đổi. Hãy mở lại thủ tục.")
    values = draft_values(current) if current else {}
    refs = dict(current.evidence["field_sources"]) if current else {}
    warnings = dict(current.evidence.get("field_warnings", {})) if current else {}
    if payload.get("skip") is True:
        warnings[list(FIELDS)[index]] = "skipped"
    else:
        search, roles = (None, {}) if list(FIELDS)[index] == "process_description" else load_knowledge(procedure)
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
    return jsonify(draft=draft_item(draft))


@bp.post("/manage/procedures/<procedure_id>/draft/<draft_id>/<decision>")
def decide_draft(procedure_id, draft_id, decision):
    if decision not in {"approve", "reject"}:
        abort(404)
    with write_lock:
        procedure = db.get_or_404(Procedure, procedure_id)
        draft = latest_draft(procedure.id)
        if not draft or draft.id != draft_id:
            abort(404)
        if decision == "approve":
            partial = body().get("allow_partial") is True and bool(draft.proposal)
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
    return jsonify(procedure=procedure.public())
