"""Persist and review proposals independently of model calls and text parsing."""
import hashlib
import json
from datetime import datetime, timezone

from flask import abort, g
from sqlalchemy import select
from extensions import db
from models.procedure import Procedure
from models.procedure_draft import ProcedureDraft
from schemas.procedure import StepInput, RequirementInput
from services import procedure_service


def snapshot(procedure):
    result = {key: getattr(procedure, key) for key in procedure_service.FIELDS}
    result['documents'] = [{'document_id': link.document_id, 'role': link.role,
                            'chunk_ids': sorted(scope.chunk_id for scope in procedure.chunk_links if scope.chunk.document_id == link.document_id)}
                           for link in procedure.document_links]
    result['steps'] = [{key: getattr(step, key) for key in StepInput.model_fields} for step in procedure.steps]
    result['requirements'] = [{key: getattr(item, key) for key in RequirementInput.model_fields} for item in procedure.requirements]
    return result


def fingerprint(procedure):
    return hashlib.sha256(json.dumps(snapshot(procedure), sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def get(draft_id, lock=False):
    query = select(ProcedureDraft).where(ProcedureDraft.id == draft_id)
    draft = db.session.scalar(query.with_for_update() if lock else query)
    if not draft:
        abort(404, description='Không tìm thấy bản nháp')
    return draft


def pending(draft_id):
    draft = get(draft_id, lock=True)
    if draft.status != 'pending':
        abort(409, description='Bản nháp đã được xử lý.')
    return draft


def update(draft_id, payload):
    draft = pending(draft_id)
    draft.proposal = payload.model_dump(mode='json')
    db.session.commit()
    return draft


def reject(draft_id):
    draft = pending(draft_id)
    draft.status = 'rejected'
    draft.reviewed_at = datetime.now(timezone.utc)
    draft.reviewed_by = g.user.id
    db.session.commit()


def approve(draft_id, payload):
    draft = pending(draft_id)
    procedure = db.session.scalar(select(Procedure).where(Procedure.id == draft.procedure_id).with_for_update())
    if not procedure or fingerprint(procedure) != draft.base_fingerprint:
        abort(409, description='Thủ tục đã thay đổi sau khi tạo bản nháp. Hãy tạo lại đề xuất để tránh ghi đè dữ liệu mới.')
    draft.proposal = payload.model_dump(mode='json')
    draft.status = 'approved'
    draft.reviewed_at = datetime.now(timezone.utc)
    draft.reviewed_by = g.user.id
    return procedure_service.save(payload, procedure)
