import json

from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import func, select

from extensions import db
from models.procedure import Procedure
from routes.pagination import pagination
from schemas.chat import ChatRequest
from schemas.procedure import ProcedureInput, ProcedureRegistration
from schemas.document import DocumentMetadata
from ingestion.document_loader import load_upload
from services import procedure_service, procedure_upload_service
from services.auth_service import require_staff

procedures_bp = Blueprint("procedures", __name__)


@procedures_bp.before_request
def protect_management():
    if request.method != 'OPTIONS' and request.endpoint not in {'procedures.list_procedures', 'procedures.resolve', 'procedures.summary'}:
        require_staff()


@procedures_bp.get("/procedures")
def list_procedures():
    limit, offset = pagination()
    query = select(Procedure)
    count = select(func.count()).select_from(Procedure)
    if g.user.role == 'citizen':
        query = query.where(Procedure.status == 'active')
        count = count.where(Procedure.status == 'active')
    rows = db.session.scalars(query.order_by(Procedure.name).limit(limit).offset(offset))
    return jsonify(procedures=[procedure.summary() for procedure in rows], total=db.session.scalar(count))


@procedures_bp.post("/procedures")
def create_procedure():
    payload = ProcedureInput.model_validate(request.get_json(silent=True))
    if not payload.documents:
        abort(400, description='Thủ tục mới bắt buộc có tài liệu nguồn. Dùng luồng tạo mới kèm upload tài liệu.')
    return jsonify(procedure=procedure_service.serialize(procedure_service.save(payload))), 201


@procedures_bp.get('/procedures/next-code')
def next_code():
    from services.procedure_code_service import suggest
    return jsonify(code=suggest())


def uploaded_file_metadata(default_title):
    if 'file' not in request.files:
        abort(400, description='Thủ tục bắt buộc có tệp tài liệu.')
    try:
        raw = json.loads(request.form.get('metadata', '{}'))
    except json.JSONDecodeError:
        abort(400, description='Metadata không phải JSON hợp lệ.')
    if not isinstance(raw, dict):
        abort(400, description='Metadata phải là đối tượng JSON.')
    raw.setdefault('title', default_title[:300])
    metadata = DocumentMetadata.model_validate(raw, context={
        'local_documents': current_app.config['LOCAL_DOCUMENTS_ENABLED'],
        'managed_drive': bool(current_app.config['GOOGLE_DRIVE_FOLDER_ID']),
    }).model_dump()
    filename, data = load_upload(request.files['file'], current_app.config['MAX_CONTENT_LENGTH'])
    return filename, data, metadata


def import_result(registration=None, procedure=None):
    filename, data, metadata = uploaded_file_metadata(registration.name if registration else procedure.name)
    procedure, document, draft, error = procedure_upload_service.import_file(registration, filename, data, metadata, procedure)
    return jsonify(procedure=procedure_service.serialize(procedure), document=document.to_dict(),
                   draft=draft.to_dict() if draft else None, extraction_error=error), 202 if error else 201


@procedures_bp.post('/procedures/import')
def import_procedure():
    try:
        raw = json.loads(request.form.get('procedure', '{}'))
    except json.JSONDecodeError:
        abort(400, description='Thông tin thủ tục phải là JSON hợp lệ.')
    registration = ProcedureRegistration.model_validate(raw)
    return import_result(registration=registration)


@procedures_bp.get('/procedures/<procedure_id>/documents')
def procedure_documents(procedure_id):
    return jsonify(documents=procedure_upload_service.documents(procedure_id))


@procedures_bp.post('/procedures/<procedure_id>/documents')
def upload_procedure_document(procedure_id):
    return import_result(procedure=procedure_service.require_procedure(procedure_id))


@procedures_bp.get("/procedures/<procedure_id>")
def detail(procedure_id):
    return jsonify(procedure=procedure_service.serialize(procedure_service.require_procedure(procedure_id)))


@procedures_bp.get('/procedures/<procedure_id>/summary')
def summary(procedure_id):
    from services.procedure_summary_service import summarize
    procedure = procedure_service.require_procedure(procedure_id)
    if procedure.status != 'active':
        abort(404, description='Thủ tục chưa công bố')
    return jsonify(summary=summarize(procedure))


@procedures_bp.put("/procedures/<procedure_id>")
def replace(procedure_id):
    payload = ProcedureInput.model_validate(request.get_json(silent=True))
    return jsonify(procedure=procedure_service.serialize(procedure_service.save(payload, procedure_service.require_procedure(procedure_id))))


@procedures_bp.delete("/procedures/<procedure_id>")
def delete(procedure_id):
    procedure = procedure_service.require_procedure(procedure_id)
    # Delete facts before their composite source links; PostgreSQL also cascades.
    procedure.steps.clear()
    procedure.requirements.clear()
    db.session.flush()
    db.session.delete(procedure)
    db.session.commit()
    return "", 204


@procedures_bp.post("/procedures/resolve")
def resolve():
    payload = ChatRequest.model_validate(request.get_json(silent=True))
    result = procedure_service.resolve(payload.message, procedure_id=payload.procedure_id, jurisdiction=payload.jurisdiction)
    return jsonify(status=result["status"], procedure=result["procedure"].summary() if result["procedure"] else None, candidates=result["candidates"])
