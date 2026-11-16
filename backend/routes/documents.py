import json

from flask import Blueprint, abort, jsonify, request, current_app, send_file
from sqlalchemy import func, select

from extensions import db
from ingestion.document_loader import load_upload
from models.chunk import Chunk
from models.document import Document
from models.procedure import Procedure
from repositories import document_repository
from schemas.document import DocumentMetadata, DocumentStatus, TextDocument
from schemas.chat import ChatRequest
from services import ingestion_service, retrieval_service, procedure_service
from services.auth_service import require_staff

documents_bp = Blueprint("documents", __name__)


@documents_bp.before_request
def protect_management():
    if request.method != 'OPTIONS' and request.endpoint not in {'documents.facets', 'documents.search', 'documents.download_source'}:
        require_staff()


@documents_bp.get("/documents/facets")
def facets():
    places = db.session.scalars(select(Document.jurisdiction).where(Document.jurisdiction.is_not(None), Document.status == "active").distinct().order_by(Document.jurisdiction))
    procedure_places = db.session.scalars(select(Procedure.jurisdiction).where(Procedure.jurisdiction.is_not(None), Procedure.status == "active").distinct())
    return jsonify(jurisdictions=sorted(set(places) | set(procedure_places)))


def require_document(document_id):
    document = document_repository.get_document(document_id)
    if document is None:
        abort(404, description="Không tìm thấy tài liệu")
    return document


def pagination():
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        abort(400, description="Phân trang không hợp lệ")
    if not 1 <= limit <= 100 or offset < 0:
        abort(400, description="Phân trang không hợp lệ")
    return limit, offset


@documents_bp.get("/documents")
def list_documents():
    limit, offset = pagination()
    documents, total = document_repository.list_documents(limit, offset)
    return jsonify(documents=documents, total=total, limit=limit, offset=offset)


@documents_bp.post("/documents")
def upload_document():
    context = {'managed_drive': bool(current_app.config.get('GOOGLE_DRIVE_FOLDER_ID')), 'local_documents': current_app.config.get('LOCAL_DOCUMENTS_ENABLED', False)}
    if request.is_json:
        payload = TextDocument.model_validate(request.get_json(silent=True), context=context)
        metadata = payload.model_dump(exclude={"content"})
        document, created = ingestion_service.ingest("document.txt", payload.content.encode("utf-8"), metadata)
    else:
        if "file" not in request.files:
            abort(400, description="Thiếu tệp tài liệu")
        try:
            raw_metadata = json.loads(request.form.get("metadata", "{}"))
        except json.JSONDecodeError:
            abort(400, description="Metadata phải là JSON hợp lệ")
        metadata = DocumentMetadata.model_validate(raw_metadata, context=context).model_dump()
        filename, data = load_upload(request.files["file"], current_app.config["MAX_CONTENT_LENGTH"])
        document, created = ingestion_service.ingest(filename, data, metadata)
    return jsonify(document={**document.to_dict(), "chunk_count": len(document.chunks)}, created=created), 201 if created else 200


@documents_bp.get('/documents/storage')
def storage():
    folder = current_app.config.get('GOOGLE_DRIVE_FOLDER_ID', '')
    from pathlib import Path
    return jsonify(local=current_app.config.get('LOCAL_DOCUMENTS_ENABLED', False), managed=bool(folder), folder_url=f'https://drive.google.com/drive/folders/{folder}' if folder else None,
                   authorized=bool(folder and Path(current_app.config['GOOGLE_DRIVE_TOKEN_FILE']).is_file()))


@documents_bp.get('/documents/<document_id>/file')
def download_source(document_id):
    document = require_document(document_id)
    if document.status != 'active':
        require_staff()
    if not document.local_path.is_file():
        abort(404, description='Không tìm thấy tệp nguồn local')
    return send_file(document.local_path, as_attachment=True, download_name=document.filename or 'document.txt')


@documents_bp.get("/documents/<document_id>")
def get_document(document_id):
    document = require_document(document_id)
    count = db.session.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == document.id))
    return jsonify(document={**document.to_dict(), "chunk_count": count})


@documents_bp.get("/documents/<document_id>/chunks")
def get_chunks(document_id):
    require_document(document_id)
    limit, offset = pagination()
    chunks = db.session.scalars(select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.position).limit(limit).offset(offset))
    return jsonify(chunks=[{"id": c.id, "content": c.content, "page_number": c.page_number, "section": c.section, "content_kind": c.content_kind, "position": c.position, "has_embedding": bool(c.embedding)} for c in chunks])


@documents_bp.patch("/documents/<document_id>")
def update_status(document_id):
    payload = DocumentStatus.model_validate(request.get_json(silent=True))
    document = require_document(document_id)
    document.status = payload.status
    db.session.commit()
    return jsonify(document=document.to_dict())


@documents_bp.delete("/documents/<document_id>")
def delete_document(document_id):
    document = require_document(document_id)
    document.sourced_steps.clear()
    document.sourced_requirements.clear()
    db.session.flush()
    db.session.delete(document)
    db.session.commit()
    return "", 204


@documents_bp.post("/documents/<document_id>/reindex")
def reindex_document(document_id):
    count = ingestion_service.reindex(require_document(document_id))
    return jsonify(chunk_count=count)


@documents_bp.post("/search")
def search():
    payload = ChatRequest.model_validate(request.get_json(silent=True))
    result = procedure_service.resolve(payload.message, procedure_id=payload.procedure_id, jurisdiction=payload.jurisdiction)
    chunks = retrieval_service.search(payload.message, procedure_id=result["procedure"].id, jurisdiction=payload.jurisdiction, as_of=payload.as_of) if result["procedure"] else []
    return jsonify(status=result["status"], procedure=result["procedure"].summary() if result["procedure"] else None, candidates=result["candidates"], sources=[chunk.model_dump() for chunk in chunks])
