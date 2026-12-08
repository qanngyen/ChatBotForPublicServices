"""HTTP endpoints for staff document and procedure management."""

from pathlib import PureWindowsPath

from flask import abort, jsonify, request
from sqlalchemy import func, select

from controllers import json_body, page_rows, pagination
from models import Chunk, Document, Procedure, db
from services import management
from services.ingestion.layout import LAYOUT_KEY, chunk_location
from services.rag.knowledge import KNOWLEDGE_KEY
from views import document_item, document_outline, document_reference, draft_item, knowledge_summary

def documents():
    rows, total = page_rows(select(Document).order_by(Document.title, Document.id))
    return jsonify(documents=[document_item(doc) for doc in rows], total=total)


def document_detail(document_id):
    doc = db.get_or_404(Document, document_id)
    chunks = db.session.execute(select(Chunk.id, Chunk.position).where(Chunk.document_id == doc.id)
                                .order_by(Chunk.position)).all()
    chunk_ids = {chunk.id for chunk in chunks}
    linked, references = management.document_links(doc, chunk_ids)
    return jsonify(document={**document_item(doc), "chunk_count": len(chunk_ids),
                             "outline": document_outline(doc, (chunk.position for chunk in chunks)),
                             "procedures": linked,
                             "references": [document_reference(item) for item in references]})


def document_chunks(document_id):
    doc = db.get_or_404(Document, document_id)
    offset, limit = pagination(default_limit=25)
    layout = doc.metadata_fields.get(LAYOUT_KEY, {})
    regions, spans = layout.get("regions", []), layout.get("spans", [])
    scope = Chunk.document_id == doc.id
    positions = db.session.scalars(select(Chunk.position).where(scope).order_by(Chunk.position)).all()
    region_id = request.args.get("region", type=int)
    paths = []
    for index, region in enumerate(regions):
        parent = region.get("parent")
        ancestors = paths[parent] if parent is not None else ()
        paths.append((*ancestors, index))
    if region_id is not None:
        if not 0 <= region_id < len(regions):
            abort(404, description="Không tìm thấy đề mục.")
        scope &= Chunk.position.in_([position for position in positions
                                     if position < len(spans) and region_id in paths[spans[position]["region"]]])
    total = db.session.scalar(select(func.count()).select_from(Chunk).where(scope))
    rows = db.session.execute(select(Chunk.id, Chunk.position, Chunk.content).where(scope)
                              .order_by(Chunk.position, Chunk.id).offset(offset).limit(limit))
    chunks = []
    for chunk_id, position, content in rows:
        span, region = chunk_location(doc, position)
        path = [regions[index]["title"] for index in paths[span["region"]] if regions[index]["title"]] if span else []
        chunks.append({"id": chunk_id, "position": position, "content": content,
                       "headings": path,
                       "page": span.get("page"), "section": span.get("section") or region.get("title"),
                       "start": span.get("start"), "end": span.get("end")})
    return jsonify(document=document_item(doc), chunks=chunks, total=total, outline=document_outline(doc, positions))


def upload():
    title = management.required_text(request.form.get("title"), "Tên tài liệu", 300)
    file = request.files.get("file")
    if not file or not file.filename:
        abort(400, description="Hãy chọn tệp tài liệu.")
    filename = PureWindowsPath(file.filename).name[:300]
    data = file.read(20 * 1024 * 1024 + 1)
    if len(data) > 20 * 1024 * 1024:
        abort(413, description="Kích thước tệp vượt quá 20 MB.")
    doc, status = management.upload_document(title, filename, data)
    return jsonify(document=document_item(doc)), status


def procedures():
    rows, total = page_rows(select(Procedure).order_by(Procedure.name, Procedure.id))
    return jsonify(procedures=[{"id": row.id, "name": row.name,
                                "group": row.fields.get("group"),
                                "status": row.fields.get("status", "draft")}
                               for row in rows], total=total)


def create_procedure():
    return jsonify(procedure=management.create_procedure(json_body()).public()), 201


def procedure_detail(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    draft = management.latest_draft(procedure_id)
    stored = procedure.fields.get(KNOWLEDGE_KEY) or {}
    group = Procedure.fields["group"].as_string()
    groups = db.session.scalars(select(group).where(group != "").distinct().order_by(group)).all()
    return jsonify(procedure=procedure.public(), knowledge=knowledge_summary(procedure),
                   groups=groups,
                   draft=draft_item(draft) if draft and draft.evidence.get("knowledge") == stored.get("signature")
                   and "completed" in draft.evidence else None)


def update_procedure_catalog(procedure_id):
    procedure = management.update_procedure_catalog(procedure_id, json_body())
    return jsonify(procedure=procedure.public())


def publish_procedure(procedure_id):
    return jsonify(procedure=management.publish_procedure(procedure_id).public())


def delete_procedure(procedure_id):
    management.delete_procedure(procedure_id)
    return "", 204


def create_knowledge(procedure_id):
    return jsonify(knowledge=knowledge_summary(management.create_knowledge(procedure_id)))


def generate_draft(procedure_id):
    draft = management.generate_draft(procedure_id, json_body())
    return jsonify(draft=draft_item(draft))


def decide_draft(procedure_id, draft_id, decision):
    allow_partial = decision == "approve" and json_body().get("allow_partial") is True
    procedure = management.decide_draft(procedure_id, draft_id, decision, allow_partial=allow_partial)
    return jsonify(procedure=procedure.public())
