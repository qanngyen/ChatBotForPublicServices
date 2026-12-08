from flask import Blueprint

from controllers import manage
from controllers.auth import require_staff

bp = Blueprint("manage", __name__, url_prefix="/manage")
bp.before_request(require_staff)

bp.get("/documents")(manage.documents)
bp.post("/documents")(manage.upload)
bp.get("/documents/<document_id>")(manage.document_detail)
bp.get("/documents/<document_id>/chunks")(manage.document_chunks)
bp.get("/procedures")(manage.procedures)
bp.post("/procedures")(manage.create_procedure)
bp.get("/procedures/<procedure_id>")(manage.procedure_detail)
bp.put("/procedures/<procedure_id>")(manage.update_procedure_catalog)
bp.delete("/procedures/<procedure_id>")(manage.delete_procedure)
bp.post("/procedures/<procedure_id>/publish")(manage.publish_procedure)
bp.post("/procedures/<procedure_id>/knowledge")(manage.create_knowledge)
bp.post("/procedures/<procedure_id>/draft")(manage.generate_draft)
bp.post("/procedures/<procedure_id>/draft/<draft_id>/<decision>")(manage.decide_draft)
