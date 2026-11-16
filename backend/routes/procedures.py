from flask import Blueprint, g, jsonify, request
from sqlalchemy import func, select

from extensions import db
from models.procedure import Procedure
from routes.documents import pagination
from schemas.chat import ChatRequest
from schemas.procedure import ProcedureInput
from services import procedure_service
from services.auth_service import require_staff

procedures_bp = Blueprint("procedures", __name__)


@procedures_bp.before_request
def protect_management():
    if request.method != 'OPTIONS' and request.endpoint not in {'procedures.list_procedures', 'procedures.resolve'}:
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
    return jsonify(procedure=procedure_service.serialize(procedure_service.save(payload))), 201


@procedures_bp.get("/procedures/<procedure_id>")
def detail(procedure_id):
    return jsonify(procedure=procedure_service.serialize(procedure_service.require_procedure(procedure_id)))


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
