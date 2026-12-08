from flask import Blueprint

from controllers import knowledge

bp = Blueprint("knowledge", __name__)

bp.get("/documents/<document_id>/file")(knowledge.document_file)
bp.get("/sources/<chunk_id>/preview")(knowledge.source_preview)
bp.get("/procedures")(knowledge.procedures)
bp.get("/procedures/<procedure_id>/summary")(knowledge.summary)
bp.post("/procedures/<procedure_id>/summary")(knowledge.summary)
bp.get("/conversations")(knowledge.conversations)
bp.route("/conversations/<int:conversation_id>", methods=["GET", "DELETE"])(knowledge.conversation_detail)
bp.post("/chat")(knowledge.chat)
