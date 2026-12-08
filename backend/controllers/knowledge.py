from datetime import date
from io import BytesIO

from flask import abort, g, jsonify, request, send_file
from sqlalchemy import or_, select

from controllers import json_body, page_rows
from controllers.auth import require_staff
from models import Chunk, Conversation, Document, Procedure, db
from services import commit
from services.chat import prepare_turn
from services.ingestion.layout import LAYOUT_KEY, chunk_location
from services.summary import generate_summary, procedure_summary
from views import event_response

def require_document_access(doc):
    pending = doc.metadata_fields.get("pending_upload") and LAYOUT_KEY not in doc.metadata_fields
    if doc.metadata_fields["status"] != "active" or pending:
        require_staff()


def document_file(document_id):
    doc = db.get_or_404(Document, document_id)
    require_document_access(doc)
    is_pdf = doc.filename.lower().endswith(".pdf") and doc.file.startswith(b"%PDF-")
    response = send_file(BytesIO(doc.file), download_name=doc.filename, as_attachment=not is_pdf,
                         mimetype="application/pdf" if is_pdf else "application/octet-stream")
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def source_preview(chunk_id):
    chunk = db.get_or_404(Chunk, chunk_id)
    doc = db.get_or_404(Document, chunk.document_id)
    require_document_access(doc)
    span, _ = chunk_location(doc, chunk.position)
    text = doc.text
    offset = span.get("start")
    if not isinstance(offset, int) or not text.startswith(chunk.content, offset):
        offset = text.find(chunk.content)
    if offset < 0:
        return jsonify(before="", highlight=chunk.content, after="")
    end = offset + len(chunk.content)
    size = 650
    before = text[max(0, offset - size):offset]
    after = text[end:end + size]
    return jsonify(before=("… " if offset > size else "") + before,
                   highlight=chunk.content, after=after + (" …" if end + size < len(text) else ""))


def procedures():
    query = select(Procedure).where(Procedure.fields["status"].as_string() == "active")
    rows, total = page_rows(query.order_by(Procedure.name, Procedure.id))
    return jsonify(procedures=[p.public() for p in rows], total=total)


def summary(procedure_id):
    procedure = db.get_or_404(Procedure, procedure_id)
    if procedure.fields["status"] != "active":
        require_staff()
    result = generate_summary(procedure) if request.method == "POST" else procedure_summary(procedure)
    return jsonify(summary=result)


def owned_conversation(conversation_id, *, lock=False):
    query = select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == g.user.id)
    conversation = db.session.scalar(query.with_for_update() if lock else query)
    if conversation is None:
        abort(404, description="Không tìm thấy hội thoại.")
    return conversation


def conversations():
    query = select(Conversation).where(Conversation.user_id == g.user.id).order_by(Conversation.id.desc())
    term = request.args.get("q", "").strip()
    if term:
        query = query.where(or_(Conversation.title.icontains(term, autoescape=True),
                                Conversation.messages.any(Message.content.icontains(term, autoescape=True))))
    rows, _ = page_rows(query, include_total=False)
    return jsonify(conversations=[conversation.public() for conversation in rows])


def conversation_detail(conversation_id):
    conversation = owned_conversation(conversation_id)
    if request.method == "GET":
        return jsonify(conversation=conversation.public(), messages=[m.public() for m in conversation.messages])
    db.session.delete(conversation)
    commit()
    return "", 204


def chat():
    payload = json_body()
    question = payload.get("message")
    if not isinstance(question, str) or not question.strip() or len(question) > 4000:
        abort(400, description="Câu hỏi phải có từ 1 đến 4.000 ký tự.")
    question = question.strip()
    selected = None
    if payload.get("procedure_id") is not None:
        if not isinstance(payload["procedure_id"], str):
            abort(400)
        selected = db.get_or_404(Procedure, payload["procedure_id"])
        if selected.fields["status"] != "active":
            abort(404)
    cid = payload.get("conversation_id")
    if cid is not None and (type(cid) is not int or not 0 < cid < 2**31):
        abort(400, description="ID hội thoại không hợp lệ.")
    conversation = (owned_conversation(cid, lock=True) if cid is not None
                    else Conversation(user_id=g.user.id, title=question[:100]))
    as_of, jurisdiction = payload.get("as_of"), payload.get("jurisdiction")
    if as_of is not None:
        try:
            as_of = date.fromisoformat(as_of).isoformat()
        except (TypeError, ValueError):
            abort(400, description="Ngày tra cứu không hợp lệ.")
    if jurisdiction is not None and (not isinstance(jurisdiction, str) or len(jurisdiction) > 200):
        abort(400, description="Địa bàn tra cứu không hợp lệ.")
    events, streaming = prepare_turn(payload, question, conversation, selected, as_of, jurisdiction)
    return event_response(events, streaming=streaming)
