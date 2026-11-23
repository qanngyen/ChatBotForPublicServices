"""Staff-only endpoints for local extraction proposals and review."""
from flask import Blueprint, jsonify, request
from sqlalchemy import select

from extensions import db
from models.procedure_draft import ProcedureDraft
from routes.pagination import pagination
from schemas.extraction import ExtractionRequest
from schemas.procedure import ProcedureInput, ProcedureProposal
from services import extraction_service, procedure_service, procedure_draft_service
from services.auth_service import require_staff


drafts_bp = Blueprint('procedure_drafts', __name__)


@drafts_bp.before_request
def protect_management():
    if request.method != 'OPTIONS':
        require_staff()


@drafts_bp.post('/procedures/<procedure_id>/extract')
def extract(procedure_id):
    payload = ExtractionRequest.model_validate(request.get_json(silent=True))
    draft = extraction_service.create(procedure_id, payload.document_id)
    return jsonify(draft=draft.to_dict()), 201


@drafts_bp.get('/procedure-drafts')
def drafts():
    limit, offset = pagination()
    query = select(ProcedureDraft).where(ProcedureDraft.status == 'pending')
    procedure_id = request.args.get('procedure_id')
    if procedure_id:
        query = query.where(ProcedureDraft.procedure_id == procedure_id)
    rows = db.session.scalars(query.order_by(ProcedureDraft.created_at.desc()).limit(limit).offset(offset))
    return jsonify(drafts=[{'id': draft.id, 'procedure_id': draft.procedure_id, 'document_id': draft.document_id,
                            'created_at': draft.created_at.isoformat(), 'status': draft.status} for draft in rows])


@drafts_bp.get('/procedure-drafts/<draft_id>')
def draft_detail(draft_id):
    return jsonify(draft=procedure_draft_service.get(draft_id).to_dict())


@drafts_bp.post('/procedure-drafts/<draft_id>/approve')
def approve_draft(draft_id):
    payload = ProcedureInput.model_validate(request.get_json(silent=True))
    return jsonify(procedure=procedure_service.serialize(procedure_draft_service.approve(draft_id, payload)))


@drafts_bp.put('/procedure-drafts/<draft_id>')
def update_draft(draft_id):
    payload = ProcedureProposal.model_validate(request.get_json(silent=True))
    return jsonify(draft=procedure_draft_service.update(draft_id, payload).to_dict())


@drafts_bp.post('/procedure-drafts/<draft_id>/reject')
def reject_draft(draft_id):
    procedure_draft_service.reject(draft_id)
    return '', 204
